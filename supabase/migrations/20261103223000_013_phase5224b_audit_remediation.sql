-- ============================================================================
-- MIGRATION 013: Phase 5.2.2.4B Audit Remediation & Contract Hardening
-- ============================================================================
-- 1. Drops exposed view public.v_ingestion_function_contract
-- 2. Corrects public.ingest_edge_attendance_record argument order:
--    - p_payload_raw text has NO default (9th parameter)
--    - p_verification_method verification_channel DEFAULT 'EDGE_KIOSK_AUTOMATED' (10th parameter)
--    - pronargs = 10, pronargdefaults = 1
-- 3. Hardens trigger public.enforce_policy_approval_provenance:
--    - Sets search_path = public, pg_temp
--    - Preserves historical approved_by and approved_at when inactive policies receive updates
--    - Re-approves active policies on defining-field changes (grace_period, effective_from/to)
--    - Service-role maintenance invariants strictly enforced
-- 4. Expands trigger public.log_policy_approval_audit:
--    - Sets search_path = public, pg_temp
--    - Emits comprehensive audit events: POLICY_CREATED, POLICY_ACTIVATED,
--      POLICY_REAPPROVED, POLICY_DEACTIVATED, POLICY_MODIFIED
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. DROP EXPOSED CONTRACT VIEW (OPTION A APPROVED)
-- ----------------------------------------------------------------------------
DROP VIEW IF EXISTS public.v_ingestion_function_contract CASCADE;

-- Schema alignment for session lab batch and attendance ingestion audit fields
ALTER TABLE public.lecture_sessions ADD COLUMN IF NOT EXISTS target_batch public.lab_batch_assignment NULL;
ALTER TABLE public.final_attendance_records ADD COLUMN IF NOT EXISTS client_event_id VARCHAR(64) UNIQUE;
ALTER TABLE public.final_attendance_records ADD COLUMN IF NOT EXISTS device_id UUID REFERENCES public.device_registrations(device_id);
ALTER TABLE public.final_attendance_records ADD COLUMN IF NOT EXISTS sync_status VARCHAR(50) NOT NULL DEFAULT 'SYNCED';
ALTER TABLE public.final_attendance_records ALTER COLUMN sync_status TYPE VARCHAR(50);
ALTER TABLE public.final_attendance_records ADD COLUMN IF NOT EXISTS conflict_flag BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE public.final_attendance_records ADD COLUMN IF NOT EXISTS conflict_details JSONB;

-- ----------------------------------------------------------------------------
-- 2. REMEDY POLICY APPROVAL PROVENANCE TRIGGER
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.enforce_policy_approval_provenance()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = public, pg_temp
AS $$
DECLARE
    v_caller_uid uuid;
    v_caller_role public.user_role;
    v_is_active_user boolean;
    v_user_role public.user_role;
    v_user_active boolean;
