-- Phase 5.2.2.2: Final Live Database Security Closure
-- Supabase Project: smart-attendance-platform (ncltsecnaxetotcjuddj)

-- ============================================================================
-- 1. STALE TIMETABLE SLOTS DEACTIVATION (Option 3A)
-- ============================================================================

UPDATE public.timetable_slots
SET is_active = false
WHERE slot_id IN (
    '3e8b728b-c6c1-4b0a-9cea-f72c7a1628f4',
    '29235270-9316-4228-9a73-015171189d4a',
    '5d4549d0-6362-4785-a4c5-517abc1b45a7',
    '8c32cc06-e114-4445-95cb-8c04aadd11e9'
);

-- ============================================================================
-- 2. SYNTHETIC TEST FIXTURE STUDENT DEACTIVATION
-- ============================================================================

UPDATE public.users
SET is_active = false
WHERE user_id = 'a56ec162-1b92-42ef-8b14-501b44ea8a99';

-- ============================================================================
-- 3. REMOVE PLAINTEXT CREDENTIALS FROM EXPOSED DEVICE TABLE
-- ============================================================================

ALTER TABLE public.device_registrations DROP COLUMN IF EXISTS shared_secret;

-- ============================================================================
-- 4. HARDEN HANDLE_NEW_USER (No UUID reassignment, no auto-role elevation)
-- ============================================================================

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
DECLARE
    v_existing_user RECORD;
BEGIN
    SELECT * INTO v_existing_user 
    FROM public.users 
    WHERE email = LOWER(NEW.email);

    IF FOUND THEN
        -- NEVER reassign user_id or automatically reactivate suspended accounts
        IF v_existing_user.user_id = NEW.id THEN
            UPDATE public.users
            SET full_name = COALESCE(NEW.raw_user_meta_data->>'full_name', v_existing_user.full_name)
            WHERE user_id = NEW.id;
        END IF;
    ELSE
        -- New unprovisioned user: inactive STUDENT by default, client-supplied roles ignored
        INSERT INTO public.users (user_id, email, full_name, role, is_active)
        VALUES (
            NEW.id,
            LOWER(NEW.email),
            COALESCE(NEW.raw_user_meta_data->>'full_name', split_part(NEW.email, '@', 1)),
            'STUDENT'::public.user_role,
            false
        )
        ON CONFLICT (user_id) DO NOTHING;
    END IF;

    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION public.handle_new_user() FROM PUBLIC, anon, authenticated;

-- ============================================================================
-- 5. HARDEN PRIVILEGED FUNCTIONS & RESTRICT EXECUTE GRANTS
-- ============================================================================

-- Restrict finalize_student_identity_transition to service_role only
REVOKE ALL ON FUNCTION public.finalize_student_identity_transition() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.finalize_student_identity_transition() TO service_role, postgres;

