-- Exclude CANCELLED and future unstarted SCHEDULED lecture sessions from unified conducted history,
-- and mark premature unstarted Dec 4 Mini Project row CANCELLED so it only becomes active at 13:45 IST.
UPDATE public.lecture_sessions
SET status = 'CANCELLED'::session_status
WHERE session_id = '597948f4-e767-4621-a848-49b4a615865b'::uuid
  AND status = 'SCHEDULED'::session_status
  AND NOT EXISTS (
      SELECT 1 FROM public.final_attendance_records far WHERE far.session_id = lecture_sessions.session_id
  );

CREATE OR REPLACE VIEW public.v_sessions_unified AS
WITH combined_sessions AS (
    SELECT
        d.session_id,
        d.session_date,
        d.start_time,
        d.end_time,
        d.offering_id,
        d.subject_code,
        d.subject_name,
        d.faculty_name,
        d.faculty_initials,
        d.section_name,
        d.academic_year,
        'COMPLETED'::text AS session_status,
        'HISTORICAL_DATASET'::text AS record_origin,
        d.created_at,
        2 AS precedence_rank
    FROM public.demo_simulated_sessions d
    WHERE d.session_date <= DATE '2026-11-30'
    UNION ALL
    SELECT
        ls.session_id,
        ls.session_date,
        (ls.scheduled_start AT TIME ZONE 'Asia/Kolkata')::time without time zone AS start_time,
        (ls.scheduled_end AT TIME ZONE 'Asia/Kolkata')::time without time zone AS end_time,
        ls.offering_id::text AS offering_id,
        s.code AS subject_code,
        s.name AS subject_name,
        COALESCE(u.full_name, 'Faculty'::character varying) AS faculty_name,
        NULL::text AS faculty_initials,
        COALESCE(cs.name, '5A'::character varying) AS section_name,
        COALESCE(ay.year_label, '2026-27'::character varying) AS academic_year,
        ls.status::text AS session_status,
        'LIVE_ATTENDANCE'::text AS record_origin,
        ls.created_at,
        1 AS precedence_rank
    FROM public.lecture_sessions ls
    LEFT JOIN public.course_offerings co ON ls.offering_id = co.offering_id
    LEFT JOIN public.subjects s ON co.subject_id = s.subject_id
    LEFT JOIN public.users u ON ls.actual_faculty_id = u.user_id
    LEFT JOIN public.class_sections cs ON co.section_id = cs.section_id
    LEFT JOIN public.academic_years ay ON co.academic_year_id = ay.academic_year_id
    WHERE COALESCE(s.is_fixture, false) = false
      AND COALESCE(co.is_fixture, false) = false
      AND ls.status <> 'CANCELLED'::session_status
      AND (ls.status <> 'SCHEDULED'::session_status OR ls.scheduled_start <= NOW())
),
deduped AS (
    SELECT
        combined_sessions.*,
        row_number() OVER (
            PARTITION BY combined_sessions.session_date, combined_sessions.start_time, combined_sessions.offering_id, combined_sessions.section_name
            ORDER BY combined_sessions.precedence_rank, combined_sessions.created_at DESC
        ) AS rn
    FROM combined_sessions
)
SELECT
    session_id,
    session_date,
    start_time,
    end_time,
    offering_id,
    subject_code,
    subject_name,
    faculty_name,
    faculty_initials,
    section_name,
    academic_year,
    session_status,
    record_origin,
    created_at
FROM deduped
WHERE rn = 1;
