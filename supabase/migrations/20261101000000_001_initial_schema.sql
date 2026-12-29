-- ============================================================================
-- SMART ATTENDANCE & ACADEMIC OPERATIONS INTELLIGENCE
-- Production Schema Migration: 001_initial_schema.sql
-- Compatible with Supabase PostgreSQL (Postgres 15+)
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ----------------------------------------------------------------------------
-- 1. ENUMS
-- ----------------------------------------------------------------------------
CREATE TYPE user_role AS ENUM ('STUDENT', 'FACULTY', 'HOD', 'DEAN', 'ADMIN', 'SYSTEM');
CREATE TYPE device_type AS ENUM ('EDGE_LAPTOP_GATEWAY', 'ESP32_RFID_NODE', 'SYNTHETIC_SIMULATOR');
CREATE TYPE device_status AS ENUM ('ACTIVE', 'SUSPENDED', 'DECOMMISSIONED');
CREATE TYPE session_status AS ENUM (
    'SCHEDULED', 
    'FACULTY_ARRIVED', 
    'IN_PROGRESS', 
    'ATTENDANCE_FINALIZING', 
    'COMPLETED', 
    'CANCELLED', 
    'RESCHEDULED'
);
CREATE TYPE attendance_final_status AS ENUM ('PRESENT', 'ABSENT', 'LATE', 'EXCUSED');
CREATE TYPE verification_channel AS ENUM (
    'FACE_MATCH_WITH_LIVENESS', 
    'RFID_BADGE_TAP', 
    'BARCODE_FAILOVER', 
    'TEACHER_MANUAL_OVERRIDE', 
    'SYSTEM_ABSENCE_FINALIZATION',
    'EDGE_KIOSK_AUTOMATED'
);
CREATE TYPE liveness_outcome AS ENUM ('BONA_FIDE', 'SPOOF_DETECTED', 'UNCERTAIN', 'NOT_APPLICABLE');
CREATE TYPE exception_reason AS ENUM (
    'FACE_MISMATCH', 
    'LIVENESS_REJECTED', 
    'LIVENESS_UNCERTAIN', 
    'UNKNOWN_RFID_CARD', 
    'UNREGISTERED_BARCODE', 
    'DEVICE_AUTHENTICATION_FAILED'
);
CREATE TYPE workflow_status AS ENUM ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED');

