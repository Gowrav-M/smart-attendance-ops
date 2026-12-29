-- ============================================================================
-- Migration 010: Phase 5.2.2.4 Complete HMAC Event Integrity & Edge Channel Alignment
-- Dedicated Supabase Project: smart-attendance-platform (ncltsecnaxetotcjuddj)
--
-- Key Capabilities:
-- 1. Full 10-Field Versioned Canonical HMAC-SHA256 Verification (v1).
--    Length-prefixed UTF-8 byte representation (<byte_length>:<val>\n...)
--    Binds: v1, device_id, raw timestamp, nonce, client_event_id, session_id,
--           student_usn, status, verification_channel, raw payload text.
-- 2. Exact 6-Digit Microsecond Timestamp Validation & Bounded Offline Policy.
-- 3. Configurable Academic Attendance Grace Period Policy Table & Server-Computed LATE Status.
-- 4. Gateway Status Restriction (PRESENT only; LATE/ABSENT/EXCUSED/CONFLICT_REVIEW rejected).
-- 5. Gateway Channel Alignment (FACE_MATCH_WITH_LIVENESS, BARCODE_FAILOVER, EDGE_KIOSK_AUTOMATED).
-- 6. Restricted auth_ext Execution Permissions (constant_time helper restricted to postgres).
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Academic Attendance Policies Table
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.academic_attendance_policies (
    policy_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    policy_name TEXT NOT NULL UNIQUE,
    grace_period_minutes INTEGER NOT NULL DEFAULT 10,
    effective_from TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    effective_to TIMESTAMPTZ,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by UUID REFERENCES public.users(user_id)
);

-- Seed institutional baseline late policy
INSERT INTO public.academic_attendance_policies (
    policy_name,
    grace_period_minutes,
    effective_from,
    is_active
) VALUES (
    'VTU_STANDARD_LATE_POLICY',
    10,
    '2026-01-01 00:00:00+00'::timestamptz,
    true
)
ON CONFLICT (policy_name) DO UPDATE SET
    grace_period_minutes = EXCLUDED.grace_period_minutes,
    is_active = true,
    updated_at = NOW();

ALTER TABLE public.academic_attendance_policies ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Allow read access to academic attendance policies" ON public.academic_attendance_policies;
CREATE POLICY "Allow read access to academic attendance policies" ON public.academic_attendance_policies
FOR SELECT USING (true);

