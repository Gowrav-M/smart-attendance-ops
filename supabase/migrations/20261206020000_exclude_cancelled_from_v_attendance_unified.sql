-- Ensure v_attendance_unified never leaks attendance rows from CANCELLED lecture_sessions
-- (e.g. accidental pre-standby test sessions later marked CANCELLED).

CREATE OR REPLACE VIEW public.v_attendance_unified AS
WITH combined_records AS (
    SELECT
        far.record_id,
        far.session_id,
        ls.session_date,
        (ls.scheduled_start AT TIME ZONE 'Asia/Kolkata'::text)::time without time zone AS start_time,
        (ls.scheduled_end AT TIME ZONE 'Asia/Kolkata'::text)::time without time zone AS end_time,
        ls.offering_id::text AS offering_id,
        s.code AS subject_code,
        s.name AS subject_name,
        COALESCE(cs.name, '5A'::character varying) AS section_name,
        far.student_id::text AS student_id,
        st.usn AS student_usn,
        u.full_name AS student_name,
        CASE
            WHEN upper(far.status::text) = 'PRESENT'::text THEN 'PRESENT'::text
            WHEN upper(far.status::text) = 'LATE'::text THEN 'LATE'::text
            WHEN upper(far.status::text) = ANY (ARRAY['ABSENT'::text, 'ABSENT_UNEXCUSED'::text]) THEN 'ABSENT'::text
            WHEN upper(far.status::text) = 'EXCUSED'::text THEN 'EXCUSED'::text
            WHEN upper(far.status::text) = 'CONFLICT_REVIEW'::text THEN 'CONFLICT_REVIEW'::text
            ELSE far.status::text
        END AS normalized_status,
        far.status::text AS raw_status,
        CASE
            WHEN upper(far.status::text) = ANY (ARRAY['ABSENT'::text, 'ABSENT_UNEXCUSED'::text]) THEN NULL::timestamp with time zone
            ELSE COALESCE(far.captured_at, far.verified_at, far.finalized_at)
        END AS check_in_time,
        far.verification_method::text AS verification_method,
        NULL::double precision AS confidence_score,
        'LIVE_ATTENDANCE'::text AS record_origin,
        COALESCE(far.received_at, far.verified_at, far.finalized_at) AS created_at,
        1 AS precedence_rank,
        far.check_out_time,
        far.is_checked_out,
        far.exit_count,
        far.stay_duration_minutes,
        far.movement_events
    FROM public.final_attendance_records far
    JOIN public.lecture_sessions ls ON far.session_id = ls.session_id
    LEFT JOIN public.course_offerings co ON ls.offering_id = co.offering_id
    LEFT JOIN public.subjects s ON co.subject_id = s.subject_id
    LEFT JOIN public.class_sections cs ON co.section_id = cs.section_id
    LEFT JOIN public.students st ON far.student_id = st.student_id
    LEFT JOIN public.users u ON far.student_id = u.user_id
    WHERE COALESCE(s.is_fixture, false) = false
      AND COALESCE(co.is_fixture, false) = false
      AND COALESCE(ls.status::text, 'SCHEDULED') <> 'CANCELLED'
    UNION ALL
    SELECT
        d_1.record_id,
        d_1.session_id,
        s.session_date,
        s.start_time,
        s.end_time,
        s.offering_id,
        s.subject_code,
        s.subject_name,
        s.section_name,
        d_1.student_id,
        d_1.usn AS student_usn,
        d_1.student_name,
        CASE
            WHEN upper(d_1.status) = 'PRESENT'::text THEN 'PRESENT'::text
            WHEN upper(d_1.status) = 'LATE'::text THEN 'LATE'::text
            WHEN upper(d_1.status) = ANY (ARRAY['ABSENT'::text, 'ABSENT_UNEXCUSED'::text]) THEN 'ABSENT'::text
            WHEN upper(d_1.status) = 'EXCUSED'::text THEN 'EXCUSED'::text
            WHEN upper(d_1.status) = 'CONFLICT_REVIEW'::text THEN 'CONFLICT_REVIEW'::text
            ELSE d_1.status
        END AS normalized_status,
        d_1.status AS raw_status,
        CASE
            WHEN upper(d_1.status) = ANY (ARRAY['ABSENT'::text, 'ABSENT_UNEXCUSED'::text]) THEN NULL::timestamp with time zone
            ELSE d_1.check_in_time
        END AS check_in_time,
        d_1.verification_method,
        d_1.confidence_score,
        'HISTORICAL_DATASET'::text AS record_origin,
        d_1.created_at,
        2 AS precedence_rank,
        NULL::timestamp with time zone AS check_out_time,
        false AS is_checked_out,
        0 AS exit_count,
        NULL::numeric(6,2) AS stay_duration_minutes,
        '[]'::jsonb AS movement_events
    FROM public.demo_simulated_attendance d_1
    JOIN public.demo_simulated_sessions s ON d_1.session_id = s.session_id
    WHERE s.session_date <= '2026-11-30'::date
),
deduped AS (
    SELECT
        combined_records.*,
        row_number() OVER (
            PARTITION BY
                combined_records.student_usn,
                combined_records.session_date,
                combined_records.start_time,
                combined_records.offering_id,
                combined_records.section_name
            ORDER BY combined_records.precedence_rank, combined_records.created_at DESC NULLS LAST
        ) AS rn
    FROM combined_records
)
SELECT
    d.record_id,
    COALESCE(vs.session_id, d.session_id) AS session_id,
    d.session_date,
    d.start_time,
    COALESCE(vs.end_time, d.end_time) AS end_time,
    d.offering_id,
    COALESCE(vs.subject_code::character varying, d.subject_code) AS subject_code,
    COALESCE(vs.subject_name::character varying, d.subject_name) AS subject_name,
    d.section_name,
    d.student_id,
    d.student_usn,
    d.student_name,
    d.normalized_status,
    d.raw_status,
    d.check_in_time,
    d.verification_method,
    d.confidence_score,
    d.record_origin,
    d.created_at,
    d.check_out_time,
    d.is_checked_out,
    d.exit_count,
    d.stay_duration_minutes,
    d.movement_events
FROM deduped d
LEFT JOIN public.v_sessions_unified vs
  ON vs.session_date = d.session_date
 AND vs.start_time = d.start_time
 AND vs.offering_id = d.offering_id
 AND vs.section_name = d.section_name::text
WHERE d.rn = 1
  AND COALESCE(vs.session_status::text, 'SCHEDULED') <> 'CANCELLED';
