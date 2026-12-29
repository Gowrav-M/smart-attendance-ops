-- Migration 021: Standardize classroom CS-502 everywhere and activate NPTEL501 offering

-- 1. Update classroom room_number from CS-302 to CS-502
UPDATE public.classrooms
SET room_number = 'CS-502'
WHERE classroom_id = 'cd494e1d-1648-45ca-9a22-bc16aac48ff5'
   OR room_number = 'CS-302';

-- 2. Ensure NPTEL501 is active and mapped as an active Section 5A Term Course Offering
UPDATE public.subjects
SET is_active = true,
    is_fixture = false
WHERE code = 'NPTEL501';

INSERT INTO public.course_offerings (
  offering_id,
  subject_id,
  section_id,
  primary_faculty_id,
  academic_year_id,
  is_active,
  is_fixture
)
VALUES (
  '50000001-0000-0000-0000-000000000011',
  '1fccc7ea-ab49-4a5d-9f8b-b252a5c39674',
  '432b2310-a3bd-42e0-bb85-d84631ba952b',
  'f0000000-0000-0000-0000-000000000006',
  '8915df7f-b637-440c-a549-2267d1703623',
  true,
  false
)
ON CONFLICT (offering_id) DO UPDATE
SET is_active = true,
    is_fixture = false;

-- 3. Update public telemetry RPC room fallback to CS-502
CREATE OR REPLACE FUNCTION public.get_public_platform_telemetry()
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_now_ist timestamp := (now() AT TIME ZONE 'Asia/Kolkata');
  v_dow integer := EXTRACT(ISODOW FROM v_now_ist)::integer;
  v_time time := v_now_ist::time;
  v_cohort integer := 0;
  v_compliant integer := 0;
  v_condonation integer := 0;
  v_shortage integer := 0;
  v_overall_pct numeric := 0;
  v_verified_sessions integer := 0;
  v_conflicts integer := 0;
  v_biometrics integer := 0;
  v_active_subjects integer := 0;
  v_timetable_slots integer := 0;
  v_slot jsonb;
BEGIN
  WITH per_student AS (
    SELECT
      student_usn,
      COUNT(*) AS total_conducted,
      SUM(CASE WHEN upper(normalized_status) IN ('PRESENT', 'LATE') THEN 1 ELSE 0 END) AS attended
    FROM public.v_attendance_unified
    WHERE student_usn LIKE '4MN%'
    GROUP BY student_usn
  ),
  pcts AS (
    SELECT
      student_usn,
      ROUND((100.0 * attended / NULLIF(total_conducted, 0))::numeric, 1) AS pct
    FROM per_student
  )
  SELECT
    COUNT(*)::integer,
    COUNT(*) FILTER (WHERE pct >= 85.0)::integer,
    COUNT(*) FILTER (WHERE pct >= 75.0 AND pct < 85.0)::integer,
    COUNT(*) FILTER (WHERE pct < 75.0)::integer,
    COALESCE(ROUND(AVG(pct), 1), 0)
  INTO v_cohort, v_compliant, v_condonation, v_shortage, v_overall_pct
  FROM pcts;

  SELECT
    (SELECT COUNT(*)::integer FROM public.demo_simulated_sessions) +
    (
      SELECT COUNT(*)::integer
      FROM public.lecture_sessions ls
      JOIN public.course_offerings co ON ls.offering_id = co.offering_id
      JOIN public.subjects s ON co.subject_id = s.subject_id
      WHERE COALESCE(s.is_fixture, false) = false
    )
  INTO v_verified_sessions;

  SELECT COUNT(*)::integer INTO v_conflicts FROM public.attendance_conflicts;
  SELECT COUNT(*)::integer INTO v_biometrics FROM public.student_biometrics WHERE is_active = true;
  SELECT COUNT(*)::integer INTO v_active_subjects FROM public.subjects WHERE is_active = true AND COALESCE(is_fixture, false) = false;
  SELECT COUNT(*)::integer INTO v_timetable_slots FROM public.timetable_slots WHERE is_active = true;

  SELECT jsonb_build_object(
    'subject_code', s.code,
    'subject_name', s.name,
    'faculty_name', COALESCE(u.full_name, 'CSE (AIML) Faculty'),
    'room_number', COALESCE(cr.room_number, 'CS-502'),
    'day_of_week', ts.day_of_week,
    'start_time', to_char(ts.start_time, 'HH24:MI'),
    'end_time', to_char(ts.end_time, 'HH24:MI'),
    'is_live_now', (ts.day_of_week = v_dow AND v_time BETWEEN ts.start_time AND ts.end_time)
  )
  INTO v_slot
  FROM public.timetable_slots ts
  JOIN public.course_offerings co ON ts.offering_id = co.offering_id
  JOIN public.subjects s ON co.subject_id = s.subject_id
  LEFT JOIN public.faculty f ON co.primary_faculty_id = f.faculty_id
  LEFT JOIN public.users u ON f.faculty_id = u.user_id
  LEFT JOIN public.classrooms cr ON ts.classroom_id = cr.classroom_id
  WHERE ts.is_active = true
  ORDER BY
    CASE WHEN ts.day_of_week = v_dow AND v_time BETWEEN ts.start_time AND ts.end_time THEN 0
         WHEN ts.day_of_week = v_dow AND v_time < ts.start_time THEN 1
         WHEN ts.day_of_week > v_dow THEN 2
         ELSE 3 END,
    ts.day_of_week ASC,
    ts.start_time ASC
  LIMIT 1;

  RETURN jsonb_build_object(
    'cohort_enrolled', v_cohort,
    'compliant_count', v_compliant,
    'condonation_count', v_condonation,
    'shortage_count', v_shortage,
    'overall_attendance_pct', v_overall_pct,
    'verified_sessions_count', v_verified_sessions,
    'conflicts_count', v_conflicts,
    'biometrics_enrolled_count', v_biometrics,
    'active_subjects_count', v_active_subjects,
    'timetable_slots_count', v_timetable_slots,
    'current_slot', COALESCE(v_slot, '{}'::jsonb)
  );
END;
$$;

REVOKE ALL ON FUNCTION public.get_public_platform_telemetry() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.get_public_platform_telemetry() TO anon, authenticated;
