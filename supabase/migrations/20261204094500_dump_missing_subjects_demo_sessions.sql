-- Migration: Seed historical demo sessions (2026-09-01 to 2026-11-30) for Mini Project (BAI586),
-- Data Visualization Lab (BAIL 504), Placement & Training (TRAIN501), MUSIC (BPEK559), and NPTEL501.

WITH slots(dow, start_t, end_t, offering_id, subject_code, subject_name, faculty_name, faculty_initials) AS (
    VALUES
        (1, '14:35:00'::time, '15:30:00'::time, '50000001-0000-0000-0000-000000000009'::uuid, 'TRAIN501', 'Placement and Training', 'Prof. Shreenidhi N Koppal', 'SNK'),
        (1, '15:30:00'::time, '16:15:00'::time, '50000001-0000-0000-0000-000000000010'::uuid, 'BPEK559', 'MUSIC', 'Dr. Sunil C', 'SNC'),
        (2, '12:00:00'::time, '13:00:00'::time, '50000001-0000-0000-0000-000000000011'::uuid, 'NPTEL501', 'NPTEL VIDEOS', 'Prof. Gowthami CN', 'GCN'),
        (2, '13:45:00'::time, '16:15:00'::time, '50000001-0000-0000-0000-000000000007'::uuid, 'BAIL 504', 'Data Visualization Lab', 'Mr. Vinay Kumar V K', 'VK'),
        (3, '14:35:00'::time, '15:30:00'::time, '50000001-0000-0000-0000-000000000009'::uuid, 'TRAIN501', 'Placement and Training', 'Prof. Shreenidhi N Koppal', 'SNK'),
        (3, '15:30:00'::time, '16:15:00'::time, '50000001-0000-0000-0000-000000000010'::uuid, 'BPEK559', 'MUSIC', 'Dr. Sunil C', 'SNC'),
        (4, '13:45:00'::time, '16:15:00'::time, '50000001-0000-0000-0000-000000000007'::uuid, 'BAIL 504', 'Data Visualization Lab', 'Mr. Vinay Kumar V K', 'VK'),
        (5, '13:45:00'::time, '16:15:00'::time, '50000001-0000-0000-0000-000000000008'::uuid, 'BAI586', 'Mini Project', 'Prof. Abhilash R / Prof. Shreenidhi N Koppal', 'AR / SNK')
),
days AS (
    SELECT gs::date AS d, EXTRACT(ISODOW FROM gs)::int AS dow
    FROM generate_series(DATE '2026-09-01', DATE '2026-11-30', interval '1 day') AS gs
    WHERE EXTRACT(ISODOW FROM gs)::int BETWEEN 1 AND 5
      AND gs::date NOT IN (
          DATE '2026-09-04', DATE '2026-09-08', DATE '2026-09-14', DATE '2026-09-17',
          DATE '2026-09-25', DATE '2026-10-02', DATE '2026-10-20', DATE '2026-10-21'
      )
)
INSERT INTO public.demo_simulated_sessions (
    session_id, session_date, start_time, end_time, offering_id,
    subject_code, subject_name, faculty_name, faculty_initials,
    section_name, academic_year, provenance, created_at
)
SELECT
    (md5('demo_sim:' || days.d::text || ':' || slots.subject_code || ':' || slots.start_t::text))::uuid,
    days.d,
    slots.start_t,
    slots.end_t,
    slots.offering_id,
    slots.subject_code,
    slots.subject_name,
    slots.faculty_name,
    slots.faculty_initials,
    '5A',
    '2026-27',
    'DEMO_SIMULATED',
    NOW()
FROM days
JOIN slots ON slots.dow = days.dow
ON CONFLICT (session_id) DO NOTHING;

INSERT INTO public.demo_simulated_attendance (
    record_id, session_id, student_id, usn, student_name, status,
    check_in_time, verification_method, confidence_score, provenance, created_at
)
SELECT
    (md5(s.session_id::text || ':' || st.usn))::uuid,
    s.session_id,
    st.student_id::text,
    st.usn,
    u.full_name,
    CASE WHEN st.usn = '4MN24CI014' OR (('x' || substr(md5(s.session_id::text || st.usn), 1, 8))::bit(31)::int % 100) < 86
         THEN 'PRESENT' ELSE 'ABSENT_UNEXCUSED' END,
    CASE WHEN st.usn = '4MN24CI014' OR (('x' || substr(md5(s.session_id::text || st.usn), 1, 8))::bit(31)::int % 100) < 86
         THEN ((s.session_date::text || ' ' || s.start_time::text || '+05:30')::timestamptz
               + (((('x' || substr(md5(st.usn || s.session_id::text), 1, 4))::bit(15)::int % 240) - 120) || ' seconds')::interval)
         ELSE NULL END,
    'DEMO_SIMULATED',
    CASE WHEN st.usn = '4MN24CI014' THEN 0.96
         WHEN (('x' || substr(md5(s.session_id::text || st.usn), 1, 8))::bit(31)::int % 100) < 86
         THEN 0.87 + ((('x' || substr(md5(st.usn), 1, 4))::bit(15)::int % 9) / 100.0)
         ELSE 0.0 END,
    'DEMO_SIMULATED',
    NOW()
FROM public.demo_simulated_sessions s
CROSS JOIN public.students st
JOIN public.users u ON u.user_id = st.student_id
WHERE s.subject_code IN ('BAI586', 'BAIL 504', 'TRAIN501', 'BPEK559', 'NPTEL501')
  AND st.usn LIKE '4MN%'
  AND u.is_active = true
ON CONFLICT (record_id) DO NOTHING;
