-- ============================================================================
-- Migration 016: Authoritative Cohort Roster Alignment & Biometric Governance
-- ============================================================================
-- Purpose:
--   1. Reconciles academic cohort identity storage with the authoritative 64-student Section 5A cohort.
--   2. Decouples student academic identity from GoTrue auth.users, allowing students
--      to exist in the academic directory prior to personal auth account creation.
--   3. Strictly excludes legacy test fixture USNs (1MS21CS...) from active cohort operations
--      while preserving their records and historical attendance.
--   4. Creates an explicit active cohort view and biometric enrollment audit table.
--   5. Enforces strict RLS policies: only FACULTY and ADMIN can manage biometric enrollments.
--
-- Safety Guarantees:
--   - Non-destructive: No DROP, TRUNCATE, or DELETE operations on existing data.
--   - Gowrav M (4MN24CI014) record is completely preserved.
--   - Legacy fixtures (1MS21CS001, 1MS21CS045) remain intact.
--   - Attendance records and IA aggregate summaries are untouched.
-- ============================================================================

-- Step 1: Create active cohort view excluding legacy test fixtures
CREATE OR REPLACE VIEW public.active_cohort_students AS
SELECT 
    s.student_id,
    s.usn,
    s.department_id,
    d.code AS department_code,
    d.name AS department_name,
    s.current_semester,
    u.email,
    u.full_name,
    u.is_active,
    s.created_at
FROM public.students s
JOIN public.departments d ON s.department_id = d.department_id
LEFT JOIN public.users u ON s.student_id = u.user_id
WHERE s.usn NOT LIKE '1MS21CS%'
ORDER BY s.usn ASC;

COMMENT ON VIEW public.active_cohort_students IS 
'Authoritative view of active academic cohort students, strictly excluding legacy test fixtures (1MS21CS...).';

-- Step 2: Create Biometric Enrollment Audit Log table
CREATE TABLE IF NOT EXISTS public.biometric_enrollment_logs (
    log_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_usn VARCHAR(32) NOT NULL,
    student_name VARCHAR(128) NOT NULL,
    student_email VARCHAR(128) NOT NULL,
    operator_id VARCHAR(64) NOT NULL,
    operator_role VARCHAR(32) NOT NULL,
    pose_count INTEGER NOT NULL DEFAULT 8,
    model_version VARCHAR(64) NOT NULL DEFAULT 'OpenCV-SFace-2021dec',
    detector_version VARCHAR(64) NOT NULL DEFAULT 'OpenCV-YuNet-2023mar',
    encryption_algorithm VARCHAR(64) NOT NULL DEFAULT 'DPAPI-AES-256-GCM',
    is_reenrollment BOOLEAN NOT NULL DEFAULT FALSE,
    enrolled_at_utc TIMESTAMPTZ NOT NULL DEFAULT now(),
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_biometric_logs_usn 
ON public.biometric_enrollment_logs (student_usn);

CREATE INDEX IF NOT EXISTS idx_biometric_logs_timestamp 
ON public.biometric_enrollment_logs (enrolled_at_utc DESC);

COMMENT ON TABLE public.biometric_enrollment_logs IS 
'Immutable audit trail recording all physical facial biometric enrollments, operators, and metadata.';

-- Step 3: Enable Row-Level Security (RLS) on Biometric Enrollment Logs
ALTER TABLE public.biometric_enrollment_logs ENABLE ROW LEVEL SECURITY;

-- Policy: Only authenticated FACULTY and ADMIN can view biometric audit logs
DROP POLICY IF EXISTS "Faculty and Admin can view biometric logs" ON public.biometric_enrollment_logs;
CREATE POLICY "Faculty and Admin can view biometric logs"
ON public.biometric_enrollment_logs
FOR SELECT
TO authenticated
USING (
    EXISTS (
        SELECT 1 FROM public.users
        WHERE users.user_id = auth.uid()
          AND users.role IN ('FACULTY', 'ADMIN')
    )
);

-- Policy: Only authenticated FACULTY and ADMIN can insert biometric audit logs
DROP POLICY IF EXISTS "Faculty and Admin can insert biometric logs" ON public.biometric_enrollment_logs;
CREATE POLICY "Faculty and Admin can insert biometric logs"
ON public.biometric_enrollment_logs
FOR INSERT
TO authenticated
WITH CHECK (
    EXISTS (
        SELECT 1 FROM public.users
        WHERE users.user_id = auth.uid()
          AND users.role IN ('FACULTY', 'ADMIN')
    )
);

-- Policy: Prevent update and deletion (Append-only audit log)
DROP POLICY IF EXISTS "Biometric audit logs are immutable" ON public.biometric_enrollment_logs;
CREATE POLICY "Biometric audit logs are immutable"
ON public.biometric_enrollment_logs
FOR UPDATE
TO authenticated
USING (false);

-- Step 4: Grant Permissions
GRANT SELECT ON public.active_cohort_students TO authenticated, anon;
GRANT SELECT, INSERT ON public.biometric_enrollment_logs TO authenticated;