-- Hardened approve_attendance_correction_proposal (Strict Role Verification)
CREATE OR REPLACE FUNCTION public.approve_attendance_correction_proposal(
    p_proposal_id UUID,
    p_notes TEXT DEFAULT 'Approved by academic reviewer'
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, extensions, pg_temp
AS $$
DECLARE
    v_prop RECORD;
    v_reviewer_role user_role;
    v_reviewer_id UUID := auth.uid();
BEGIN
    IF v_reviewer_id IS NULL AND current_user NOT IN ('postgres', 'service_role') THEN
        RAISE EXCEPTION 'Authentication required.';
    END IF;

    v_reviewer_role := auth_user_role();
    IF v_reviewer_role NOT IN ('HOD', 'DEAN', 'ADMIN', 'SYSTEM') AND current_user NOT IN ('postgres', 'service_role') THEN
        RAISE EXCEPTION 'Unauthorized: Only an academic administrator (HOD/Dean/Admin) can approve attendance correction proposals.';
    END IF;

    SELECT * INTO v_prop 
    FROM attendance_correction_proposals 
    WHERE proposal_id = p_proposal_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Proposal not found.';
    END IF;

    IF v_prop.status <> 'PENDING' THEN
        RAISE EXCEPTION 'Proposal is already adjudicated.';
    END IF;

    -- Update or insert final attendance record
    INSERT INTO final_attendance_records (
        session_id, student_id, status, verification_method,
        verified_at, finalized_by, sync_status, conflict_flag
    ) VALUES (
        v_prop.session_id, v_prop.student_id, v_prop.proposed_status,
        'TEACHER_MANUAL_OVERRIDE', NOW(), COALESCE(v_reviewer_id, 'e90cf5a6-5f36-46cd-cf58-945f88ce2e33'::uuid), 'SYNCED', false
    )
    ON CONFLICT (session_id, student_id) DO UPDATE SET
        status = EXCLUDED.status,
        verification_method = EXCLUDED.verification_method,
        verified_at = EXCLUDED.verified_at,
        finalized_by = EXCLUDED.finalized_by,
        conflict_flag = false;

    -- Mark proposal approved
    UPDATE attendance_correction_proposals SET
        status = 'APPROVED',
        reviewed_by = COALESCE(v_reviewer_id, 'e90cf5a6-5f36-46cd-cf58-945f88ce2e33'::uuid),
        review_notes = p_notes,
        reviewed_at = NOW()
    WHERE proposal_id = p_proposal_id;

    -- Audit log
    INSERT INTO audit_ledger (actor_id, action_type, target_entity, target_id, payload)
    VALUES (
        COALESCE(v_reviewer_id, 'e90cf5a6-5f36-46cd-cf58-945f88ce2e33'::uuid), 'ATTENDANCE_PROPOSAL_APPROVED',
        'attendance_correction_proposals', p_proposal_id,
        jsonb_build_object(
            'session_id', v_prop.session_id,
            'student_id', v_prop.student_id,
            'old_status', v_prop.current_status,
            'new_status', v_prop.proposed_status,
            'reason', v_prop.reason
        )
    );

    RETURN jsonb_build_object(
        'success', true,
        'proposal_id', p_proposal_id,
        'new_status', v_prop.proposed_status
    );
END;
$$;

REVOKE ALL ON FUNCTION public.approve_attendance_correction_proposal(uuid, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.approve_attendance_correction_proposal(uuid, text) TO authenticated, service_role, postgres;

-- Make auth_user_role SECURITY INVOKER to eliminate linter warning
ALTER FUNCTION public.auth_user_role() SECURITY INVOKER;
REVOKE ALL ON FUNCTION public.auth_user_role() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.auth_user_role() TO authenticated, service_role, postgres;

-- ============================================================================
-- 6. HARDEN EDGE INGESTION OPERATION (Vault-Backed & Service-Role Only)
-- ============================================================================

CREATE OR REPLACE FUNCTION public.ingest_edge_attendance_record(
    p_device_uuid VARCHAR(100),
    p_timestamp TIMESTAMPTZ,
    p_nonce VARCHAR(64),
    p_signature VARCHAR(64),
    p_client_event_id VARCHAR(64),
    p_session_id UUID,
    p_student_usn VARCHAR(50),
    p_status public.attendance_status,
    p_verification_method public.verification_channel DEFAULT 'EDGE_KIOSK_AUTOMATED',
    p_payload JSONB DEFAULT '{}'::jsonb
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, vault, extensions, pg_temp
AS $$
DECLARE
    v_device RECORD;
    v_device_secret TEXT;
    v_expected_sig VARCHAR(64);
    v_canonical_msg TEXT;
    v_drift_seconds DOUBLE PRECISION;
    v_session RECORD;
    v_offering RECORD;
    v_student RECORD;
    v_enrollment RECORD;
    v_existing RECORD;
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

    -- 2. Retrieve device HMAC secret securely from Supabase Vault (NO fallback to hash!)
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

    -- 3. Verify HMAC BEFORE consuming nonce
    v_canonical_msg := p_device_uuid || ':' || to_char(p_timestamp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"') || ':' || p_nonce || ':' || (p_payload::text);
    v_expected_sig := encode(hmac(v_canonical_msg::bytea, v_device_secret::bytea, 'sha256'), 'hex');

    IF p_signature <> v_expected_sig THEN
        v_canonical_msg := p_device_uuid || ':' || to_char(p_timestamp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') || ':' || p_nonce || ':' || (p_payload::text);
        v_expected_sig := encode(hmac(v_canonical_msg::bytea, v_device_secret::bytea, 'sha256'), 'hex');
    END IF;

    IF p_signature <> v_expected_sig THEN
        v_canonical_msg := p_device_uuid || ':' || (p_timestamp::text) || ':' || p_nonce || ':' || (p_payload::text);
        v_expected_sig := encode(hmac(v_canonical_msg::bytea, v_device_secret::bytea, 'sha256'), 'hex');
    END IF;

    -- Constant-time signature comparison using SHA-256 digest
    IF length(p_signature) <> 64 OR digest(lower(p_signature), 'sha256') <> digest(lower(v_expected_sig), 'sha256') THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'INVALID_HMAC_SIGNATURE'
        );
    END IF;

    -- 4. Timestamp freshness check (< 300 seconds window)
    v_drift_seconds := ABS(EXTRACT(EPOCH FROM (NOW() - p_timestamp)));
    IF v_drift_seconds > 300 THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'TIMESTAMP_DRIFT_EXCEEDED',
            'drift_seconds', v_drift_seconds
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

    -- 6. Academic lecture session check (MUST be IN_PROGRESS)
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

    -- 7. Student existence check
    SELECT * INTO v_student 
    FROM public.students 
    WHERE usn = p_student_usn;

    IF NOT FOUND THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'STUDENT_NOT_FOUND_FOR_USN'
        );
    END IF;

    -- 8. Enrolment, Section & Academic Year check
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

    -- 9. Lab batch validation (if session specifies target_batch)
    IF v_session.target_batch IS NOT NULL THEN
        IF v_enrollment.lab_batch IS NOT NULL AND v_enrollment.lab_batch::text <> v_session.target_batch::text THEN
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

    -- 10. Duplicate / Conflict Quarantine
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
        IF v_existing.status <> p_status THEN
            UPDATE public.final_attendance_records
            SET status = 'CONFLICT_REVIEW',
                conflict_flag = true,
                conflict_details = jsonb_build_object(
                    'incoming_event_id', p_client_event_id,
                    'incoming_status', p_status,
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
                p_client_event_id, p_payload,
                'Authoritative record (' || v_existing.status || ') conflicted with incoming edge kiosk report (' || p_status || ')',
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
                    'incoming_status', p_status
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

    -- 11. Clean insertion (Atomic transaction with system/device actor)
    INSERT INTO public.final_attendance_records (
        session_id, student_id, status, verification_method,
        verified_at, finalized_by, client_event_id,
        device_id, sync_status, conflict_flag
    ) VALUES (
        p_session_id, v_student.student_id, p_status, p_verification_method,
        p_timestamp, v_sys_actor, p_client_event_id,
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
            'status', p_status
        )
    );

    RETURN jsonb_build_object(
        'success', true,
        'ack_id', 'cloud-ack-' || v_new_record_id,
        'conflict', false,
        'status', p_status
    );
END;
$$;

REVOKE ALL ON FUNCTION public.ingest_edge_attendance_record FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.ingest_edge_attendance_record TO service_role, postgres;
