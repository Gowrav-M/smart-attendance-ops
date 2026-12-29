-- ============================================================================
-- Migration 009: Phase 5.2.2.3 Critical Authorization & Ingestion Hardening
-- Project: Smart Attendance Monitoring System (IoT Based)
-- Target: Dedicated Supabase 'smart-attendance-platform' (ncltsecnaxetotcjuddj)
--
-- 1. Private Role Helper: auth_ext.current_user_role() (Private schema, non-exposed)
-- 2. Update all RLS policies to (SELECT auth_ext.current_user_role())
-- 3. Drop/Revoke public.auth_user_role()
-- 4. Fixed-length constant-time HMAC comparison: auth_ext.constant_time_compare_hex64()
-- 5. Hardened Human Reviewer Approval: public.approve_attendance_correction_proposal()
-- 6. Private System Reviewer Procedure: internal.system_approve_attendance_correction_proposal()
-- 7. Hardened Edge Attendance Ingestion: public.ingest_edge_attendance_record()
--    - Fail-closed lab batch validation (Option 4B)
--    - Active student check (users.is_active = true)
--    - Active course offering check (is_active = true, is_fixture = false)
--    - Immutable audit ledger rejection recording
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Private Schema auth_ext & Role Lookup Helper
-- ----------------------------------------------------------------------------
CREATE SCHEMA IF NOT EXISTS auth_ext;
REVOKE ALL ON SCHEMA auth_ext FROM PUBLIC;
GRANT USAGE ON SCHEMA auth_ext TO anon, authenticated, service_role, postgres;

CREATE OR REPLACE FUNCTION auth_ext.current_user_role()
RETURNS public.user_role
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
    SELECT u.role 
    FROM public.users u 
    WHERE u.user_id = auth.uid() 
      AND u.is_active = true;
$$;

REVOKE ALL ON FUNCTION auth_ext.current_user_role() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_ext.current_user_role() TO anon, authenticated, service_role, postgres;

-- ----------------------------------------------------------------------------
-- 2. Update Table RLS Policies to use (SELECT auth_ext.current_user_role())
-- ----------------------------------------------------------------------------

