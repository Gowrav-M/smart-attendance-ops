-- ============================================================================
-- SMART ATTENDANCE & ACADEMIC OPERATIONS INTELLIGENCE
-- Phase 5 Cloud Academic Migration: 002_academic_cloud_platform.sql
-- Dedicated Target: smart-attendance-platform (PostgreSQL 17+ on Supabase)
-- ============================================================================

-- Extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ----------------------------------------------------------------------------
-- 1. ENUMS (Safe creation with duplicate checks)
-- ----------------------------------------------------------------------------
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'user_role') THEN
        CREATE TYPE user_role AS ENUM ('STUDENT', 'FACULTY', 'HOD', 'DEAN', 'ADMIN', 'SYSTEM');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'device_type') THEN
        CREATE TYPE device_type AS ENUM ('EDGE_LAPTOP_GATEWAY', 'ESP32_RFID_NODE', 'SYNTHETIC_SIMULATOR');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'device_status') THEN
        CREATE TYPE device_status AS ENUM ('ACTIVE', 'SUSPENDED', 'DECOMMISSIONED');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'session_status') THEN
        CREATE TYPE session_status AS ENUM (
            'SCHEDULED', 
            'FACULTY_ARRIVED', 
            'IN_PROGRESS', 
            'ATTENDANCE_FINALIZING', 
            'COMPLETED', 
            'CANCELLED', 
            'RESCHEDULED'
        );
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'attendance_status') THEN
        CREATE TYPE attendance_status AS ENUM ('PRESENT', 'ABSENT', 'LATE', 'EXCUSED', 'CONFLICT_REVIEW');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'verification_channel') THEN
        CREATE TYPE verification_channel AS ENUM (
            'FACE_MATCH_WITH_LIVENESS', 
            'RFID_BADGE_TAP', 
            'BARCODE_FAILOVER', 
            'TEACHER_MANUAL_OVERRIDE', 
            'SYSTEM_ABSENCE_FINALIZATION',
            'EDGE_KIOSK_AUTOMATED'
        );
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'workflow_status') THEN
        CREATE TYPE workflow_status AS ENUM ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED', 'RESOLVED');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'conflict_resolution_status') THEN
        CREATE TYPE conflict_resolution_status AS ENUM (
            'PENDING_HUMAN_REVIEW',
            'RESOLVED_ACCEPTED_EDGE',
            'RESOLVED_KEPT_EXISTING',
            'RESOLVED_MANUAL_OVERRIDE'
        );
    END IF;
END $$;