BEGIN
    v_caller_uid := auth.uid();

    -- Service-role / postgres maintenance branch
    IF v_caller_uid IS NULL THEN
        IF current_user IN ('postgres', 'service_role') THEN
            IF TG_OP = 'INSERT' THEN
                NEW.created_at := COALESCE(NEW.created_at, clock_timestamp());
                NEW.updated_at := COALESCE(NEW.updated_at, clock_timestamp());
                IF NEW.is_active THEN
                    IF NEW.approved_by IS NOT NULL THEN
                        SELECT role, is_active INTO v_user_role, v_user_active
                        FROM public.users WHERE user_id = NEW.approved_by;
                        IF NOT FOUND OR NOT v_user_active OR v_user_role NOT IN ('ADMIN', 'SYSTEM') THEN
                            RAISE EXCEPTION 'FORGED_POLICY_APPROVAL: approver is not an active ADMIN/SYSTEM user'
                                USING ERRCODE = '42501';
                        END IF;
                        NEW.approved_at := COALESCE(NEW.approved_at, clock_timestamp());
                    ELSE
                        RAISE EXCEPTION 'ACTIVE_POLICY_REQUIRES_APPROVAL: Active policy requires verified approval provenance'
                            USING ERRCODE = '42501';
                    END IF;
                ELSE
                    NEW.approved_by := NULL;
                    NEW.approved_at := NULL;
                END IF;
            ELSIF TG_OP = 'UPDATE' THEN
                NEW.updated_at := clock_timestamp();
                NEW.created_by := OLD.created_by;
                NEW.created_at := OLD.created_at;

                -- Deactivation
                IF NOT NEW.is_active AND OLD.is_active THEN
                    IF NEW.effective_to IS NULL THEN
                        NEW.effective_to := clock_timestamp();
                    END IF;
                    NEW.approved_by := OLD.approved_by;
                    NEW.approved_at := OLD.approved_at;
                -- Already inactive policy updated
                ELSIF NOT NEW.is_active AND NOT OLD.is_active THEN
                    NEW.approved_by := OLD.approved_by;
                    NEW.approved_at := OLD.approved_at;
                -- Activation
                ELSIF NEW.is_active AND NOT OLD.is_active THEN
                    IF NEW.approved_by IS NOT NULL THEN
                        SELECT role, is_active INTO v_user_role, v_user_active
                        FROM public.users WHERE user_id = NEW.approved_by;
                        IF NOT FOUND OR NOT v_user_active OR v_user_role NOT IN ('ADMIN', 'SYSTEM') THEN
                            RAISE EXCEPTION 'FORGED_POLICY_APPROVAL: approver is not an active ADMIN/SYSTEM user'
                                USING ERRCODE = '42501';
                        END IF;
                        NEW.approved_at := COALESCE(NEW.approved_at, clock_timestamp());
                    ELSE
                        RAISE EXCEPTION 'ACTIVE_POLICY_REQUIRES_APPROVAL: Active policy requires verified approval provenance'
                            USING ERRCODE = '42501';
                    END IF;
                -- Active policy defining fields change
                ELSIF NEW.is_active AND OLD.is_active THEN
                    IF NEW.grace_period_minutes IS DISTINCT FROM OLD.grace_period_minutes
                       OR NEW.effective_from IS DISTINCT FROM OLD.effective_from
                       OR NEW.effective_to IS DISTINCT FROM OLD.effective_to THEN
                        IF NEW.approved_by IS NOT NULL THEN
                            SELECT role, is_active INTO v_user_role, v_user_active
                            FROM public.users WHERE user_id = NEW.approved_by;
                            IF NOT FOUND OR NOT v_user_active OR v_user_role NOT IN ('ADMIN', 'SYSTEM') THEN
                                RAISE EXCEPTION 'FORGED_POLICY_APPROVAL: approver is not an active ADMIN/SYSTEM user'
                                    USING ERRCODE = '42501';
                            END IF;
                            NEW.approved_at := clock_timestamp();
                        ELSE
                            NEW.approved_at := clock_timestamp();
                        END IF;
                    ELSE
                        NEW.approved_by := OLD.approved_by;
                        NEW.approved_at := OLD.approved_at;
                    END IF;
                END IF;
            END IF;
            RETURN NEW;
        ELSE
            RAISE EXCEPTION 'UNAUTHENTICATED_POLICY_OPERATION: Authentication required' USING ERRCODE = '42501';
        END IF;
    END IF;

    -- Authenticated User Branch: Verify caller is active ADMIN or SYSTEM
    SELECT role, is_active INTO v_caller_role, v_is_active_user
    FROM public.users
    WHERE user_id = v_caller_uid;

    IF NOT FOUND OR NOT v_is_active_user OR v_caller_role NOT IN ('ADMIN', 'SYSTEM') THEN
        RAISE EXCEPTION 'UNAUTHORIZED_POLICY_OPERATION: Only active ADMIN or SYSTEM users may create or update attendance policies'
            USING ERRCODE = '42501';
    END IF;

    -- On INSERT:
    IF TG_OP = 'INSERT' THEN
        NEW.created_by := v_caller_uid;
        NEW.created_at := clock_timestamp();
        NEW.updated_at := clock_timestamp();

        IF NEW.is_active THEN
            NEW.approved_by := v_caller_uid;
            NEW.approved_at := clock_timestamp();
        ELSE
            NEW.approved_by := NULL;
            NEW.approved_at := NULL;
        END IF;

    -- On UPDATE:
    ELSIF TG_OP = 'UPDATE' THEN
        NEW.updated_at := clock_timestamp();
        NEW.created_by := OLD.created_by;
        NEW.created_at := OLD.created_at;

        -- Case 1: Activating an inactive policy
        IF NEW.is_active AND NOT OLD.is_active THEN
            NEW.approved_by := v_caller_uid;
            NEW.approved_at := clock_timestamp();

        -- Case 2: Deactivating an active policy (Soft-retirement)
        ELSIF NOT NEW.is_active AND OLD.is_active THEN
            IF NEW.effective_to IS NULL THEN
                NEW.effective_to := clock_timestamp();
            END IF;
            -- Preserve historical approval metadata
            NEW.approved_by := OLD.approved_by;
            NEW.approved_at := OLD.approved_at;

        -- Case 3: Policy remains active
        ELSIF NEW.is_active AND OLD.is_active THEN
            IF NEW.grace_period_minutes IS DISTINCT FROM OLD.grace_period_minutes
               OR NEW.effective_from IS DISTINCT FROM OLD.effective_from
               OR NEW.effective_to IS DISTINCT FROM OLD.effective_to THEN
                -- Re-approve active policy with authenticated caller
                NEW.approved_by := v_caller_uid;
                NEW.approved_at := clock_timestamp();
            ELSE
                -- Unrelated field change: preserve existing approval metadata
                NEW.approved_by := OLD.approved_by;
                NEW.approved_at := OLD.approved_at;
            END IF;

        -- Case 4: Already inactive policy receiving unrelated update
        ELSE
            -- Strictly preserve existing historical approval metadata
            NEW.approved_by := OLD.approved_by;
            NEW.approved_at := OLD.approved_at;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_enforce_policy_approval_provenance ON public.academic_attendance_policies;