-- public.users
DROP POLICY IF EXISTS "Users view own profile or faculty/admin view profiles" ON public.users;
CREATE POLICY "Users view own profile or faculty/admin view profiles" ON public.users
FOR SELECT USING (
    (user_id = (SELECT auth.uid()))
    OR ((SELECT auth_ext.current_user_role()) = ANY (ARRAY['FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role]))
);

DROP POLICY IF EXISTS "Admin full manage users" ON public.users;
CREATE POLICY "Admin full manage users" ON public.users
FOR ALL USING (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

-- public.students
DROP POLICY IF EXISTS "Read student directory" ON public.students;
CREATE POLICY "Read student directory" ON public.students
FOR SELECT USING (
    (student_id = (SELECT auth.uid()))
    OR ((SELECT auth_ext.current_user_role()) = ANY (ARRAY['FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role]))
);

-- public.final_attendance_records
DROP POLICY IF EXISTS "Faculty view assigned attendance" ON public.final_attendance_records;
CREATE POLICY "Faculty view assigned attendance" ON public.final_attendance_records
FOR SELECT USING (
    ((SELECT auth_ext.current_user_role()) = ANY (ARRAY['HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role]))
    OR (
        ((SELECT auth_ext.current_user_role()) = 'FACULTY'::public.user_role)
        AND (session_id IN (
            SELECT ls.session_id
            FROM public.lecture_sessions ls
            JOIN public.course_offerings co ON ls.offering_id = co.offering_id
            WHERE co.primary_faculty_id = (SELECT auth.uid()) OR ls.actual_faculty_id = (SELECT auth.uid())
        ))
    )
);

DROP POLICY IF EXISTS "Faculty and admin insert attendance" ON public.final_attendance_records;
CREATE POLICY "Faculty and admin insert attendance" ON public.final_attendance_records
FOR INSERT WITH CHECK (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

DROP POLICY IF EXISTS "Faculty and admin update attendance" ON public.final_attendance_records;
CREATE POLICY "Faculty and admin update attendance" ON public.final_attendance_records
FOR UPDATE USING (
    ((SELECT auth_ext.current_user_role()) = ANY (ARRAY['HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role]))
    OR (
        ((SELECT auth_ext.current_user_role()) = 'FACULTY'::public.user_role)
        AND (session_id IN (
            SELECT ls.session_id
            FROM public.lecture_sessions ls
            JOIN public.course_offerings co ON ls.offering_id = co.offering_id
            WHERE co.primary_faculty_id = (SELECT auth.uid()) OR ls.actual_faculty_id = (SELECT auth.uid())
        ))
    )
);

-- public.attendance_conflicts
DROP POLICY IF EXISTS "Faculty and admin view conflicts" ON public.attendance_conflicts;
CREATE POLICY "Faculty and admin view conflicts" ON public.attendance_conflicts
FOR SELECT USING (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

DROP POLICY IF EXISTS "Admin and faculty resolve conflicts" ON public.attendance_conflicts;
CREATE POLICY "Admin and faculty resolve conflicts" ON public.attendance_conflicts
FOR ALL USING (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

-- public.student_correction_requests
DROP POLICY IF EXISTS "Faculty and admin view all correction requests" ON public.student_correction_requests;
CREATE POLICY "Faculty and admin view all correction requests" ON public.student_correction_requests
FOR SELECT USING (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

DROP POLICY IF EXISTS "Faculty and admin adjudicate correction requests" ON public.student_correction_requests;
CREATE POLICY "Faculty and admin adjudicate correction requests" ON public.student_correction_requests
FOR UPDATE USING (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

-- public.audit_ledger
DROP POLICY IF EXISTS "Admin and system view audit ledger" ON public.audit_ledger;
CREATE POLICY "Admin and system view audit ledger" ON public.audit_ledger
FOR SELECT USING (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['ADMIN'::public.user_role, 'DEAN'::public.user_role, 'SYSTEM'::public.user_role])
);

-- public.student_enrollments
DROP POLICY IF EXISTS "View own enrollment or faculty/admin" ON public.student_enrollments;
CREATE POLICY "View own enrollment or faculty/admin" ON public.student_enrollments
FOR SELECT USING (
    (student_id = (SELECT auth.uid()))
    OR ((SELECT auth_ext.current_user_role()) = ANY (ARRAY['FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role]))
);

DROP POLICY IF EXISTS "Admin manage enrollments" ON public.student_enrollments;
CREATE POLICY "Admin manage enrollments" ON public.student_enrollments
FOR ALL USING (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

-- public.device_registrations
DROP POLICY IF EXISTS "Admin manage devices" ON public.device_registrations;
CREATE POLICY "Admin manage devices" ON public.device_registrations
FOR ALL USING (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

-- public.ingested_nonces
DROP POLICY IF EXISTS "Admin manage ingested nonces" ON public.ingested_nonces;
CREATE POLICY "Admin manage ingested nonces" ON public.ingested_nonces
FOR ALL USING (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

-- public.attendance_correction_proposals
DROP POLICY IF EXISTS "Faculty view assigned course proposals" ON public.attendance_correction_proposals;
CREATE POLICY "Faculty view assigned course proposals" ON public.attendance_correction_proposals
FOR SELECT USING (
    ((SELECT auth_ext.current_user_role()) = ANY (ARRAY['HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role]))
    OR (
        ((SELECT auth_ext.current_user_role()) = 'FACULTY'::public.user_role)
        AND (
            proposed_by_faculty_id = (SELECT auth.uid())
            OR session_id IN (
                SELECT ls.session_id
                FROM public.lecture_sessions ls
                JOIN public.course_offerings co ON ls.offering_id = co.offering_id
                WHERE co.primary_faculty_id = (SELECT auth.uid()) OR ls.actual_faculty_id = (SELECT auth.uid())
            )
        )
    )
);

DROP POLICY IF EXISTS "Faculty insert course proposals" ON public.attendance_correction_proposals;
CREATE POLICY "Faculty insert course proposals" ON public.attendance_correction_proposals
FOR INSERT WITH CHECK (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

DROP POLICY IF EXISTS "Admins review course proposals" ON public.attendance_correction_proposals;
CREATE POLICY "Admins review course proposals" ON public.attendance_correction_proposals
FOR UPDATE USING (
    (SELECT auth_ext.current_user_role()) = ANY (ARRAY['HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role])
);

-- storage.objects (if exists)
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'storage' AND tablename = 'objects' AND policyname = 'Students view own dispute evidence') THEN
        DROP POLICY "Students view own dispute evidence" ON storage.objects;
        CREATE POLICY "Students view own dispute evidence" ON storage.objects
        FOR SELECT USING (
            (bucket_id = 'dispute-evidence'::text)
            AND (
                (((SELECT auth.uid())::text) = (storage.foldername(name))[1])
                OR ((SELECT auth_ext.current_user_role()) = ANY (ARRAY['FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role]))
            )
        );
    END IF;
END $$;

-- ----------------------------------------------------------------------------
-- 3. Update Triggers to auth_ext.current_user_role() and Drop Legacy public.auth_user_role()
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.enforce_role_change_security()
RETURNS trigger
LANGUAGE plpgsql
SET search_path TO 'public', 'auth_ext', 'auth', 'pg_temp'
AS $function$
BEGIN
    IF OLD.role IS DISTINCT FROM NEW.role THEN
        IF auth_ext.current_user_role() NOT IN ('ADMIN', 'SYSTEM') AND current_user NOT IN ('postgres', 'service_role') THEN
            RAISE EXCEPTION 'Unauthorized: Only an ADMIN or service_role can modify user roles';
        END IF;
    END IF;
    RETURN NEW;
END;
$function$;

REVOKE ALL ON FUNCTION public.auth_user_role() FROM PUBLIC, anon, authenticated;
DROP FUNCTION IF EXISTS public.auth_user_role() CASCADE;

-- ----------------------------------------------------------------------------
-- 4. Genuine Fixed-Length Constant-Time Signature Comparison
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION auth_ext.constant_time_compare_hex64(p_sig1 text, p_sig2 text)
RETURNS boolean
LANGUAGE plpgsql
IMMUTABLE STRICT
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_b1 bytea;
    v_b2 bytea;
    v_diff int := 0;
    i int;
BEGIN
    -- 1. Exact 64-character length requirement
    IF length(p_sig1) <> 64 OR length(p_sig2) <> 64 THEN
        RETURN false;
    END IF;

    -- 2. Validate hex character set
    IF p_sig1 !~ '^[0-9a-fA-F]{64}$' OR p_sig2 !~ '^[0-9a-fA-F]{64}$' THEN
        RETURN false;
    END IF;

    -- 3. Convert both to 32-byte binary representations
    v_b1 := decode(lower(p_sig1), 'hex');
    v_b2 := decode(lower(p_sig2), 'hex');

    -- 4. Constant-time bitwise XOR accumulation over all 32 bytes (NO early exit)
    FOR i IN 0..31 LOOP
        v_diff := v_diff | (get_byte(v_b1, i) # get_byte(v_b2, i));
    END LOOP;

    RETURN (v_diff = 0);
END;
$$;

REVOKE ALL ON FUNCTION auth_ext.constant_time_compare_hex64(text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_ext.constant_time_compare_hex64(text, text) TO anon, authenticated, service_role, postgres;

-- ----------------------------------------------------------------------------
-- 5. Human-Facing Proposal Approval RPC (Option 1A — Strict Human Gate)
-- ----------------------------------------------------------------------------
DROP FUNCTION IF EXISTS public.approve_attendance_correction_proposal;
CREATE OR REPLACE FUNCTION public.approve_attendance_correction_proposal(
    p_proposal_id uuid,
    p_notes text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth_ext, auth, pg_temp
AS $$
DECLARE
    v_caller_id uuid;
    v_caller_role public.user_role;
    v_prop RECORD;
BEGIN
    -- 1. Mandatory Human Authentication Check (NO current_user check)
    v_caller_id := auth.uid();
    IF v_caller_id IS NULL THEN
        RAISE EXCEPTION 'Authentication required: Caller identity is null.';
    END IF;

    -- 2. Lookup caller role from trusted public.users (must be active)
    SELECT u.role INTO v_caller_role
    FROM public.users u
    WHERE u.user_id = v_caller_id
      AND u.is_active = true;

    IF v_caller_role IS NULL THEN
        RAISE EXCEPTION 'Unauthorized: Caller user record not found, is inactive, or role is null.';
    END IF;

    -- 3. Enforce strict human reviewer roles: HOD, DEAN, ADMIN only
    IF v_caller_role NOT IN ('HOD', 'DEAN', 'ADMIN') THEN
        RAISE EXCEPTION 'Unauthorized: Role % cannot approve attendance correction proposals. Only HOD, DEAN, or ADMIN permitted.', v_caller_role;
    END IF;

    -- 4. Validate proposal existence and PENDING status
    SELECT * INTO v_prop 
    FROM public.attendance_correction_proposals 
    WHERE proposal_id = p_proposal_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Proposal not found.';
    END IF;

    IF v_prop.status <> 'PENDING' THEN
        RAISE EXCEPTION 'Proposal is already adjudicated (current status: %).', v_prop.status;
    END IF;

    -- 5. Atomic transaction: update attendance record
    INSERT INTO public.final_attendance_records (
        session_id, student_id, status, verification_method,
        verified_at, finalized_by, sync_status, conflict_flag
    ) VALUES (
        v_prop.session_id, v_prop.student_id, v_prop.proposed_status,
        'TEACHER_MANUAL_OVERRIDE', NOW(), v_caller_id, 'SYNCED', false
    )
    ON CONFLICT (session_id, student_id) DO UPDATE SET
        status = EXCLUDED.status,
        verification_method = EXCLUDED.verification_method,
        verified_at = EXCLUDED.verified_at,
        finalized_by = EXCLUDED.finalized_by,
        conflict_flag = false;

    -- 6. Mark proposal approved
    UPDATE public.attendance_correction_proposals SET
        status = 'APPROVED',
        reviewed_by = v_caller_id,
        review_notes = p_notes,
        reviewed_at = NOW()
    WHERE proposal_id = p_proposal_id;

    -- 7. Audit log with real authenticated reviewer UUID
    INSERT INTO public.audit_ledger (actor_id, action_type, target_entity, target_id, payload)
    VALUES (
        v_caller_id,
        'ATTENDANCE_PROPOSAL_APPROVED',
        'attendance_correction_proposals',
        p_proposal_id,
        jsonb_build_object(
            'reviewer_role', v_caller_role,
            'session_id', v_prop.session_id,
            'student_id', v_prop.student_id,
            'old_status', v_prop.current_status,
            'new_status', v_prop.proposed_status,
            'reason', v_prop.reason,
            'notes', p_notes
        )
    );

    RETURN jsonb_build_object(
        'success', true,
        'proposal_id', p_proposal_id,
        'new_status', v_prop.proposed_status,
        'reviewer_id', v_caller_id,
        'reviewer_role', v_caller_role
    );
END;
$$;

REVOKE ALL ON FUNCTION public.approve_attendance_correction_proposal(uuid, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.approve_attendance_correction_proposal(uuid, text) TO authenticated, service_role, postgres;

-- ----------------------------------------------------------------------------
-- 6. Separate Private System Procedure in Schema internal
-- ----------------------------------------------------------------------------
CREATE SCHEMA IF NOT EXISTS internal;
REVOKE ALL ON SCHEMA internal FROM PUBLIC, anon, authenticated;
GRANT USAGE ON SCHEMA internal TO service_role, postgres;

CREATE OR REPLACE FUNCTION internal.system_approve_attendance_correction_proposal(
    p_proposal_id uuid,
    p_notes text,
    p_system_actor uuid DEFAULT 'e90cf5a6-5f36-46cd-cf58-945f88ce2e33'::uuid
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, internal, pg_temp
AS $$
DECLARE
    v_prop RECORD;
BEGIN
    SELECT * INTO v_prop 
    FROM public.attendance_correction_proposals 
    WHERE proposal_id = p_proposal_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Proposal not found.';
    END IF;

    IF v_prop.status <> 'PENDING' THEN
        RAISE EXCEPTION 'Proposal is already adjudicated.';
    END IF;

    INSERT INTO public.final_attendance_records (
        session_id, student_id, status, verification_method,
        verified_at, finalized_by, sync_status, conflict_flag
    ) VALUES (
        v_prop.session_id, v_prop.student_id, v_prop.proposed_status,
        'TEACHER_MANUAL_OVERRIDE', NOW(), p_system_actor, 'SYNCED', false
    )
    ON CONFLICT (session_id, student_id) DO UPDATE SET
        status = EXCLUDED.status,
        verification_method = EXCLUDED.verification_method,
        verified_at = EXCLUDED.verified_at,
        finalized_by = EXCLUDED.finalized_by,
        conflict_flag = false;

    UPDATE public.attendance_correction_proposals SET
        status = 'APPROVED',
        reviewed_by = p_system_actor,
        review_notes = p_notes,
        reviewed_at = NOW()
    WHERE proposal_id = p_proposal_id;

    INSERT INTO public.audit_ledger (actor_id, action_type, target_entity, target_id, payload)
    VALUES (
        p_system_actor,
        'ATTENDANCE_PROPOSAL_APPROVED_BY_SYSTEM',
        'attendance_correction_proposals',
        p_proposal_id,
        jsonb_build_object(
            'actor_type', 'SYSTEM_SERVICE',
            'session_id', v_prop.session_id,
            'student_id', v_prop.student_id,
            'old_status', v_prop.current_status,
            'new_status', v_prop.proposed_status,
            'reason', v_prop.reason,
            'notes', p_notes
        )
    );

    RETURN jsonb_build_object(
        'success', true,
        'proposal_id', p_proposal_id,
        'new_status', v_prop.proposed_status,
        'actor_type', 'SYSTEM_SERVICE'
    );
END;
$$;

REVOKE ALL ON FUNCTION internal.system_approve_attendance_correction_proposal(uuid, text, uuid) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION internal.system_approve_attendance_correction_proposal(uuid, text, uuid) TO service_role, postgres;

-- ----------------------------------------------------------------------------
-- 7. Hardened Edge Attendance Ingestion Procedure
-- ----------------------------------------------------------------------------
-- Drop legacy signature overloads if any exist
DROP FUNCTION IF EXISTS public.ingest_edge_attendance_record;

CREATE OR REPLACE FUNCTION public.ingest_edge_attendance_record(
    p_device_uuid text,
    p_timestamp timestamptz,
    p_nonce text,
    p_signature text,
    p_client_event_id text,
    p_session_id uuid,
    p_student_usn text,
    p_status attendance_status,
    p_verification_method verification_channel DEFAULT 'EDGE_KIOSK_AUTOMATED',
    p_payload jsonb DEFAULT '{}'::jsonb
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

    -- 4. Construct canonical string & compute expected HMAC
    v_canonical_msg := p_device_uuid || ':' || to_char(p_timestamp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') || ':' || p_nonce || ':' || (p_payload::text);
    v_expected_sig := encode(extensions.hmac(v_canonical_msg::bytea, v_device_secret::bytea, 'sha256'), 'hex');

    -- Genuine fixed-length constant-time comparison across all 32 bytes (NO early exit)
    IF NOT auth_ext.constant_time_compare_hex64(p_signature, v_expected_sig) THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'INVALID_HMAC_SIGNATURE'
        );
    END IF;

    -- 5. Timestamp freshness check (< 300 seconds window)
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

    -- 6. Nonce uniqueness check (Consumed transactionally ONLY after valid HMAC verification)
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

    -- 7. Academic lecture session check (MUST be IN_PROGRESS)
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

    -- 8. Student existence & Active account check (JOIN to public.users)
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

    -- 9. Course offering check: MUST be Active, NOT a fixture, associated with session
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

    -- 10. Student enrollment in offering section and academic year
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

    -- 11. Fail-closed Laboratory Batch Validation (Option 4B)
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

    -- 12. Duplicate / Conflict Quarantine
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

    -- 13. Clean insertion (Atomic transaction with system/device actor)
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

REVOKE ALL ON FUNCTION public.ingest_edge_attendance_record(text, timestamptz, text, text, text, uuid, text, attendance_status, verification_channel, jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.ingest_edge_attendance_record(text, timestamptz, text, text, text, uuid, text, attendance_status, verification_channel, jsonb) TO service_role, postgres;

-- ----------------------------------------------------------------------------
-- 8. Track Migration in schema_migrations
-- ----------------------------------------------------------------------------
INSERT INTO supabase_migrations.schema_migrations (version, statements, name)
VALUES ('009', ARRAY['Migration 009 applied'], '009_phase5223_critical_authorization_and_ingestion_fixes')
ON CONFLICT (version) DO UPDATE SET name = EXCLUDED.name;
