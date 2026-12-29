-- ============================================================================
-- Migration 015: Unified Attendance History Layer & RLS Hardening
--
-- Core Objectives:
-- 1. Create public.v_sessions_unified:
--    - Combines historical sessions (demo_simulated_sessions) and live sessions (lecture_sessions).
--    - Normalizes dates, start/end times, course offerings, subjects, and faculty.
--    - Preserves session status (COMPLETED, IN_PROGRESS, SCHEDULED).
-- 2. Create public.v_attendance_unified:
--    - Combines historical attendance (demo_simulated_attendance) and live attendance (final_attendance_records).
--    - Implements precise record-level deduplication:
--      PARTITION BY student_usn, session_date, start_time, end_time, offering_id, section_name
--      Live biometric records take precedence (rank 1) over historical records (rank 2).
--    - Implements explicit attendance status normalization:
--      PRESENT -> PRESENT
--      LATE -> LATE
--      ABSENT / ABSENT_UNEXCUSED -> ABSENT
--      EXCUSED -> EXCUSED
--      CONFLICT_REVIEW -> CONFLICT_REVIEW
--    - Preserves student USNs strictly from verified relations, never fallback to email.
--    - Real recorded confidence score or NULL (no invented values).
-- 3. Security & Row Level Security:
--    - WITH (security_invoker = true) on both views.
--    - Enable RLS on demo_simulated_sessions and demo_simulated_attendance.
--    - Restrict view and table SELECT to authenticated and service_role only.
--    - Strictly revoke anonymous access to student attendance data.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. ROW LEVEL SECURITY HARDENING ON HISTORICAL SOURCE TABLES
-- ----------------------------------------------------------------------------
ALTER TABLE public.demo_simulated_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.demo_simulated_attendance ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.demo_simulated_sessions FROM anon;
REVOKE ALL ON public.demo_simulated_attendance FROM anon;

GRANT SELECT ON public.demo_simulated_sessions TO authenticated, service_role;
GRANT SELECT ON public.demo_simulated_attendance TO authenticated, service_role;

DROP POLICY IF EXISTS "Authenticated users view demo simulated sessions" ON public.demo_simulated_sessions;
CREATE POLICY "Authenticated users view demo simulated sessions" 
ON public.demo_simulated_sessions FOR SELECT 
TO authenticated, service_role
USING (auth.uid() IS NOT NULL);

DROP POLICY IF EXISTS "Authenticated users view demo simulated attendance" ON public.demo_simulated_attendance;
CREATE POLICY "Authenticated users view demo simulated attendance" 
ON public.demo_simulated_attendance FOR SELECT 
TO authenticated, service_role
USING (auth.uid() IS NOT NULL);

-- ----------------------------------------------------------------------------
-- 2. UNIFIED SESSIONS VIEW
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW public.v_sessions_unified
WITH (security_invoker = true) AS
SELECT 
    d.session_id,
    d.session_date,
    d.start_time,
    d.end_time,
    d.offering_id::text as offering_id,
    d.subject_code,
    d.subject_name,
    d.faculty_name,
    d.faculty_initials,
    d.section_name,
    d.academic_year,
    'COMPLETED'::text as session_status,
    'HISTORICAL_DATASET'::text as record_origin,
    d.created_at
FROM public.demo_simulated_sessions d

UNION ALL

SELECT 
    ls.session_id,
    ls.session_date,
    ls.scheduled_start::time as start_time,
    ls.scheduled_end::time as end_time,
    ls.offering_id::text as offering_id,
    s.code as subject_code,
    s.name as subject_name,
    COALESCE(u.full_name, 'Faculty') as faculty_name,
    NULL::text as faculty_initials,
    COALESCE(cs.name, '5A') as section_name,
    COALESCE(ay.year_label, '2026-27') as academic_year,
    ls.status::text as session_status,
    'LIVE_ATTENDANCE'::text as record_origin,
    ls.created_at
FROM public.lecture_sessions ls
LEFT JOIN public.course_offerings co ON ls.offering_id = co.offering_id
LEFT JOIN public.subjects s ON co.subject_id = s.subject_id
LEFT JOIN public.users u ON ls.actual_faculty_id = u.user_id
LEFT JOIN public.class_sections cs ON co.section_id = cs.section_id
LEFT JOIN public.academic_years ay ON co.academic_year_id = ay.academic_year_id;

