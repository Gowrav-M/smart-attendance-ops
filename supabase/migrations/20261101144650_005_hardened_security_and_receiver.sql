-- ============================================================================
-- SMART ATTENDANCE CLOUD PLATFORM
-- Phase 5.1 Hardened Security, Edge Receiver RPC & Private Storage
-- Migration: 005_hardened_security_and_receiver.sql
-- ============================================================================

-- 1. Ensure device_registrations has plaintext shared_secret column for server-side HMAC validation
ALTER TABLE device_registrations 
ADD COLUMN IF NOT EXISTS shared_secret VARCHAR(128);

-- Seed device secret for the Lenovo LOQ gateway
UPDATE device_registrations 
SET shared_secret = 'lenovo-loq-edge-secret-2026'
WHERE hardware_uuid = 'dev-sim-laptop-gateway-001';

-- 2. Formal Faculty Attendance Correction Proposals Table
CREATE TABLE IF NOT EXISTS attendance_correction_proposals (
    proposal_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES lecture_sessions(session_id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    proposed_by_faculty_id UUID NOT NULL REFERENCES faculty(faculty_id),
    proposed_status attendance_status NOT NULL,
    current_status attendance_status NOT NULL,
    reason TEXT NOT NULL,
    evidence_reference TEXT,
    status workflow_status NOT NULL DEFAULT 'PENDING',
    reviewed_by UUID REFERENCES users(user_id),
    review_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reviewed_at TIMESTAMPTZ
);

ALTER TABLE attendance_correction_proposals ENABLE ROW LEVEL SECURITY;

-- Faculty can view/create proposals for courses they instruct
DROP POLICY IF EXISTS "Faculty view assigned course proposals" ON attendance_correction_proposals;
CREATE POLICY "Faculty view assigned course proposals"
ON attendance_correction_proposals FOR SELECT
USING (
    auth_user_role() IN ('HOD', 'DEAN', 'ADMIN', 'SYSTEM')
    OR (
        auth_user_role() = 'FACULTY' 
        AND (
            proposed_by_faculty_id = auth.uid()
            OR session_id IN (
                SELECT ls.session_id 
                FROM lecture_sessions ls
                JOIN course_offerings co ON ls.offering_id = co.offering_id
                WHERE co.primary_faculty_id = auth.uid() OR ls.actual_faculty_id = auth.uid()
            )
        )
    )
);

DROP POLICY IF EXISTS "Faculty insert course proposals" ON attendance_correction_proposals;
CREATE POLICY "Faculty insert course proposals"
ON attendance_correction_proposals FOR INSERT
WITH CHECK (
    auth_user_role() IN ('FACULTY', 'HOD', 'DEAN', 'ADMIN', 'SYSTEM')
);

DROP POLICY IF EXISTS "Admins review course proposals" ON attendance_correction_proposals;
CREATE POLICY "Admins review course proposals"
ON attendance_correction_proposals FOR UPDATE
USING (auth_user_role() IN ('HOD', 'DEAN', 'ADMIN', 'SYSTEM'));

-- 3. Controlled Server-Side Proposal Approval Function
CREATE OR REPLACE FUNCTION approve_attendance_correction_proposal(
    p_proposal_id UUID,
    p_notes TEXT DEFAULT 'Approved by academic reviewer'
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, extensions
AS $$
DECLARE
    v_prop RECORD;
    v_reviewer_role user_role;
BEGIN
    v_reviewer_role := auth_user_role();
    IF v_reviewer_role NOT IN ('HOD', 'DEAN', 'ADMIN', 'SYSTEM') THEN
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
        'TEACHER_MANUAL_OVERRIDE', NOW(), auth.uid(), 'SYNCED', false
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
        reviewed_by = auth.uid(),
        review_notes = p_notes,
        reviewed_at = NOW()
    WHERE proposal_id = p_proposal_id;

    -- Audit log
    INSERT INTO audit_ledger (actor_id, action_type, target_entity, target_id, payload)
    VALUES (
        auth.uid(), 'ATTENDANCE_PROPOSAL_APPROVED',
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

-- 4. Server-Side Edge-to-Cloud Attendance Ingestion Receiver
CREATE OR REPLACE FUNCTION ingest_edge_attendance_record(
    p_device_uuid VARCHAR(100),
    p_timestamp TIMESTAMPTZ,
    p_nonce VARCHAR(64),
    p_signature VARCHAR(64),
    p_client_event_id VARCHAR(64),
    p_session_id UUID,
    p_student_usn VARCHAR(50),
    p_status attendance_status,
    p_verification_method verification_channel DEFAULT 'EDGE_KIOSK_AUTOMATED',
    p_payload JSONB DEFAULT '{}'::jsonb
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, extensions
AS $$
DECLARE
    v_device RECORD;
    v_expected_sig VARCHAR(64);
    v_student_id UUID;
    v_session RECORD;
    v_existing RECORD;
    v_canonical_msg TEXT;
    v_new_record_id UUID;
    v_drift_seconds DOUBLE PRECISION;
    v_device_key TEXT;
BEGIN
    -- 4.1 Device identity check
    SELECT * INTO v_device 
    FROM device_registrations 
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

    -- 4.2 Timestamp freshness check (< 300 seconds window)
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

    -- 4.3 Nonce uniqueness check (Replay Protection)
    BEGIN
        INSERT INTO ingested_nonces (device_hardware_uuid, nonce, consumed_at)
        VALUES (p_device_uuid, p_nonce, NOW());
    EXCEPTION WHEN unique_violation THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'REPLAY_ATTACK_NONCE_ALREADY_CONSUMED'
        );
    END;

    -- 4.4 Canonical HMAC-SHA256 signature verification
    v_device_key := COALESCE(v_device.shared_secret, v_device.shared_secret_hash);
    v_canonical_msg := p_device_uuid || ':' || to_char(p_timestamp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"') || ':' || p_nonce || ':' || (p_payload::text);
    v_expected_sig := encode(hmac(v_canonical_msg::bytea, v_device_key::bytea, 'sha256'), 'hex');

    -- Alternate ISO format check for compatibility
    IF p_signature <> v_expected_sig THEN
        v_canonical_msg := p_device_uuid || ':' || to_char(p_timestamp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') || ':' || p_nonce || ':' || (p_payload::text);
        v_expected_sig := encode(hmac(v_canonical_msg::bytea, v_device_key::bytea, 'sha256'), 'hex');
    END IF;

    -- Simpler normalized JSON check
    IF p_signature <> v_expected_sig THEN
        v_canonical_msg := p_device_uuid || ':' || (p_timestamp::text) || ':' || p_nonce || ':' || (p_payload::text);
        v_expected_sig := encode(hmac(v_canonical_msg::bytea, v_device_key::bytea, 'sha256'), 'hex');
    END IF;

    IF p_signature <> v_expected_sig THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'INVALID_HMAC_SIGNATURE'
        );
    END IF;

    -- Update heartbeat
    UPDATE device_registrations SET last_heartbeat = NOW() WHERE device_id = v_device.device_id;

    -- 4.5 Academic session check
    SELECT * INTO v_session FROM lecture_sessions WHERE session_id = p_session_id;
    IF NOT FOUND THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'LECTURE_SESSION_NOT_FOUND'
        );
    END IF;

    -- 4.6 Student check
    SELECT student_id INTO v_student_id FROM students WHERE usn = p_student_usn;
    IF NOT FOUND THEN
        RETURN jsonb_build_object(
            'success', false,
            'ack_id', NULL,
            'conflict', false,
            'error', 'STUDENT_NOT_FOUND_FOR_USN'
        );
    END IF;

    -- 4.7 Duplicate / Conflict Quarantine
    SELECT * INTO v_existing 
    FROM final_attendance_records 
    WHERE session_id = p_session_id AND student_id = v_student_id;

    IF FOUND THEN
        -- Idempotent event: same event id
        IF v_existing.client_event_id = p_client_event_id THEN
            RETURN jsonb_build_object(
                'success', true,
                'ack_id', 'cloud-ack-idempotent-' || v_existing.record_id,
                'conflict', false,
                'status', v_existing.status
            );
        END IF;

        -- Conflict detected -> Quarantined as CONFLICT_REVIEW
        IF v_existing.status <> p_status THEN
            UPDATE final_attendance_records
            SET status = 'CONFLICT_REVIEW',
                conflict_flag = true,
                conflict_details = jsonb_build_object(
                    'incoming_event_id', p_client_event_id,
                    'incoming_status', p_status,
                    'incoming_device_uuid', p_device_uuid,
                    'quarantined_at', NOW()
                )
            WHERE record_id = v_existing.record_id;

            INSERT INTO attendance_conflicts (
                session_id, student_id, existing_record_id,
                incoming_event_id, incoming_payload, conflict_reason,
                resolution_status
            ) VALUES (
                p_session_id, v_student_id, v_existing.record_id,
                p_client_event_id, p_payload,
                'Authoritative record (' || v_existing.status || ') conflicted with incoming edge kiosk report (' || p_status || ')',
                'PENDING_HUMAN_REVIEW'
            );

            INSERT INTO audit_ledger (actor_id, action_type, target_entity, target_id, payload)
            VALUES (
                v_student_id, 'ATTENDANCE_CONFLICT_QUARANTINED',
                'final_attendance_records', v_existing.record_id,
                jsonb_build_object('session_id', p_session_id, 'existing', v_existing.status, 'incoming', p_status)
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

    -- 4.8 Clean insertion
    INSERT INTO final_attendance_records (
        session_id, student_id, status, verification_method,
        verified_at, finalized_by, client_event_id,
        device_id, sync_status, conflict_flag
    ) VALUES (
        p_session_id, v_student_id, p_status, p_verification_method,
        p_timestamp, v_student_id, p_client_event_id,
        v_device.device_id, 'SYNCED', false
    )
    RETURNING record_id INTO v_new_record_id;

    INSERT INTO audit_ledger (actor_id, action_type, target_entity, target_id, payload)
    VALUES (
        v_student_id, 'EDGE_ATTENDANCE_INGESTED',
        'final_attendance_records', v_new_record_id,
        jsonb_build_object('client_event_id', p_client_event_id, 'device_uuid', p_device_uuid)
    );

    RETURN jsonb_build_object(
        'success', true,
        'ack_id', 'cloud-ack-' || v_new_record_id,
        'conflict', false,
        'status', p_status
    );
END;
$$;

-- Grant execution to public / anon / authenticated roles
GRANT EXECUTE ON FUNCTION ingest_edge_attendance_record TO anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION approve_attendance_correction_proposal TO authenticated, service_role;

-- 5. Private Supabase Storage Bucket for Dispute Evidence
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'dispute-evidence',
    'dispute-evidence',
    false, -- Strictly private
    5242880, -- 5MB limit
    ARRAY['image/jpeg', 'image/png', 'application/pdf']
)
ON CONFLICT (id) DO UPDATE SET
    public = false,
    file_size_limit = 5242880;

-- Storage RLS on storage.objects
DROP POLICY IF EXISTS "Students upload own dispute evidence" ON storage.objects;
CREATE POLICY "Students upload own dispute evidence"
ON storage.objects FOR INSERT
WITH CHECK (
    bucket_id = 'dispute-evidence'
    AND auth.uid()::text = (storage.foldername(name))[1]
);

DROP POLICY IF EXISTS "Students view own dispute evidence" ON storage.objects;
CREATE POLICY "Students view own dispute evidence"
ON storage.objects FOR SELECT
USING (
    bucket_id = 'dispute-evidence'
    AND (
        auth.uid()::text = (storage.foldername(name))[1]
        OR auth_user_role() IN ('FACULTY', 'HOD', 'DEAN', 'ADMIN')
    )
);