CREATE TRIGGER trg_enforce_policy_approval_provenance
    BEFORE INSERT OR UPDATE ON public.academic_attendance_policies
    FOR EACH ROW
    EXECUTE FUNCTION public.enforce_policy_approval_provenance();

-- ----------------------------------------------------------------------------
-- 3. COMPREHENSIVE POLICY AUDIT TRIGGER (OPTION A APPROVED)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.log_policy_approval_audit()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = public, pg_temp
AS $$
DECLARE
    v_actor_id uuid;
    v_action_type varchar;
    v_source varchar;
BEGIN
    v_actor_id := auth.uid();
    IF v_actor_id IS NOT NULL THEN
        v_source := 'AUTHENTICATED_USER';
    ELSE
        v_source := 'SYSTEM_MAINTENANCE';
    END IF;

    IF TG_OP = 'INSERT' THEN
        v_action_type := 'POLICY_CREATED';
    ELSIF TG_OP = 'UPDATE' THEN
        IF NEW.is_active AND NOT OLD.is_active THEN
            v_action_type := 'POLICY_ACTIVATED';
        ELSIF NOT NEW.is_active AND OLD.is_active THEN
            v_action_type := 'POLICY_DEACTIVATED';
        ELSIF NEW.is_active AND OLD.is_active AND (
            NEW.grace_period_minutes IS DISTINCT FROM OLD.grace_period_minutes
            OR NEW.effective_from IS DISTINCT FROM OLD.effective_from
            OR NEW.effective_to IS DISTINCT FROM OLD.effective_to
        ) THEN
            v_action_type := 'POLICY_REAPPROVED';
        ELSE
            v_action_type := 'POLICY_MODIFIED';
        END IF;
    END IF;

    INSERT INTO public.audit_ledger (
        actor_id,
        action_type,
        target_entity,
        target_id,
        payload
    ) VALUES (
        v_actor_id,
        v_action_type,
        'academic_attendance_policies',
        NEW.policy_id,
        jsonb_build_object(
            'policy_id', NEW.policy_id,
            'policy_name', NEW.policy_name,
            'operation', TG_OP,
            'source', v_source,
            'before', CASE WHEN TG_OP = 'UPDATE' THEN jsonb_build_object(
                'is_active', OLD.is_active,
                'grace_period_minutes', OLD.grace_period_minutes,
                'effective_from', OLD.effective_from,
                'effective_to', OLD.effective_to,
                'approved_by', OLD.approved_by,
                'approved_at', OLD.approved_at
            ) ELSE NULL END,
            'after', jsonb_build_object(
                'is_active', NEW.is_active,
                'grace_period_minutes', NEW.grace_period_minutes,
                'effective_from', NEW.effective_from,
                'effective_to', NEW.effective_to,
                'approved_by', NEW.approved_by,
                'approved_at', NEW.approved_at
            )
        )
    );
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_log_policy_approval_audit ON public.academic_attendance_policies;
CREATE TRIGGER trg_log_policy_approval_audit
    AFTER INSERT OR UPDATE ON public.academic_attendance_policies
    FOR EACH ROW
    EXECUTE FUNCTION public.log_policy_approval_audit();