-- ----------------------------------------------------------------------------
-- 3. UNIFIED ATTENDANCE VIEW (WITH EXACT VALIDATED DEDUPLICATION)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW public.v_attendance_unified
WITH (security_invoker = true) AS
WITH combined_records AS (
  -- 1. Live records (Precedence 1)
  SELECT 
    far.record_id,
    far.session_id,
    ls.session_date,
    ls.scheduled_start::time as start_time,
    ls.scheduled_end::time as end_time,
    ls.offering_id::text as offering_id,
    s.code as subject_code,
    s.name as subject_name,
    COALESCE(cs.name, '5A') as section_name,
    far.student_id::text as student_id,
    st.usn as student_usn,
    u.full_name as student_name,
    CASE
      WHEN UPPER(far.status::text) = 'PRESENT' THEN 'PRESENT'
      WHEN UPPER(far.status::text) = 'LATE' THEN 'LATE'
      WHEN UPPER(far.status::text) IN ('ABSENT', 'ABSENT_UNEXCUSED') THEN 'ABSENT'
      WHEN UPPER(far.status::text) = 'EXCUSED' THEN 'EXCUSED'
      WHEN UPPER(far.status::text) = 'CONFLICT_REVIEW' THEN 'CONFLICT_REVIEW'
      ELSE far.status::text
    END as normalized_status,
    far.status::text as raw_status,
    COALESCE(far.verified_at, far.captured_at, far.finalized_at) as check_in_time,
    far.verification_method::text as verification_method,
    NULL::double precision as confidence_score,
    'LIVE_ATTENDANCE'::text as record_origin,
    COALESCE(far.received_at, far.verified_at) as created_at,
    1 as precedence_rank
  FROM public.final_attendance_records far
  JOIN public.lecture_sessions ls ON far.session_id = ls.session_id
  LEFT JOIN public.course_offerings co ON ls.offering_id = co.offering_id
  LEFT JOIN public.subjects s ON co.subject_id = s.subject_id
  LEFT JOIN public.class_sections cs ON co.section_id = cs.section_id
  LEFT JOIN public.students st ON far.student_id = st.student_id
  LEFT JOIN public.users u ON far.student_id = u.user_id

  UNION ALL

  -- 2. Historical records (Precedence 2)
  SELECT 
    d.record_id,
    d.session_id,
    s.session_date,
    s.start_time,
    s.end_time,
    s.offering_id::text as offering_id,
    s.subject_code,
    s.subject_name,
    s.section_name,
    d.student_id,
    d.usn as student_usn,
    d.student_name,
    CASE
      WHEN UPPER(d.status) = 'PRESENT' THEN 'PRESENT'
      WHEN UPPER(d.status) = 'LATE' THEN 'LATE'
      WHEN UPPER(d.status) IN ('ABSENT', 'ABSENT_UNEXCUSED') THEN 'ABSENT'
      WHEN UPPER(d.status) = 'EXCUSED' THEN 'EXCUSED'
      WHEN UPPER(d.status) = 'CONFLICT_REVIEW' THEN 'CONFLICT_REVIEW'
      ELSE d.status
    END as normalized_status,
    d.status as raw_status,
    d.check_in_time,
    d.verification_method,
    d.confidence_score,
    'HISTORICAL_DATASET'::text as record_origin,
    d.created_at,
    2 as precedence_rank
  FROM public.demo_simulated_attendance d
  JOIN public.demo_simulated_sessions s ON d.session_id = s.session_id
),
deduped AS (
  SELECT *,
    ROW_NUMBER() OVER (
      PARTITION BY student_usn, session_date, start_time, end_time, offering_id, section_name
      ORDER BY precedence_rank ASC
    ) as rn
  FROM combined_records
)
SELECT 
  record_id,
  session_id,
  session_date,
  start_time,
  end_time,
  offering_id,
  subject_code,
  subject_name,
  section_name,
  student_id,
  student_usn,
  student_name,
  normalized_status,
  raw_status,
  check_in_time,
  verification_method,
  confidence_score,
  record_origin,
  created_at
FROM deduped
WHERE rn = 1;

-- ----------------------------------------------------------------------------
-- 4. VIEW PERMISSIONS (AUTHENTICATED & SERVICE ROLE ONLY; NO ANON ACCESS)
-- ----------------------------------------------------------------------------
GRANT SELECT ON public.v_sessions_unified TO authenticated, service_role;
GRANT SELECT ON public.v_attendance_unified TO authenticated, service_role;

REVOKE ALL ON public.v_sessions_unified FROM anon;
REVOKE ALL ON public.v_attendance_unified FROM anon;
