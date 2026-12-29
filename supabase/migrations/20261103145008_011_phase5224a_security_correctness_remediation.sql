-- ============================================================================
-- Migration 011: Phase 5.2.2.4A Post-Deployment Security Audit & Correctness Remediation
-- Dedicated Supabase Project: smart-attendance-platform (ncltsecnaxetotcjuddj)
--
-- Key Fixes:
-- 1. Soft-retire unapproved VTU_STANDARD_LATE_POLICY; log audit record with reason.
-- 2. Drop table default of 10 minutes from academic_attendance_policies.
-- 3. Add approval provenance columns (approved_by, approved_at) to policies table.
-- 4. Enforce check constraint for active policy approval provenance.
-- 5. Revoke all privileges from anon; grant least-privilege CRUD to authenticated;
--    Enforce strict ADMIN/SYSTEM RLS policies on academic_attendance_policies.
-- 6. Recreate public.ingest_edge_attendance_record:
--    a. Remove hardcoded 10-minute fallback.
--    b. No active policy -> status = PRESENT, policy_status = LATE_POLICY_NOT_CONFIGURED.
--    c. Multiple overlapping active policies -> status = PRESENT, policy_status = LATE_POLICY_AMBIGUOUS.
--    d. Exactly one active policy -> strict '>' boundary evaluation.
--    e. Stop trusting client-asserted clock flags. Drift > 300s -> OFFLINE_UNTRUSTED_CLOCK quarantine.
--    f. Completed-session offline delivery -> validate within scheduled window, quarantine as
--       OFFLINE_COMPLETED_SESSION for human review.
--    g. Fail-closed lab batch validation with immutable audit rejections.
-- 7. Reconcile migration 010 name in supabase_migrations.schema_migrations and record migration 011.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Metadata Reconciliation for Migration 010
-- ----------------------------------------------------------------------------
UPDATE supabase_migrations.schema_migrations
SET name = '010_phase5224_complete_hmac_and_edge_channel_alignment'
WHERE version = '010' AND (name IS NULL OR name = '');

-- ----------------------------------------------------------------------------
-- 2. Policy Table Hardening & Soft-Retirement of Unapproved Seeded Policy
-- ----------------------------------------------------------------------------
-- Add approval provenance columns
ALTER TABLE public.academic_attendance_policies 
ADD COLUMN IF NOT EXISTS approved_by UUID REFERENCES public.users(user_id),
ADD COLUMN IF NOT EXISTS approved_at TIMESTAMPTZ;

-- Drop unapproved 10-minute table default
ALTER TABLE public.academic_attendance_policies 
ALTER COLUMN grace_period_minutes DROP DEFAULT;

-- Soft-retire unapproved seeded policy
UPDATE public.academic_attendance_policies
SET is_active = false,
    effective_to = NOW(),
    updated_at = NOW()
WHERE policy_name = 'VTU_STANDARD_LATE_POLICY'
  AND is_active = true;

-- Record audit evidence for policy retirement
INSERT INTO public.audit_ledger (
    actor_id,
    action_type,
    target_entity,
    target_id,
    payload
)
SELECT 
    'e90cf5a6-5f36-46cd-cf58-945f88ce2e33'::uuid,
    'ATTENDANCE_POLICY_RETIRED_UNAPPROVED',
    'academic_attendance_policies',
    policy_id,
    jsonb_build_object(
        'policy_name', policy_name,
        'grace_period_minutes', grace_period_minutes,
        'reason', 'The seeded ten-minute rule had no verified institutional approval. Soft-retired per Phase 5.2.2.4A security remediation.',
        'retired_at', NOW()
    )
FROM public.academic_attendance_policies
WHERE policy_name = 'VTU_STANDARD_LATE_POLICY';

-- Add check constraint: active policies must have valid creator and approval provenance
ALTER TABLE public.academic_attendance_policies
DROP CONSTRAINT IF EXISTS check_policy_approval_provenance;

ALTER TABLE public.academic_attendance_policies
ADD CONSTRAINT check_policy_approval_provenance
CHECK (NOT is_active OR (created_by IS NOT NULL AND approved_by IS NOT NULL AND approved_at IS NOT NULL));

-- ----------------------------------------------------------------------------
-- 3. Least-Privilege Table Grants & RLS on academic_attendance_policies
-- ----------------------------------------------------------------------------
REVOKE ALL ON TABLE public.academic_attendance_policies FROM PUBLIC, anon;
REVOKE ALL ON TABLE public.academic_attendance_policies FROM authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.academic_attendance_policies TO authenticated;
GRANT ALL ON TABLE public.academic_attendance_policies TO service_role, postgres;