-- ----------------------------------------------------------------------------
-- 2. ACADEMIC STRUCTURE
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS departments (
    department_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(20) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS academic_years (
    academic_year_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    year_label VARCHAR(20) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    is_current BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS class_sections (
    section_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    department_id UUID NOT NULL REFERENCES departments(department_id),
    academic_year_id UUID NOT NULL REFERENCES academic_years(academic_year_id),
    name VARCHAR(20) NOT NULL,
    semester INT NOT NULL CHECK (semester BETWEEN 1 AND 8),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(department_id, academic_year_id, semester, name)
);

CREATE TABLE IF NOT EXISTS classrooms (
    classroom_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    room_number VARCHAR(20) UNIQUE NOT NULL,
    building VARCHAR(50) NOT NULL,
    capacity INT NOT NULL CHECK (capacity > 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ----------------------------------------------------------------------------
-- 3. PROFILES & USER INTEGRATION (Linked to auth.users)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email VARCHAR(255) UNIQUE NOT NULL,
    role user_role NOT NULL DEFAULT 'STUDENT',
    full_name VARCHAR(150) NOT NULL,
    phone_number VARCHAR(20),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Helper function to extract current authenticated user's role
CREATE OR REPLACE FUNCTION auth_user_role() RETURNS user_role AS $$
    SELECT role FROM public.users WHERE user_id = auth.uid();
$$ LANGUAGE sql STABLE SECURITY DEFINER;

-- Role protection trigger: non-admins cannot elevate or change roles
CREATE OR REPLACE FUNCTION enforce_role_change_security()
RETURNS TRIGGER AS $$
BEGIN
    IF OLD.role IS DISTINCT FROM NEW.role THEN
        IF auth_user_role() NOT IN ('ADMIN', 'SYSTEM') AND current_user NOT IN ('postgres', 'service_role') THEN
            RAISE EXCEPTION 'Unauthorized: Only an ADMIN or service_role can modify user roles';
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_user_role_security ON users;
CREATE TRIGGER trg_user_role_security
BEFORE UPDATE ON users
FOR EACH ROW EXECUTE FUNCTION enforce_role_change_security();

-- Auto-provision profile on auth.users sign-up
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO public.users (user_id, email, full_name, role)
    VALUES (
        NEW.id,
        NEW.email,
        COALESCE(NEW.raw_user_meta_data->>'full_name', split_part(NEW.email, '@', 1)),
        COALESCE((NEW.raw_user_meta_data->>'role')::user_role, 'STUDENT'::user_role)
    )
    ON CONFLICT (user_id) DO UPDATE SET
        email = EXCLUDED.email,
        full_name = EXCLUDED.full_name;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

CREATE TABLE IF NOT EXISTS students (
    student_id UUID PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    usn VARCHAR(50) UNIQUE NOT NULL,
    department_id UUID NOT NULL REFERENCES departments(department_id),
    current_semester INT NOT NULL DEFAULT 5 CHECK (current_semester BETWEEN 1 AND 8),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS faculty (
    faculty_id UUID PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    employee_code VARCHAR(50) UNIQUE NOT NULL,
    department_id UUID NOT NULL REFERENCES departments(department_id),
    designation VARCHAR(100) NOT NULL DEFAULT 'Assistant Professor',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS student_enrollments (
    enrollment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    section_id UUID NOT NULL REFERENCES class_sections(section_id) ON DELETE CASCADE,
    academic_year_id UUID NOT NULL REFERENCES academic_years(academic_year_id),
    enrolled_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(student_id, section_id, academic_year_id)
);

-- ----------------------------------------------------------------------------
-- 4. CURRICULUM, TIMETABLES & LECTURE SESSIONS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS subjects (
    subject_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    department_id UUID NOT NULL REFERENCES departments(department_id),
    code VARCHAR(20) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    credits INT NOT NULL CHECK (credits > 0),
    min_attendance_percentage NUMERIC(5,2) NOT NULL DEFAULT 85.00,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS course_offerings (
    offering_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    subject_id UUID NOT NULL REFERENCES subjects(subject_id),
    section_id UUID NOT NULL REFERENCES class_sections(section_id),
    primary_faculty_id UUID NOT NULL REFERENCES faculty(faculty_id),
    academic_year_id UUID NOT NULL REFERENCES academic_years(academic_year_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(subject_id, section_id, academic_year_id)
);

CREATE TABLE IF NOT EXISTS timetable_slots (
    slot_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    offering_id UUID NOT NULL REFERENCES course_offerings(offering_id) ON DELETE CASCADE,
    classroom_id UUID NOT NULL REFERENCES classrooms(classroom_id),
    day_of_week INT NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    CHECK (end_time > start_time)
);

CREATE TABLE IF NOT EXISTS lecture_sessions (
    session_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slot_id UUID REFERENCES timetable_slots(slot_id),
    offering_id UUID NOT NULL REFERENCES course_offerings(offering_id),
    classroom_id UUID NOT NULL REFERENCES classrooms(classroom_id),
    session_date DATE NOT NULL,
    scheduled_start TIMESTAMPTZ NOT NULL,
    scheduled_end TIMESTAMPTZ NOT NULL,
    status session_status NOT NULL DEFAULT 'SCHEDULED',
    actual_faculty_id UUID REFERENCES faculty(faculty_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (scheduled_end > scheduled_start)
);

-- ----------------------------------------------------------------------------
-- 5. DEVICE REGISTRATION & INGESTION NONCE STORE
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS device_registrations (
    device_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    hardware_uuid VARCHAR(100) UNIQUE NOT NULL,
    device_type device_type NOT NULL,
    status device_status NOT NULL DEFAULT 'ACTIVE',
    shared_secret_hash VARCHAR(128) NOT NULL,
    registered_classroom_id UUID REFERENCES classrooms(classroom_id),
    registered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_heartbeat TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS ingested_nonces (
    device_hardware_uuid VARCHAR(100) NOT NULL,
    nonce VARCHAR(64) NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (device_hardware_uuid, nonce)
);
CREATE INDEX IF NOT EXISTS idx_ingested_nonces_consumed ON ingested_nonces (consumed_at);

-- ----------------------------------------------------------------------------
-- 6. AUTHORITATIVE ATTENDANCE & CONFLICT QUARANTINE
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS final_attendance_records (
    record_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES lecture_sessions(session_id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    status attendance_status NOT NULL,
    verification_method verification_channel NOT NULL,
    verified_at TIMESTAMPTZ NOT NULL,
    finalized_by UUID NOT NULL REFERENCES users(user_id),
    finalized_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    client_event_id VARCHAR(64) UNIQUE,
    device_id UUID REFERENCES device_registrations(device_id),
    sync_status VARCHAR(20) NOT NULL DEFAULT 'SYNCED',
    conflict_flag BOOLEAN NOT NULL DEFAULT FALSE,
    conflict_details JSONB,
    CONSTRAINT uq_session_student UNIQUE (session_id, student_id)
);

CREATE INDEX IF NOT EXISTS idx_attendance_records_student ON final_attendance_records(student_id);
CREATE INDEX IF NOT EXISTS idx_attendance_records_session ON final_attendance_records(session_id);
CREATE INDEX IF NOT EXISTS idx_attendance_records_status ON final_attendance_records(status);

-- Non-destructive Conflict Quarantine Ledger
CREATE TABLE IF NOT EXISTS attendance_conflicts (
    conflict_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES lecture_sessions(session_id),
    student_id UUID NOT NULL REFERENCES students(student_id),
    existing_record_id UUID REFERENCES final_attendance_records(record_id),
    incoming_event_id VARCHAR(64) NOT NULL,
    incoming_payload JSONB NOT NULL,
    conflict_reason TEXT NOT NULL,
    resolution_status conflict_resolution_status NOT NULL DEFAULT 'PENDING_HUMAN_REVIEW',
    resolved_by UUID REFERENCES users(user_id),
    resolution_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_conflicts_pending ON attendance_conflicts(resolution_status) 
WHERE resolution_status = 'PENDING_HUMAN_REVIEW';

-- ----------------------------------------------------------------------------
-- 7. STUDENT CORRECTION REQUESTS (DISPUTES)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS student_correction_requests (
    request_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES lecture_sessions(session_id) ON DELETE CASCADE,
    record_id UUID REFERENCES final_attendance_records(record_id) ON DELETE SET NULL,
    student_id UUID NOT NULL REFERENCES students(student_id),
    claimed_status attendance_status NOT NULL,
    reason TEXT NOT NULL,
    evidence_attachment_url TEXT,
    status workflow_status NOT NULL DEFAULT 'PENDING',
    adjudicated_by UUID REFERENCES faculty(faculty_id),
    adjudication_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.student_correction_requests ADD COLUMN IF NOT EXISTS adjudication_notes TEXT;
ALTER TABLE public.student_correction_requests ADD COLUMN IF NOT EXISTS adjudicated_by UUID REFERENCES faculty(faculty_id);
ALTER TABLE public.student_correction_requests ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

CREATE INDEX IF NOT EXISTS idx_corrections_student ON student_correction_requests(student_id);
CREATE INDEX IF NOT EXISTS idx_corrections_session ON student_correction_requests(session_id);
CREATE INDEX IF NOT EXISTS idx_corrections_status ON student_correction_requests(status);

-- ----------------------------------------------------------------------------
-- 8. AUDIT LEDGER
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_ledger (
    audit_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id UUID REFERENCES users(user_id),
    action_type VARCHAR(100) NOT NULL,
    target_entity VARCHAR(100) NOT NULL,
    target_id UUID,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address VARCHAR(50),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_ledger(created_at);

-- ----------------------------------------------------------------------------
-- 9. ROW LEVEL SECURITY (RLS) POLICIES
-- ----------------------------------------------------------------------------
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE students ENABLE ROW LEVEL SECURITY;
ALTER TABLE faculty ENABLE ROW LEVEL SECURITY;
ALTER TABLE departments ENABLE ROW LEVEL SECURITY;
ALTER TABLE academic_years ENABLE ROW LEVEL SECURITY;
ALTER TABLE class_sections ENABLE ROW LEVEL SECURITY;
ALTER TABLE classrooms ENABLE ROW LEVEL SECURITY;
ALTER TABLE subjects ENABLE ROW LEVEL SECURITY;
ALTER TABLE course_offerings ENABLE ROW LEVEL SECURITY;
ALTER TABLE timetable_slots ENABLE ROW LEVEL SECURITY;
ALTER TABLE lecture_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE final_attendance_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE attendance_conflicts ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_correction_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_ledger ENABLE ROW LEVEL SECURITY;

-- 9.1 USERS
CREATE POLICY "Users view own profile or faculty/admin view profiles"
ON users FOR SELECT
USING (
    user_id = auth.uid() 
    OR auth_user_role() IN ('FACULTY', 'HOD', 'DEAN', 'ADMIN', 'SYSTEM')
);

CREATE POLICY "Users update own profile"
ON users FOR UPDATE
USING (user_id = auth.uid())
WITH CHECK (user_id = auth.uid());

CREATE POLICY "Admin full manage users"
ON users FOR ALL
USING (auth_user_role() IN ('ADMIN', 'SYSTEM'));

-- 9.2 STUDENTS & FACULTY DIRECTORIES
CREATE POLICY "Read student directory"
ON students FOR SELECT
USING (
    student_id = auth.uid() 
    OR auth_user_role() IN ('FACULTY', 'HOD', 'DEAN', 'ADMIN', 'SYSTEM')
);

CREATE POLICY "Read faculty directory"
ON faculty FOR SELECT
USING (auth.uid() IS NOT NULL);

-- 9.3 ACADEMIC PUBLIC/ROSTER READING (Authenticated)
CREATE POLICY "Authenticated users view departments" ON departments FOR SELECT USING (auth.uid() IS NOT NULL);
CREATE POLICY "Authenticated users view academic years" ON academic_years FOR SELECT USING (auth.uid() IS NOT NULL);
CREATE POLICY "Authenticated users view class sections" ON class_sections FOR SELECT USING (auth.uid() IS NOT NULL);
CREATE POLICY "Authenticated users view classrooms" ON classrooms FOR SELECT USING (auth.uid() IS NOT NULL);
CREATE POLICY "Authenticated users view subjects" ON subjects FOR SELECT USING (auth.uid() IS NOT NULL);
CREATE POLICY "Authenticated users view course offerings" ON course_offerings FOR SELECT USING (auth.uid() IS NOT NULL);
CREATE POLICY "Authenticated users view timetable slots" ON timetable_slots FOR SELECT USING (auth.uid() IS NOT NULL);
CREATE POLICY "Authenticated users view lecture sessions" ON lecture_sessions FOR SELECT USING (auth.uid() IS NOT NULL);

-- 9.4 ATTENDANCE RECORDS
CREATE POLICY "Students view own attendance"
ON final_attendance_records FOR SELECT
USING (student_id = auth.uid());

CREATE POLICY "Faculty view assigned attendance"
ON final_attendance_records FOR SELECT
USING (
    auth_user_role() IN ('HOD', 'DEAN', 'ADMIN', 'SYSTEM')
    OR (
        auth_user_role() = 'FACULTY' 
        AND session_id IN (
            SELECT ls.session_id 
            FROM lecture_sessions ls
            JOIN course_offerings co ON ls.offering_id = co.offering_id
            WHERE co.primary_faculty_id = auth.uid() OR ls.actual_faculty_id = auth.uid()
        )
    )
);

CREATE POLICY "Faculty and admin insert attendance"
ON final_attendance_records FOR INSERT
WITH CHECK (
    auth_user_role() IN ('FACULTY', 'HOD', 'DEAN', 'ADMIN', 'SYSTEM')
);

CREATE POLICY "Faculty and admin update attendance"
ON final_attendance_records FOR UPDATE
USING (
    auth_user_role() IN ('HOD', 'DEAN', 'ADMIN', 'SYSTEM')
    OR (
        auth_user_role() = 'FACULTY' 
        AND session_id IN (
            SELECT ls.session_id 
            FROM lecture_sessions ls
            JOIN course_offerings co ON ls.offering_id = co.offering_id
            WHERE co.primary_faculty_id = auth.uid() OR ls.actual_faculty_id = auth.uid()
        )
    )
);

-- 9.5 ATTENDANCE CONFLICTS
CREATE POLICY "Faculty and admin view conflicts"
ON attendance_conflicts FOR SELECT
USING (auth_user_role() IN ('FACULTY', 'HOD', 'DEAN', 'ADMIN', 'SYSTEM'));

CREATE POLICY "Admin and faculty resolve conflicts"
ON attendance_conflicts FOR UPDATE
USING (auth_user_role() IN ('FACULTY', 'HOD', 'DEAN', 'ADMIN', 'SYSTEM'));

-- 9.6 STUDENT CORRECTION REQUESTS
CREATE POLICY "Students view own requests"
ON student_correction_requests FOR SELECT
USING (student_id = auth.uid());

CREATE POLICY "Students insert own requests"
ON student_correction_requests FOR INSERT
WITH CHECK (student_id = auth.uid());

CREATE POLICY "Faculty and admin view all correction requests"
ON student_correction_requests FOR SELECT
USING (auth_user_role() IN ('FACULTY', 'HOD', 'DEAN', 'ADMIN', 'SYSTEM'));

CREATE POLICY "Faculty and admin adjudicate correction requests"
ON student_correction_requests FOR UPDATE
USING (auth_user_role() IN ('FACULTY', 'HOD', 'DEAN', 'ADMIN', 'SYSTEM'));

-- 9.7 AUDIT LEDGER
CREATE POLICY "Admin and system view audit ledger"
ON audit_ledger FOR SELECT
USING (auth_user_role() IN ('ADMIN', 'DEAN', 'SYSTEM'));

CREATE POLICY "System insert audit ledger"
ON audit_ledger FOR INSERT
WITH CHECK (true);