-- ----------------------------------------------------------------------------
-- 2. CORE ACADEMIC ENTITIES
-- ----------------------------------------------------------------------------
CREATE TABLE departments (
    department_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    code VARCHAR(20) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE academic_years (
    academic_year_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    year_label VARCHAR(20) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    is_current BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE class_sections (
    section_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    department_id UUID NOT NULL REFERENCES departments(department_id),
    academic_year_id UUID NOT NULL REFERENCES academic_years(academic_year_id),
    name VARCHAR(20) NOT NULL,
    semester INT NOT NULL CHECK (semester BETWEEN 1 AND 8),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(department_id, academic_year_id, semester, name)
);

CREATE TABLE classrooms (
    classroom_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    room_number VARCHAR(20) UNIQUE NOT NULL,
    building VARCHAR(50) NOT NULL,
    capacity INT NOT NULL CHECK (capacity > 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 3. USER MANAGEMENT & AUTH.USERS INTEGRATION
-- ----------------------------------------------------------------------------
-- Note: auth schema, auth.users table, and auth.uid() are provided by Supabase platform.

CREATE TABLE IF NOT EXISTS users (
    user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email VARCHAR(255) UNIQUE NOT NULL,
    role user_role NOT NULL DEFAULT 'STUDENT',
    full_name VARCHAR(150) NOT NULL,
    phone_number VARCHAR(20),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Role modification security trigger
CREATE OR REPLACE FUNCTION enforce_role_change_security()
RETURNS TRIGGER AS $$
BEGIN
    IF OLD.role IS DISTINCT FROM NEW.role THEN
        IF auth_user_role() NOT IN ('ADMIN', 'SYSTEM') THEN
            RAISE EXCEPTION 'Unauthorized: Only an ADMIN or SYSTEM can modify user roles';
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_user_role_security
BEFORE UPDATE ON users
FOR EACH ROW EXECUTE FUNCTION enforce_role_change_security();

CREATE TABLE students (
    student_id UUID PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    usn VARCHAR(50) UNIQUE NOT NULL,
    department_id UUID NOT NULL REFERENCES departments(department_id),
    current_semester INT NOT NULL DEFAULT 5 CHECK (current_semester BETWEEN 1 AND 8),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE faculty (
    faculty_id UUID PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    employee_code VARCHAR(50) UNIQUE NOT NULL,
    department_id UUID NOT NULL REFERENCES departments(department_id),
    designation VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE student_enrollments (
    enrollment_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    section_id UUID NOT NULL REFERENCES class_sections(section_id) ON DELETE CASCADE,
    academic_year_id UUID NOT NULL REFERENCES academic_years(academic_year_id),
    enrolled_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(student_id, section_id, academic_year_id)
);

-- ----------------------------------------------------------------------------
-- 4. CREDENTIALS & BIOMETRICS
-- ----------------------------------------------------------------------------
CREATE TABLE student_identifiers (
    identifier_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    rfid_uid_hash VARCHAR(64) UNIQUE,
    barcode_payload VARCHAR(100) UNIQUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    issued_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE biometric_templates (
    template_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    embedding_vector BYTEA NOT NULL,
    template_index INT NOT NULL CHECK (template_index BETWEEN 1 AND 5),
    consent_version VARCHAR(20) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(student_id, template_index)
);

-- ----------------------------------------------------------------------------
-- 5. CURRICULUM, TIMETABLES & LECTURE LIFECYCLE
-- ----------------------------------------------------------------------------
CREATE TABLE subjects (
    subject_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    department_id UUID NOT NULL REFERENCES departments(department_id),
    code VARCHAR(20) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    credits INT NOT NULL CHECK (credits > 0),
    min_attendance_percentage NUMERIC(5,2) NOT NULL DEFAULT 75.00,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE course_offerings (
    offering_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    subject_id UUID NOT NULL REFERENCES subjects(subject_id),
    section_id UUID NOT NULL REFERENCES class_sections(section_id),
    primary_faculty_id UUID NOT NULL REFERENCES faculty(faculty_id),
    academic_year_id UUID NOT NULL REFERENCES academic_years(academic_year_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(subject_id, section_id, academic_year_id)
);

CREATE TABLE timetable_slots (
    slot_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    offering_id UUID NOT NULL REFERENCES course_offerings(offering_id) ON DELETE CASCADE,
    classroom_id UUID NOT NULL REFERENCES classrooms(classroom_id),
    day_of_week INT NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    CHECK (end_time > start_time)
);

CREATE TABLE lecture_sessions (
    session_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    slot_id UUID REFERENCES timetable_slots(slot_id),
    offering_id UUID NOT NULL REFERENCES course_offerings(offering_id),
    classroom_id UUID NOT NULL REFERENCES classrooms(classroom_id),
    session_date DATE NOT NULL,
    scheduled_start TIMESTAMPTZ NOT NULL,
    scheduled_end TIMESTAMPTZ NOT NULL,
    status session_status NOT NULL DEFAULT 'SCHEDULED',
    actual_faculty_id UUID REFERENCES faculty(faculty_id),
    makeup_for_session_id UUID REFERENCES lecture_sessions(session_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (scheduled_end > scheduled_start)
);

CREATE TABLE session_lifecycle_events (
    event_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID NOT NULL REFERENCES lecture_sessions(session_id) ON DELETE CASCADE,
    from_status session_status NOT NULL,
    to_status session_status NOT NULL,
    triggered_by UUID NOT NULL REFERENCES users(user_id),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    remarks TEXT
);

CREATE TABLE faculty_checkins (
    checkin_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID NOT NULL REFERENCES lecture_sessions(session_id) ON DELETE CASCADE,
    faculty_id UUID NOT NULL REFERENCES faculty(faculty_id),
    checkin_time TIMESTAMPTZ NOT NULL,
    verification_channel verification_channel NOT NULL,
    device_id UUID NOT NULL,
    is_substitute BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 6. DEVICE REGISTRATION & INGESTION
-- ----------------------------------------------------------------------------
CREATE TABLE device_registrations (
    device_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    hardware_uuid VARCHAR(100) UNIQUE NOT NULL,
    device_type device_type NOT NULL,
    status device_status NOT NULL DEFAULT 'ACTIVE',
    shared_secret_hash VARCHAR(128) NOT NULL,
    registered_classroom_id UUID REFERENCES classrooms(classroom_id),
    is_simulated BOOLEAN NOT NULL DEFAULT FALSE,
    registered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_heartbeat TIMESTAMPTZ
);

CREATE TABLE ingested_nonces (
    device_hardware_uuid VARCHAR(100) NOT NULL,
    nonce VARCHAR(64) NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (device_hardware_uuid, nonce)
);
CREATE INDEX idx_ingested_nonces_consumed ON ingested_nonces (consumed_at);

CREATE TABLE student_identification_attempts (
    attempt_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    client_event_id VARCHAR(64) UNIQUE NOT NULL,
    session_id UUID NOT NULL REFERENCES lecture_sessions(session_id) ON DELETE CASCADE,
    device_id UUID NOT NULL REFERENCES device_registrations(device_id),
    credential_raw_hash VARCHAR(64),
    attempt_type verification_channel NOT NULL,
    confidence_score NUMERIC(5,4),
    liveness_score NUMERIC(5,4),
    liveness_result liveness_outcome NOT NULL DEFAULT 'NOT_APPLICABLE',
    server_matched BOOLEAN NOT NULL DEFAULT FALSE,
    matched_student_id UUID REFERENCES students(student_id),
    source_timestamp TIMESTAMPTZ NOT NULL,
    server_received_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE final_attendance_records (
    record_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID NOT NULL REFERENCES lecture_sessions(session_id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    status attendance_final_status NOT NULL,
    verification_method verification_channel NOT NULL,
    verified_at TIMESTAMPTZ NOT NULL,
    finalized_by UUID NOT NULL REFERENCES users(user_id),
    finalized_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_session_student UNIQUE (session_id, student_id)
);

-- ----------------------------------------------------------------------------
-- 7. EXCEPTIONS, CORRECTIONS & TEACHER DECISIONS
-- Note: student_id is OPTIONAL to allow unknown/unmatched biometric or RFID attempts!
-- ----------------------------------------------------------------------------
CREATE TABLE attendance_exceptions (
    exception_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID NOT NULL REFERENCES lecture_sessions(session_id) ON DELETE CASCADE,
    student_id UUID REFERENCES students(student_id) ON DELETE SET NULL, -- Optional!
    attempt_id UUID REFERENCES student_identification_attempts(attempt_id),
    failure_reason exception_reason NOT NULL,
    evidence_storage_path TEXT,
    resolution_status workflow_status NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE teacher_decisions (
    decision_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    exception_id UUID REFERENCES attendance_exceptions(exception_id),
    adjudicated_by UUID NOT NULL REFERENCES faculty(faculty_id),
    action VARCHAR(50) NOT NULL,
    justification TEXT NOT NULL,
    decided_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Note: record_id is OPTIONAL to allow corrections when student was completely omitted!
CREATE TABLE student_correction_requests (
    request_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID NOT NULL REFERENCES lecture_sessions(session_id) ON DELETE CASCADE,
    record_id UUID REFERENCES final_attendance_records(record_id) ON DELETE SET NULL, -- Optional!
    student_id UUID NOT NULL REFERENCES students(student_id),
    claimed_status attendance_final_status NOT NULL,
    reason TEXT NOT NULL,
    evidence_attachment_url TEXT,
    status workflow_status NOT NULL DEFAULT 'PENDING',
    decision_id UUID REFERENCES teacher_decisions(decision_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 8. TIMETABLE OPTIMIZATION & AGENT AUDIT LOGS
-- ----------------------------------------------------------------------------
CREATE TABLE rescheduling_proposals (
    proposal_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    source_session_id UUID NOT NULL REFERENCES lecture_sessions(session_id),
    proposed_slot_id UUID REFERENCES timetable_slots(slot_id),
    proposed_date DATE NOT NULL,
    proposed_start TIMESTAMPTZ NOT NULL,
    proposed_end TIMESTAMPTZ NOT NULL,
    proposed_substitute_id UUID REFERENCES faculty(faculty_id),
    solver_objective_score NUMERIC(8,2),
    solver_model_version VARCHAR(50) NOT NULL,
    status workflow_status NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE admin_approvals (
    approval_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    proposal_id UUID NOT NULL REFERENCES rescheduling_proposals(proposal_id),
    approved_by UUID NOT NULL REFERENCES users(user_id),
    is_approved BOOLEAN NOT NULL,
    rejection_reason TEXT,
    actioned_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE agent_action_audit_logs (
    audit_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    agent_identifier VARCHAR(100) NOT NULL,
    tool_invoked VARCHAR(100) NOT NULL,
    parameters_json JSONB NOT NULL,
    records_affected INT NOT NULL DEFAULT 0,
    actor_user_id UUID REFERENCES users(user_id),
    execution_status VARCHAR(50) NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE notifications (
    notification_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    recipient_user_id UUID NOT NULL REFERENCES users(user_id),
    channel VARCHAR(20) NOT NULL,
    title VARCHAR(150) NOT NULL,
    body TEXT NOT NULL,
    sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    acknowledged_at TIMESTAMPTZ
);

-- ----------------------------------------------------------------------------
-- 9. ROW LEVEL SECURITY (RLS) POLICIES
-- ----------------------------------------------------------------------------
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE students ENABLE ROW LEVEL SECURITY;
ALTER TABLE faculty ENABLE ROW LEVEL SECURITY;
ALTER TABLE final_attendance_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE attendance_exceptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_correction_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_action_audit_logs ENABLE ROW LEVEL SECURITY;

ALTER TABLE users FORCE ROW LEVEL SECURITY;
ALTER TABLE final_attendance_records FORCE ROW LEVEL SECURITY;
ALTER TABLE attendance_exceptions FORCE ROW LEVEL SECURITY;
ALTER TABLE student_correction_requests FORCE ROW LEVEL SECURITY;
ALTER TABLE agent_action_audit_logs FORCE ROW LEVEL SECURITY;

-- Helper function to extract user role from auth.jwt()
CREATE OR REPLACE FUNCTION auth_user_role() RETURNS user_role AS $$
    SELECT role FROM users WHERE user_id = auth.uid();
$$ LANGUAGE sql STABLE;

-- Student RLS: Read own profile and own final attendance records
CREATE POLICY "Students can view own profile" 
ON users FOR SELECT 
USING (user_id = auth.uid());

CREATE POLICY "Users can update own profile" 
ON users FOR UPDATE 
USING (user_id = auth.uid())
WITH CHECK (user_id = auth.uid());

CREATE POLICY "Students can view own attendance" 
ON final_attendance_records FOR SELECT 
USING (student_id = auth.uid());

CREATE POLICY "Students can submit correction requests" 
ON student_correction_requests FOR INSERT 
WITH CHECK (student_id = auth.uid());

CREATE POLICY "Students can view own correction requests" 
ON student_correction_requests FOR SELECT 
USING (student_id = auth.uid());

-- Faculty RLS: Read and adjudicate attendance strictly for assigned sessions or HOD/Admin
CREATE POLICY "Faculty view assigned session attendance" 
ON final_attendance_records FOR SELECT 
USING (
    auth_user_role() IN ('HOD', 'DEAN', 'ADMIN')
    OR (
        auth_user_role() = 'FACULTY' 
        AND session_id IN (
            SELECT ls.session_id 
            FROM lecture_sessions ls
            JOIN course_offerings co ON ls.offering_id = co.offering_id
            WHERE co.primary_faculty_id = auth.uid() 
               OR ls.actual_faculty_id = auth.uid()
        )
    )
);

CREATE POLICY "Faculty can finalize assigned attendance" 
ON final_attendance_records FOR INSERT 
WITH CHECK (
    auth_user_role() IN ('HOD', 'DEAN', 'ADMIN')
    OR (
        auth_user_role() = 'FACULTY' 
        AND session_id IN (
            SELECT ls.session_id 
            FROM lecture_sessions ls
            JOIN course_offerings co ON ls.offering_id = co.offering_id
            WHERE co.primary_faculty_id = auth.uid() 
               OR ls.actual_faculty_id = auth.uid()
        )
    )
);

CREATE POLICY "Faculty view exceptions" 
ON attendance_exceptions FOR ALL 
USING (auth_user_role() IN ('FACULTY', 'HOD', 'DEAN', 'ADMIN'));

-- Admin / System RLS: Full access to audit logs
CREATE POLICY "Admin full audit log access" 
ON agent_action_audit_logs FOR SELECT 
USING (auth_user_role() IN ('ADMIN', 'DEAN', 'SYSTEM'));