ALTER TABLE public.academic_attendance_policies ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Allow read access to academic attendance policies" ON public.academic_attendance_policies;
DROP POLICY IF EXISTS "Allow authenticated read access to academic attendance policies" ON public.academic_attendance_policies;
DROP POLICY IF EXISTS "Admins manage academic attendance policies" ON public.academic_attendance_policies;
DROP POLICY IF EXISTS "Admins insert academic attendance policies" ON public.academic_attendance_policies;
DROP POLICY IF EXISTS "Admins update academic attendance policies" ON public.academic_attendance_policies;
DROP POLICY IF EXISTS "Admins delete academic attendance policies" ON public.academic_attendance_policies;

-- SELECT: Authenticated users can read policy definitions
CREATE POLICY "Allow authenticated read access to academic attendance policies"
ON public.academic_attendance_policies
FOR SELECT TO authenticated
USING (true);

-- INSERT: Authenticated ADMIN/SYSTEM users only, enforcing created_by = auth.uid()
CREATE POLICY "Admins insert academic attendance policies"
ON public.academic_attendance_policies
FOR INSERT TO authenticated
WITH CHECK (
    auth.uid() = created_by
    AND (SELECT auth_ext.current_user_role()) = ANY (ARRAY['ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

-- UPDATE: Authenticated ADMIN/SYSTEM users only
CREATE POLICY "Admins update academic attendance policies"
ON public.academic_attendance_policies
FOR UPDATE TO authenticated
USING (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
)
WITH CHECK (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

-- DELETE: Authenticated ADMIN/SYSTEM users only
CREATE POLICY "Admins delete academic attendance policies"
ON public.academic_attendance_policies
FOR DELETE TO authenticated
USING (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

-- ----------------------------------------------------------------------------
-- 4. Hardened Edge Ingestion Stored Procedure
-- ----------------------------------------------------------------------------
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
    v_is_offline_drift BOOLEAN := false;
    v_is_completed_session BOOLEAN := false;
    v_payload_json JSONB;
    v_session RECORD;
    v_offering RECORD;
    v_student RECORD;
    v_enrollment RECORD;
    v_existing RECORD;
    v_active_policy_count INTEGER := 0;
    v_applied_policy RECORD;
    v_applied_policy_id UUID := NULL;
    v_applied_grace_minutes INTEGER := NULL;
    v_policy_status TEXT := 'LATE_POLICY_NOT_CONFIGURED';
    v_cutoff TIMESTAMPTZ := NULL;
    v_computed_status attendance_status := 'PRESENT'::attendance_status;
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
            'error', 'DEVICE_INACTIVE',
            'device_status', v_device.status
        );
    END IF;

    -- 2. Retrieve gateway secret securely from Supabase Vault
    SELECT decrypted_secret INTO v_device_secret
    FROM vault.decrypted_secrets
    WHERE name = 'device_secret:' || p_device_uuid
       OR name = 'device_secret:' || v_device.device_id
       OR name = 'gateway_device_secret_' || v_device.device_id
       OR name = 'gateway_device_secret_' || p_device_uuid
    LIMIT 1;

    IF v_device_secret IS NULL THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'DEVICE_SECRET_NOT_PROVISIONED_IN_VAULT'
        );
    END IF;

    -- 3. Construct 10-Field Version 1 Canonical Message (Length-Prefixed Strict UTF-8 Bytes)
    v_canonical_msg := 'v1' || E'\n' ||
        octet_length(convert_to(p_device_uuid, 'UTF8')) || ':' || p_device_uuid || E'\n' ||
        octet_length(convert_to(p_timestamp_raw, 'UTF8')) || ':' || p_timestamp_raw || E'\n' ||
        octet_length(convert_to(p_nonce, 'UTF8')) || ':' || p_nonce || E'\n' ||
        octet_length(convert_to(p_client_event_id, 'UTF8')) || ':' || p_client_event_id || E'\n' ||
        octet_length(convert_to(lower(p_session_id::text), 'UTF8')) || ':' || lower(p_session_id::text) || E'\n' ||
        octet_length(convert_to(p_student_usn, 'UTF8')) || ':' || p_student_usn || E'\n' ||
        octet_length(convert_to(p_status::text, 'UTF8')) || ':' || p_status::text || E'\n' ||
        octet_length(convert_to(p_verification_method::text, 'UTF8')) || ':' || p_verification_method::text || E'\n' ||
        octet_length(convert_to(p_payload_raw, 'UTF8')) || ':' || p_payload_raw;

    -- Compute expected HMAC-SHA256 signature
    v_expected_sig := lower(encode(extensions.hmac(
        convert_to(v_canonical_msg, 'UTF8'),
        convert_to(v_device_secret, 'UTF8'),
        'sha256'
    ), 'hex'));

    -- 4. Constant-Time Signature Comparison (auth_ext restricted to postgres)
    IF NOT auth_ext.constant_time_compare_hex64(p_signature, v_expected_sig) THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'INVALID_HMAC_SIGNATURE'
        );
    END IF;

    -- 5. Atomic Nonce Consumption (Only reached after valid HMAC)
    BEGIN
        INSERT INTO public.ingested_nonces (
            device_hardware_uuid,
            nonce,
            consumed_at
        ) VALUES (
            p_device_uuid,
            p_nonce,
            NOW()
        );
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

    IF to_char(v_timestamp_parsed AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"') <> p_timestamp_raw THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'INVALID_TIMESTAMP_NONCANONICAL',
            'details', 'Timestamp normalization mismatch'
        );
    END IF;

    -- 7. Parse Payload JSON for diagnostic metadata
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

    -- 9. Gateway Verification Channel Alignment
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

    -- 10. Timestamp Freshness & Bounded Offline-Delivery Policy (Critical 2: No client clock trust)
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

    -- Any event with age > 300s is flagged for offline quarantine (client clock assertions ignored)
    v_is_offline_drift := (v_drift_seconds > 300);

    -- 11. Academic Lecture Session Lifecycle Validation (Critical 3: Option 2A)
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

    -- Session status checks
    IF v_session.status = 'CANCELLED' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'SESSION_CANCELLED'
        );
    END IF;

    IF v_session.status = 'SCHEDULED' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'SESSION_NOT_STARTED'
        );
    END IF;

    IF v_session.status = 'RESCHEDULED' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'SESSION_RESCHEDULED'
        );
    END IF;

    IF v_session.status = 'COMPLETED' THEN
        -- Eligible completed-session offline event: validate captured_at within scheduled window
        IF v_timestamp_parsed < v_session.scheduled_start OR v_timestamp_parsed > v_session.scheduled_end THEN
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
        v_is_completed_session := true;
    ELSIF v_session.status NOT IN ('IN_PROGRESS', 'ATTENDANCE_FINALIZING') THEN
        -- Unknown / unsupported session status fails closed
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'SESSION_INVALID_STATUS',
            'session_status', v_session.status
        );
    END IF;

    -- 12. Student Existence & Active Account Check (JOIN to public.users)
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

    -- 13. Course Offering Validation
    SELECT * INTO v_offering 
    FROM public.course_offerings 
    WHERE offering_id = v_session.offering_id;

    IF NOT FOUND THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'COURSE_OFFERING_NOT_FOUND'
        );
    END IF;

    IF v_offering.status <> 'ACTIVE' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'COURSE_OFFERING_INACTIVE_OR_FIXTURE',
            'offering_status', v_offering.status
        );
    END IF;

    -- 14. Student Enrollment Validation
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

    -- 15. Fail-Closed Laboratory Batch Validation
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

    -- 16. Server-Side Late Arrival Policy Evaluation (Critical 1: Option 1A - Fail-safe to PRESENT)
    -- Count approved active policies effective at captured_at
    SELECT COUNT(*) INTO v_active_policy_count
    FROM public.academic_attendance_policies
    WHERE is_active = true
      AND created_by IS NOT NULL
      AND approved_by IS NOT NULL
      AND approved_at IS NOT NULL
      AND effective_from <= v_timestamp_parsed
      AND (effective_to IS NULL OR effective_to > v_timestamp_parsed);

    IF v_active_policy_count = 0 THEN
        -- No approved active policy: Record as PRESENT, log LATE_POLICY_NOT_CONFIGURED
        v_policy_status := 'LATE_POLICY_NOT_CONFIGURED';
        v_computed_status := 'PRESENT'::attendance_status;
        v_applied_policy_id := NULL;
        v_applied_grace_minutes := NULL;
        v_cutoff := NULL;
    ELSIF v_active_policy_count > 1 THEN
        -- Ambiguous overlapping active policies: Record as PRESENT, log LATE_POLICY_AMBIGUOUS
        v_policy_status := 'LATE_POLICY_AMBIGUOUS';
        v_computed_status := 'PRESENT'::attendance_status;
        v_applied_policy_id := NULL;
        v_applied_grace_minutes := NULL;
        v_cutoff := NULL;
    ELSE
        -- Exactly one approved active policy applies
        SELECT policy_id, grace_period_minutes INTO v_applied_policy
        FROM public.academic_attendance_policies
        WHERE is_active = true
          AND created_by IS NOT NULL
          AND approved_by IS NOT NULL
          AND approved_at IS NOT NULL
          AND effective_from <= v_timestamp_parsed
          AND (effective_to IS NULL OR effective_to > v_timestamp_parsed)
        LIMIT 1;

        v_applied_policy_id := v_applied_policy.policy_id;
        v_applied_grace_minutes := v_applied_policy.grace_period_minutes;
        v_policy_status := 'LATE_POLICY_ACTIVE';
        v_cutoff := v_session.scheduled_start + (v_applied_grace_minutes || ' minutes')::interval;

        -- Strict '>' boundary rule: at exactly cutoff, status is PRESENT
        IF v_timestamp_parsed > v_cutoff THEN
            v_computed_status := 'LATE'::attendance_status;
        ELSE
            v_computed_status := 'PRESENT'::attendance_status;
        END IF;
    END IF;

    -- 17. Duplicate / Conflict Handling against Existing Records
    SELECT * INTO v_existing 
    FROM public.final_attendance_records 
    WHERE session_id = p_session_id AND student_id = v_student.student_id;

    IF FOUND THEN
        -- Idempotent submission with identical client_event_id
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
                    'quarantined_at', NOW(),
                    'drift_seconds', v_drift_seconds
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
                    'incoming_status', v_computed_status,
                    'drift_seconds', v_drift_seconds
                )
            );

            RETURN jsonb_build_object(
                'success', false,
                'ack_id', NULL,
                'conflict', true,
                'conflict_reason', 'State collision quarantined as CONFLICT_REVIEW for faculty/admin review'
            );
        END IF;

        -- Duplicate with same status: Return duplicate acknowledge
        RETURN jsonb_build_object(
            'success', true,
            'ack_id', 'cloud-ack-duplicate-' || v_existing.record_id,
            'conflict', false,
            'status', v_existing.status
        );
    END IF;

    -- 18. Quarantine Scenario A: Completed Session Offline Delivery (Option 2A)
    IF v_is_completed_session THEN
        INSERT INTO public.final_attendance_records (
            session_id, student_id, status, verification_method,
            verified_at, captured_at, received_at, finalized_by, client_event_id,
            device_id, sync_status, conflict_flag, conflict_details
        ) VALUES (
            p_session_id, v_student.student_id, 'CONFLICT_REVIEW'::attendance_status, p_verification_method,
            v_timestamp_parsed, v_timestamp_parsed, NOW(), v_sys_actor, p_client_event_id,
            v_device.device_id, 'OFFLINE_COMPLETED_SESSION', true,
            jsonb_build_object(
                'reason', 'Session completed; queued offline event quarantined for human review',
                'session_status', 'COMPLETED',
                'captured_at', v_timestamp_parsed,
                'received_at', NOW(),
                'drift_seconds', v_drift_seconds,
                'scheduled_start', v_session.scheduled_start,
                'scheduled_end', v_session.scheduled_end,
                'client_event_id', p_client_event_id,
                'policy_status', v_policy_status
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
            'OFFLINE_COMPLETED_SESSION: Session completed; queued offline event quarantined for human review',
            'PENDING_HUMAN_REVIEW'
        );

        INSERT INTO public.audit_ledger (actor_id, action_type, target_entity, target_id, payload)
        VALUES (
            v_sys_actor,
            'ATTENDANCE_OFFLINE_COMPLETED_SESSION_QUARANTINED',
            'final_attendance_records', v_new_record_id,
            jsonb_build_object(
                'actor_type', 'EDGE_GATEWAY_NODE',
                'device_uuid', p_device_uuid,
                'device_id', v_device.device_id,
                'session_id', p_session_id,
                'student_usn', p_student_usn,
                'captured_at', v_timestamp_parsed,
                'received_at', NOW(),
                'drift_seconds', v_drift_seconds,
                'quarantine_reason', 'OFFLINE_COMPLETED_SESSION'
            )
        );

        RETURN jsonb_build_object(
            'success', true,
            'ack_id', 'cloud-ack-completed-quarantine-' || v_new_record_id,
            'conflict', true,
            'conflict_reason', 'OFFLINE_COMPLETED_SESSION: Session completed; queued offline event quarantined for human review',
            'status', 'CONFLICT_REVIEW'
        );
    END IF;

    -- 19. Quarantine Scenario B: Untrusted Device Clock Drift (> 300s during active session)
    IF v_is_offline_drift THEN
        INSERT INTO public.final_attendance_records (
            session_id, student_id, status, verification_method,
            verified_at, captured_at, received_at, finalized_by, client_event_id,
            device_id, sync_status, conflict_flag, conflict_details
        ) VALUES (
            p_session_id, v_student.student_id, 'CONFLICT_REVIEW'::attendance_status, p_verification_method,
            v_timestamp_parsed, v_timestamp_parsed, NOW(), v_sys_actor, p_client_event_id,
            v_device.device_id, 'OFFLINE_UNTRUSTED_CLOCK', true,
            jsonb_build_object(
                'reason', 'Event captured ' || round(v_drift_seconds::numeric, 1) || 's ago without independent time attestation',
                'captured_at', v_timestamp_parsed,
                'received_at', NOW(),
                'drift_seconds', v_drift_seconds,
                'client_clock_claims', v_payload_json->'clock_info',
                'client_event_id', p_client_event_id,
                'policy_status', v_policy_status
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
            'OFFLINE_UNTRUSTED_CLOCK: Event captured ' || round(v_drift_seconds::numeric, 1) || 's ago without independent time attestation',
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
                'device_id', v_device.device_id,
                'session_id', p_session_id,
                'student_usn', p_student_usn,
                'captured_at', v_timestamp_parsed,
                'received_at', NOW(),
                'drift_seconds', v_drift_seconds,
                'quarantine_reason', 'OFFLINE_UNTRUSTED_CLOCK'
            )
        );

        RETURN jsonb_build_object(
            'success', true,
            'ack_id', 'cloud-ack-clock-quarantine-' || v_new_record_id,
            'conflict', true,
            'conflict_reason', 'OFFLINE_UNTRUSTED_CLOCK: Event captured ' || round(v_drift_seconds::numeric, 1) || 's ago without independent time attestation',
            'status', 'CONFLICT_REVIEW'
        );
    END IF;

    -- 20. Clean Real-time Insertion (IN_PROGRESS session, drift <= 300s)
    INSERT INTO public.final_attendance_records (
        session_id, student_id, status, verification_method,
        verified_at, captured_at, received_at, finalized_by, client_event_id,
        device_id, sync_status, conflict_flag
    ) VALUES (
        p_session_id, v_student.student_id, v_computed_status, p_verification_method,
        v_timestamp_parsed, v_timestamp_parsed, NOW(), v_sys_actor, p_client_event_id,
        v_device.device_id, 'SYNCED', false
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
            'policy_id', v_applied_policy_id,
            'applied_grace_period', v_applied_grace_minutes,
            'policy_status', v_policy_status,
            'cutoff', v_cutoff,
            'captured_at', v_timestamp_parsed,
            'received_at', NOW(),
            'drift_seconds', v_drift_seconds
        )
    );

    RETURN jsonb_build_object(
        'success', true,
        'ack_id', 'cloud-ack-' || v_new_record_id,
        'conflict', false,
        'status', v_computed_status,
        'computed_status', v_computed_status,
        'policy_status', v_policy_status,
        'captured_at', p_timestamp_raw
    );
END;
$$;

REVOKE ALL ON FUNCTION public.ingest_edge_attendance_record(text, text, text, text, text, uuid, text, attendance_status, verification_channel, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.ingest_edge_attendance_record(text, text, text, text, text, uuid, text, attendance_status, verification_channel, text) TO service_role, postgres;

-- ----------------------------------------------------------------------------
-- 5. Record Migration 011
-- ----------------------------------------------------------------------------
INSERT INTO supabase_migrations.schema_migrations (version, name, statements)
VALUES (
    '011',
    '011_phase5224a_security_correctness_remediation',
    ARRAY['Phase 5.2.2.4A Post-Deployment Security Audit & Correctness Remediation applied successfully.']
)
ON CONFLICT (version) DO UPDATE SET
    name = EXCLUDED.name,
    statements = EXCLUDED.statements;