DROP POLICY IF EXISTS "Admins manage academic attendance policies" ON public.academic_attendance_policies;
CREATE POLICY "Admins manage academic attendance policies" ON public.academic_attendance_policies
FOR ALL USING (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

-- Add captured_at and received_at to final_attendance_records if not present
ALTER TABLE public.final_attendance_records ADD COLUMN IF NOT EXISTS captured_at TIMESTAMPTZ;
ALTER TABLE public.final_attendance_records ADD COLUMN IF NOT EXISTS received_at TIMESTAMPTZ DEFAULT NOW();

-- ----------------------------------------------------------------------------
-- 2. Restrict Private auth_ext Helper Permissions
-- ----------------------------------------------------------------------------
-- auth_ext.constant_time_compare_hex64: Grant ONLY to postgres (owner execution)
REVOKE ALL ON FUNCTION auth_ext.constant_time_compare_hex64(text, text) FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION auth_ext.constant_time_compare_hex64(text, text) TO postgres;

-- auth_ext.current_user_role: Retain anon, authenticated, postgres for RLS policy evaluation
REVOKE ALL ON FUNCTION auth_ext.current_user_role() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_ext.current_user_role() TO anon, authenticated, service_role, postgres;

-- Ensure schema usage is clean
REVOKE ALL ON SCHEMA auth_ext FROM PUBLIC;
GRANT USAGE ON SCHEMA auth_ext TO anon, authenticated, service_role, postgres;

-- ----------------------------------------------------------------------------
-- 3. Hardened Complete Edge Ingestion Procedure
-- ----------------------------------------------------------------------------
-- Drop legacy function overloads
DROP FUNCTION IF EXISTS public.ingest_edge_attendance_record;

CREATE OR REPLACE FUNCTION public.ingest_edge_attendance_record(
    p_device_uuid text,
    p_timestamp_raw text,
    p_nonce text,
    p_signature text,
    p_client_event_id text,
    p_session_id uuid,
    p_student_usn text,
    p_status attendance_status,
    p_verification_method verification_channel DEFAULT 'EDGE_KIOSK_AUTOMATED'::verification_channel,
    p_payload_raw text DEFAULT '{}'::text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, extensions, auth_ext, vault, pg_temp
AS $$
DECLARE
    v_device RECORD;
    v_device_secret TEXT;
    v_expected_sig VARCHAR(64);
    v_canonical_msg TEXT;
    v_timestamp_parsed TIMESTAMPTZ;
    v_drift_seconds DOUBLE PRECISION;
    v_is_offline_sync BOOLEAN := false;
    v_clock_trusted BOOLEAN := false;
    v_quarantine_reason TEXT := NULL;
    v_payload_json JSONB;
    v_session RECORD;
    v_offering RECORD;
    v_student RECORD;
    v_enrollment RECORD;
    v_existing RECORD;
    v_grace_minutes INTEGER := 10;
    v_cutoff TIMESTAMPTZ;
    v_computed_status attendance_status;
    v_new_record_id UUID;
    v_sys_actor UUID := 'e90cf5a6-5f36-46cd-cf58-945f88ce2e33'::uuid;
BEGIN
    -- 1. Device identity & active status check
    SELECT * INTO v_device 
    FROM public.device_registrations 
    WHERE hardware_uuid = p_device_uuid;

    IF NOT FOUND THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'DEVICE_UNREGISTERED'
        );
    END IF;

    IF v_device.status <> 'ACTIVE' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'DEVICE_INACTIVE_OR_SUSPENDED'
        );
    END IF;

    -- 2. Retrieve device HMAC secret securely from Supabase Vault
    SELECT decrypted_secret INTO v_device_secret
    FROM vault.decrypted_secrets
    WHERE name = 'device_secret:' || p_device_uuid;

    IF v_device_secret IS NULL OR length(v_device_secret) = 0 THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'DEVICE_SECRET_NOT_FOUND_IN_VAULT'
        );
    END IF;

    -- 3. Strict Signature Format Validation
    IF length(p_signature) <> 64 OR p_signature !~ '^[0-9a-fA-F]{64}$' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'INVALID_SIGNATURE_FORMAT'
        );
    END IF;

    -- 4. Reconstruct Version 1 Canonical Attendance Event (Length-Prefixed UTF-8 Bytes)
    -- All 10 fields cryptographically bound without trailing newline
    v_canonical_msg := 
        'v1' || E'\n' ||
        octet_length(convert_to(p_device_uuid, 'UTF8')) || ':' || p_device_uuid || E'\n' ||
        octet_length(convert_to(p_timestamp_raw, 'UTF8')) || ':' || p_timestamp_raw || E'\n' ||
        octet_length(convert_to(p_nonce, 'UTF8')) || ':' || p_nonce || E'\n' ||
        octet_length(convert_to(p_client_event_id, 'UTF8')) || ':' || p_client_event_id || E'\n' ||
        octet_length(convert_to(lower(p_session_id::text), 'UTF8')) || ':' || lower(p_session_id::text) || E'\n' ||
        octet_length(convert_to(p_student_usn, 'UTF8')) || ':' || p_student_usn || E'\n' ||
        octet_length(convert_to(p_status::text, 'UTF8')) || ':' || (p_status::text) || E'\n' ||
        octet_length(convert_to(p_verification_method::text, 'UTF8')) || ':' || (p_verification_method::text) || E'\n' ||
        octet_length(convert_to(p_payload_raw, 'UTF8')) || ':' || p_payload_raw;

    v_expected_sig := encode(extensions.hmac(convert_to(v_canonical_msg, 'UTF8'), convert_to(v_device_secret, 'UTF8'), 'sha256'::text), 'hex');

    -- Genuine fixed-length constant-time comparison across all 32 bytes (NO early exit)
    IF NOT auth_ext.constant_time_compare_hex64(p_signature, v_expected_sig) THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'INVALID_HMAC_SIGNATURE'
        );
    END IF;

    -- 5. Nonce uniqueness check (Consumed transactionally ONLY after valid HMAC verification)
    BEGIN
        INSERT INTO public.ingested_nonces (device_hardware_uuid, nonce, consumed_at)
        VALUES (p_device_uuid, p_nonce, NOW());
    EXCEPTION WHEN unique_violation THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'REPLAY_ATTACK_NONCE_ALREADY_CONSUMED'
        );
    END;

    -- Update device heartbeat
    UPDATE public.device_registrations 
    SET last_heartbeat = NOW() 
    WHERE device_id = v_device.device_id;

    -- 6. Strict Timestamp Parsing & Microsecond Canonicalization Validation
    IF p_timestamp_raw !~ '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'INVALID_TIMESTAMP_FORMAT',
            'details', 'Timestamp must be UTC ISO-8601 with 6-digit microsecond precision (YYYY-MM-DDTHH:MM:SS.ffffffZ)'
        );
    END IF;

    BEGIN
        v_timestamp_parsed := p_timestamp_raw::timestamptz;
    EXCEPTION WHEN OTHERS THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'INVALID_TIMESTAMP_CALENDAR',
            'details', 'Timestamp does not represent a valid calendar date or time'
        );
    END;

    -- Verify that reformatted timestamp equals exact raw string (detects overflow / normalization drift)
    IF to_char(v_timestamp_parsed AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"') <> p_timestamp_raw THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'INVALID_TIMESTAMP_NONCANONICAL',
            'details', 'Timestamp normalization mismatch'
        );
    END IF;

    -- 7. Parse Payload JSON for domain checks
    BEGIN
        v_payload_json := p_payload_raw::jsonb;
    EXCEPTION WHEN OTHERS THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'INVALID_PAYLOAD_JSON'
        );
    END;

    -- 8. Gateway Status Submission Restriction (Decision 3: PRESENT only)
    IF p_status::text <> 'PRESENT' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'UNAUTHORIZED_STATUS_SUBMISSION',
            'details', 'Classroom gateway is only authorized to submit PRESENT. Statuses LATE, ABSENT, EXCUSED, and CONFLICT_REVIEW are rejected.'
        );
    END IF;

    -- 9. Gateway Verification Channel Alignment (Section 2)
    IF p_verification_method::text NOT IN ('FACE_MATCH_WITH_LIVENESS', 'BARCODE_FAILOVER', 'EDGE_KIOSK_AUTOMATED') THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'UNAUTHORIZED_VERIFICATION_CHANNEL',
            'channel', p_verification_method::text,
            'details', 'Gateway channel must be FACE_MATCH_WITH_LIVENESS, BARCODE_FAILOVER, or EDGE_KIOSK_AUTOMATED'
        );
    END IF;

    -- 10. Timestamp Freshness & Bounded Offline-Delivery Policy (Decision 2)
    v_drift_seconds := EXTRACT(EPOCH FROM (NOW() - v_timestamp_parsed));

    -- Rejection of future timestamps (> 60 seconds clock skew)
    IF v_timestamp_parsed > NOW() + interval '60 seconds' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'FUTURE_TIMESTAMP_REJECTED',
            'details', 'Device clock is ahead of server time'
        );
    END IF;

    -- Bounded offline window check (> 86400 seconds / 24 hours expired)
    IF v_drift_seconds > 86400 THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'EVENT_EXPIRED_BEYOND_OFFLINE_LIMIT',
            'drift_seconds', v_drift_seconds
        );
    END IF;

    v_is_offline_sync := (v_drift_seconds > 300);
    v_clock_trusted := COALESCE(
        (v_payload_json->>'clock_trusted')::boolean,
        (v_payload_json->'clock_info'->>'ntp_synced')::boolean,
        false
    );

    -- If offline delivery (> 300s) and device clock trust cannot be established, route to review
    IF v_is_offline_sync AND NOT v_clock_trusted THEN
        v_quarantine_reason := 'OFFLINE_EVENT_UNTRUSTED_DEVICE_CLOCK: Event captured ' || round(v_drift_seconds::numeric, 1) || 's ago without verified clock trust';
    END IF;

    -- 11. Academic lecture session check (MUST be IN_PROGRESS)
    SELECT * INTO v_session 
    FROM public.lecture_sessions 
    WHERE session_id = p_session_id;

    IF NOT FOUND THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'LECTURE_SESSION_NOT_FOUND'
        );
    END IF;

    IF v_session.status <> 'IN_PROGRESS' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'SESSION_NOT_IN_PROGRESS',
            'current_session_status', v_session.status
        );
    END IF;

    -- Offline event session boundary check
    IF v_is_offline_sync THEN
        IF v_timestamp_parsed < (v_session.scheduled_start - interval '15 minutes') OR
           v_timestamp_parsed > (v_session.scheduled_end + interval '30 minutes') THEN
            RETURN jsonb_build_object(
                'success', false,
                'ack_id', NULL,
                'conflict', false,
                'error', 'OFFLINE_EVENT_OUTSIDE_SESSION_WINDOW',
                'captured_at', v_timestamp_parsed,
                'scheduled_start', v_session.scheduled_start,
                'scheduled_end', v_session.scheduled_end
            );
        END IF;
    END IF;

    -- 12. Student existence & Active account check (JOIN to public.users)
    SELECT s.*, u.is_active as user_is_active INTO v_student 
    FROM public.students s
    JOIN public.users u ON u.user_id = s.student_id
    WHERE s.usn = p_student_usn;

    IF NOT FOUND THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'STUDENT_NOT_FOUND_FOR_USN'
        );
    END IF;

    IF NOT v_student.user_is_active THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'STUDENT_ACCOUNT_INACTIVE_OR_SUSPENDED'
        );
    END IF;

    -- 13. Course offering check: MUST be Active, NOT a fixture, associated with session
    SELECT co.* INTO v_offering 
    FROM public.course_offerings co
    WHERE co.offering_id = v_session.offering_id;

    IF NOT FOUND THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'COURSE_OFFERING_NOT_FOUND'
        );
    END IF;

    IF NOT v_offering.is_active OR v_offering.is_fixture THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'COURSE_OFFERING_INACTIVE_OR_FIXTURE'
        );
    END IF;

    -- 14. Student enrollment in offering section and academic year
    SELECT * INTO v_enrollment 
    FROM public.student_enrollments 
    WHERE student_id = v_student.student_id 
      AND section_id = v_offering.section_id 
      AND academic_year_id = v_offering.academic_year_id;

    IF NOT FOUND THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'STUDENT_NOT_ENROLLED_IN_SESSION',
            'details', 'Student is not actively enrolled in the course offering section/academic year'
        );
    END IF;

    -- 15. Fail-closed Laboratory Batch Validation (Option 4B)
    IF v_session.target_batch IS NOT NULL THEN
        -- Case A: Unassigned student lab batch -> Fail closed, NO conflict row, append immutable audit rejection
        IF v_enrollment.lab_batch IS NULL THEN
            INSERT INTO public.audit_ledger (actor_id, action_type, target_entity, target_id, payload)
            VALUES (
                v_sys_actor,
                'ATTENDANCE_INGESTION_REJECTED',
                'lecture_sessions',
                p_session_id,
                jsonb_build_object(
                    'actor_type', 'EDGE_GATEWAY_NODE',
                    'device_uuid', p_device_uuid,
                    'client_event_id', p_client_event_id,
                    'session_id', p_session_id,
                    'student_id', v_student.student_id,
                    'student_usn', p_student_usn,
                    'target_batch', v_session.target_batch,
                    'actual_student_batch', NULL,
                    'rejection_reason', 'STUDENT_LAB_BATCH_UNASSIGNED',
                    'timestamp', NOW()
                )
            );

            RETURN jsonb_build_object(
                'success', false,
                'ack_id', NULL,
                'conflict', false,
                'error', 'STUDENT_LAB_BATCH_UNASSIGNED',
                'session_batch', v_session.target_batch
            );
        END IF;

        -- Case B: Mismatched student lab batch -> Fail closed, NO conflict row, append immutable audit rejection
        IF v_enrollment.lab_batch::text <> v_session.target_batch::text THEN
            INSERT INTO public.audit_ledger (actor_id, action_type, target_entity, target_id, payload)
            VALUES (
                v_sys_actor,
                'ATTENDANCE_INGESTION_REJECTED',
                'lecture_sessions',
                p_session_id,
                jsonb_build_object(
                    'actor_type', 'EDGE_GATEWAY_NODE',
                    'device_uuid', p_device_uuid,
                    'client_event_id', p_client_event_id,
                    'session_id', p_session_id,
                    'student_id', v_student.student_id,
                    'student_usn', p_student_usn,
                    'target_batch', v_session.target_batch,
                    'actual_student_batch', v_enrollment.lab_batch,
                    'rejection_reason', 'LAB_BATCH_MISMATCH',
                    'timestamp', NOW()
                )
            );

            RETURN jsonb_build_object(
                'success', false,
                'ack_id', NULL,
                'conflict', false,
                'error', 'LAB_BATCH_MISMATCH',
                'session_batch', v_session.target_batch,
                'student_batch', v_enrollment.lab_batch
            );
        END IF;
    END IF;

    -- 16. Server-Side Late Arrival Policy Evaluation (Decision 3)
    SELECT grace_period_minutes INTO v_grace_minutes
    FROM public.academic_attendance_policies
    WHERE is_active = true
      AND effective_from <= v_timestamp_parsed
      AND (effective_to IS NULL OR effective_to > v_timestamp_parsed)
    ORDER BY effective_from DESC
    LIMIT 1;

    IF v_grace_minutes IS NULL THEN
        v_grace_minutes := 10;
    END IF;

    v_cutoff := v_session.scheduled_start + (v_grace_minutes || ' minutes')::interval;

    -- Strict > rule: At exactly cutoff boundary, status remains PRESENT
    IF v_timestamp_parsed > v_cutoff THEN
        v_computed_status := 'LATE'::attendance_status;
    ELSE
        v_computed_status := 'PRESENT'::attendance_status;
    END IF;

    -- 17. Duplicate / Conflict Quarantine Check
    SELECT * INTO v_existing 
    FROM public.final_attendance_records 
    WHERE session_id = p_session_id AND student_id = v_student.student_id;

    IF FOUND THEN
        -- Idempotent check
        IF v_existing.client_event_id = p_client_event_id THEN
            RETURN jsonb_build_object(
                'success', true,
                'ack_id', 'cloud-ack-idempotent-' || v_existing.record_id,
                'conflict', false,
                'status', v_existing.status
            );
        END IF;

        -- Conflict detected -> Quarantined non-destructively as CONFLICT_REVIEW
        IF v_existing.status <> v_computed_status THEN
            UPDATE public.final_attendance_records
            SET status = 'CONFLICT_REVIEW',
                conflict_flag = true,
                conflict_details = jsonb_build_object(
                    'incoming_event_id', p_client_event_id,
                    'incoming_status', v_computed_status,
                    'submitted_status', p_status,
                    'incoming_device_uuid', p_device_uuid,
                    'quarantined_at', NOW()
                )
            WHERE record_id = v_existing.record_id;

            INSERT INTO public.attendance_conflicts (
                session_id, student_id, existing_record_id,
                incoming_event_id, incoming_payload, conflict_reason,
                resolution_status
            ) VALUES (
                p_session_id, v_student.student_id, v_existing.record_id,
                p_client_event_id, v_payload_json,
                'Authoritative record (' || v_existing.status || ') conflicted with incoming edge report (' || v_computed_status || ')',
                'PENDING_HUMAN_REVIEW'
            );

            INSERT INTO public.audit_ledger (actor_id, action_type, target_entity, target_id, payload)
            VALUES (
                v_sys_actor,
                'ATTENDANCE_CONFLICT_QUARANTINED',
                'final_attendance_records', v_existing.record_id,
                jsonb_build_object(
                    'actor_type', 'EDGE_GATEWAY_NODE',
                    'device_uuid', p_device_uuid,
                    'device_id', v_device.device_id,
                    'session_id', p_session_id,
                    'student_usn', p_student_usn,
                    'existing_status', v_existing.status,
                    'incoming_status', v_computed_status
                )
            );

            RETURN jsonb_build_object(
                'success', false,
                'ack_id', NULL,
                'conflict', true,
                'conflict_reason', 'State collision quarantined as CONFLICT_REVIEW for faculty/admin review'
            );
        END IF;

        -- Duplicate with same status
        RETURN jsonb_build_object(
            'success', true,
            'ack_id', 'cloud-ack-duplicate-' || v_existing.record_id,
            'conflict', false,
            'status', v_existing.status
        );
    END IF;

    -- 18. Handle Untrusted Device Clock Quarantine
    IF v_quarantine_reason IS NOT NULL THEN
        INSERT INTO public.final_attendance_records (
            session_id, student_id, status, verification_method,
            verified_at, captured_at, received_at, finalized_by, client_event_id,
            device_id, sync_status, conflict_flag, conflict_details
        ) VALUES (
            p_session_id, v_student.student_id, 'CONFLICT_REVIEW'::attendance_status, p_verification_method,
            v_timestamp_parsed, v_timestamp_parsed, NOW(), v_sys_actor, p_client_event_id,
            v_device.device_id, 'OFFLINE_UNTRUSTED_CLOCK', true,
            jsonb_build_object(
                'quarantine_reason', v_quarantine_reason,
                'drift_seconds', v_drift_seconds,
                'computed_status', v_computed_status
            )
        )
        RETURNING record_id INTO v_new_record_id;

        INSERT INTO public.attendance_conflicts (
            session_id, student_id, existing_record_id,
            incoming_event_id, incoming_payload, conflict_reason,
            resolution_status
        ) VALUES (
            p_session_id, v_student.student_id, v_new_record_id,
            p_client_event_id, v_payload_json,
            v_quarantine_reason,
            'PENDING_HUMAN_REVIEW'
        );

        INSERT INTO public.audit_ledger (actor_id, action_type, target_entity, target_id, payload)
        VALUES (
            v_sys_actor,
            'ATTENDANCE_UNTRUSTED_CLOCK_QUARANTINED',
            'final_attendance_records', v_new_record_id,
            jsonb_build_object(
                'actor_type', 'EDGE_GATEWAY_NODE',
                'device_uuid', p_device_uuid,
                'session_id', p_session_id,
                'student_usn', p_student_usn,
                'quarantine_reason', v_quarantine_reason
            )
        );

        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', true,
            'conflict_reason', v_quarantine_reason
        );
    END IF;

    -- 19. Clean Insertion (Atomic transaction with policy evaluation audit)
    INSERT INTO public.final_attendance_records (
        session_id, student_id, status, verification_method,
        verified_at, captured_at, received_at, finalized_by, client_event_id,
        device_id, sync_status, conflict_flag
    ) VALUES (
        p_session_id, v_student.student_id, v_computed_status, p_verification_method,
        v_timestamp_parsed, v_timestamp_parsed, NOW(), v_sys_actor, p_client_event_id,
        v_device.device_id, CASE WHEN v_is_offline_sync THEN 'OFFLINE_SYNCED' ELSE 'SYNCED' END, false
    )
    RETURNING record_id INTO v_new_record_id;

    INSERT INTO public.audit_ledger (actor_id, action_type, target_entity, target_id, payload)
    VALUES (
        v_sys_actor,
        'EDGE_ATTENDANCE_INGESTED',
        'final_attendance_records', v_new_record_id,
        jsonb_build_object(
            'actor_type', 'EDGE_GATEWAY_NODE',
            'client_event_id', p_client_event_id,
            'device_uuid', p_device_uuid,
            'device_id', v_device.device_id,
            'student_usn', p_student_usn,
            'session_id', p_session_id,
            'submitted_status', p_status,
            'computed_status', v_computed_status,
            'verification_channel', p_verification_method,
            'grace_period_minutes', v_grace_minutes,
            'cutoff', v_cutoff,
            'captured_at', v_timestamp_parsed,
            'is_offline_sync', v_is_offline_sync,
            'clock_trusted', v_clock_trusted
        )
    );

    RETURN jsonb_build_object(
        'success', true,
        'ack_id', 'cloud-ack-' || v_new_record_id,
        'conflict', false,
        'status', v_computed_status,
        'captured_at', p_timestamp_raw
    );
END;
$$;

REVOKE ALL ON FUNCTION public.ingest_edge_attendance_record(text, text, text, text, text, uuid, text, attendance_status, verification_channel, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.ingest_edge_attendance_record(text, text, text, text, text, uuid, text, attendance_status, verification_channel, text) TO service_role, postgres;

-- ----------------------------------------------------------------------------
-- 4. Record Migration 010
-- ----------------------------------------------------------------------------
INSERT INTO supabase_migrations.schema_migrations (version, statements)
VALUES ('010', ARRAY['Phase 5.2.2.4 Complete HMAC Event Integrity & Edge Channel Alignment applied successfully.'])
ON CONFLICT (version) DO UPDATE SET
    statements = EXCLUDED.statements;