-- ----------------------------------------------------------------------------
-- 4. DROP OLD OVERLOAD AND RECREATE RPC WITH STRICT 10-ARGUMENT SIGNATURE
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
    p_payload_raw text,
    p_verification_method verification_channel DEFAULT 'EDGE_KIOSK_AUTOMATED'::verification_channel
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public', 'extensions', 'auth_ext', 'vault', 'pg_temp'
AS $function$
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
    -- 0. Database Contract: Strictly reject NULL or empty p_payload_raw (Critical 6)
    IF p_payload_raw IS NULL OR btrim(p_payload_raw) = '' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'PAYLOAD_RAW_REQUIRED',
            'details', 'Field p_payload_raw is required and must be a valid JSON-encoded string.'
        );
    END IF;

    -- 0.1 Strict Device Identifier Formatting Check (Critical 1 & Q4)
    IF starts_with(p_device_uuid, 'device_secret:') THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'INVALID_DEVICE_UUID_FORMAT',
            'details', 'Device UUID must be raw hardware_uuid, not pre-prefixed with device_secret:'
        );
    END IF;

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

    -- 2. Retrieve gateway secret strictly using canonical Vault secret name (Critical 1 & Q4)
    SELECT decrypted_secret INTO v_device_secret
    FROM vault.decrypted_secrets
    WHERE name = 'device_secret:' || p_device_uuid;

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

    -- 8. Gateway Status Submission Restriction (PRESENT only)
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

    -- 10. Timestamp Freshness & Bounded Offline-Delivery Policy (No client clock trust)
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

    -- 11. Academic Lecture Session Lifecycle Validation (Critical 3)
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

    -- Strictly enforce session lifecycle state transitions
    IF v_session.status = 'IN_PROGRESS' THEN
        -- Normal automatic attendance ingestion permitted
        NULL;
    ELSIF v_session.status = 'COMPLETED' THEN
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
    ELSIF v_session.status = 'CANCELLED' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'SESSION_CANCELLED'
        );
    ELSIF v_session.status = 'SCHEDULED' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'SESSION_NOT_STARTED'
        );
    ELSIF v_session.status = 'RESCHEDULED' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'SESSION_RESCHEDULED'
        );
    ELSIF v_session.status = 'ATTENDANCE_FINALIZING' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'SESSION_ATTENDANCE_FINALIZING',
            'details', 'Attendance finalization is underway; automatic kiosk ingestion is closed.'
        );
    ELSIF v_session.status = 'FACULTY_ARRIVED' THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'SESSION_NOT_STARTED',
            'details', 'Faculty has arrived but lecture session has not transitioned to IN_PROGRESS.'
        );
    ELSE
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

    -- 13. Course Offering Validation (Critical 2: Correct Schema - is_active & is_fixture)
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

    IF NOT v_offering.is_active OR v_offering.is_fixture THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'COURSE_OFFERING_INACTIVE_OR_FIXTURE',
            'is_active', v_offering.is_active,
            'is_fixture', v_offering.is_fixture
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

    -- 16. Server-Side Late Arrival Policy Evaluation (Option 1A - Fail-safe to PRESENT)
    SELECT COUNT(*) INTO v_active_policy_count
    FROM public.academic_attendance_policies
    WHERE is_active = true
      AND created_by IS NOT NULL
      AND approved_by IS NOT NULL
      AND approved_at IS NOT NULL
      AND effective_from <= v_timestamp_parsed
      AND (effective_to IS NULL OR effective_to > v_timestamp_parsed);

    IF v_active_policy_count = 0 THEN
        v_policy_status := 'LATE_POLICY_NOT_CONFIGURED';
        v_computed_status := 'PRESENT'::attendance_status;
        v_applied_policy_id := NULL;
        v_applied_grace_minutes := NULL;
        v_cutoff := NULL;
    ELSIF v_active_policy_count > 1 THEN
        v_policy_status := 'LATE_POLICY_AMBIGUOUS';
        v_computed_status := 'PRESENT'::attendance_status;
        v_applied_policy_id := NULL;
        v_applied_grace_minutes := NULL;
        v_cutoff := NULL;
    ELSE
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
        IF v_existing.client_event_id = p_client_event_id THEN
            RETURN jsonb_build_object(
                'success', true,
                'ack_id', 'cloud-ack-idempotent-' || v_existing.record_id,
                'conflict', false,
                'status', v_existing.status
            );
        END IF;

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
$function$;

-- ----------------------------------------------------------------------------
-- 5. PERMISSIONS ON public.ingest_edge_attendance_record
-- ----------------------------------------------------------------------------
REVOKE ALL ON FUNCTION public.ingest_edge_attendance_record(
    text, text, text, text, text, uuid, text, attendance_status, text, verification_channel
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.ingest_edge_attendance_record(
    text, text, text, text, text, uuid, text, attendance_status, text, verification_channel
) TO service_role;
