-- Allow Admin-configured timetable_slots on any day of week (1..7, including Saturday/Sunday when explicitly added)
-- and cancel the two accidental Dec 5 fallback sessions (BCS 501 / BPEK559) generated prior to Standby Mode.

UPDATE public.lecture_sessions
SET status = 'CANCELLED'::session_status
WHERE session_id IN (
    'e6c01506-9b31-4b55-b51e-248ba1b7362c'::uuid,
    '84bc343d-3580-47b5-a3e7-a5c828f28ab9'::uuid
);

CREATE OR REPLACE FUNCTION public.sync_and_finalize_live_sessions(p_target_date date DEFAULT NULL::date)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public', 'pg_temp'
AS $function$
DECLARE
    v_now_ist timestamp := (NOW() AT TIME ZONE 'Asia/Kolkata');
    v_today_ist date := v_now_ist::date;
    v_cutoff_date date := GREATEST(COALESCE(p_target_date, v_today_ist), DATE '2026-12-01');
    v_now_time time := v_now_ist::time;
    v_classroom_id uuid;
    v_sys_actor uuid := 'e90cf5a6-5f36-46cd-cf58-945f88ce2e33'::uuid;
    v_day date;
    v_slot RECORD;
    v_sched_start timestamptz;
    v_sched_end timestamptz;
    v_status session_status;
    v_sess RECORD;
    v_created_count integer := 0;
    v_activated_sessions integer := 0;
    v_finalized_sessions integer := 0;
    v_marked_absent integer := 0;
    v_rows integer := 0;
BEGIN
    SELECT classroom_id INTO v_classroom_id FROM public.classrooms WHERE is_active = true LIMIT 1;
    IF v_classroom_id IS NULL THEN
        RETURN jsonb_build_object('success', false, 'error', 'NO_ACTIVE_CLASSROOM');
    END IF;

    IF v_cutoff_date >= DATE '2026-12-01' THEN
        FOR v_day IN
            SELECT gs::date FROM generate_series(DATE '2026-12-01', v_cutoff_date, interval '1 day') AS gs
        LOOP
            FOR v_slot IN
                SELECT ts.slot_id, ts.offering_id, ts.classroom_id, ts.start_time, ts.end_time, co.primary_faculty_id
                FROM public.timetable_slots ts
                JOIN public.course_offerings co ON co.offering_id = ts.offering_id
                JOIN public.subjects s ON s.subject_id = co.subject_id
                WHERE ts.is_active = true
                  AND co.is_active = true
                  AND COALESCE(co.is_fixture, false) = false
                  AND COALESCE(s.is_fixture, false) = false
                  AND ts.day_of_week = EXTRACT(ISODOW FROM v_day)::int
                  AND (v_day < v_today_ist OR (v_day = v_today_ist AND ts.start_time <= v_now_time))
                ORDER BY ts.start_time ASC
            LOOP
                v_sched_start := (v_day::text || ' ' || v_slot.start_time::text || '+05:30')::timestamptz;
                v_sched_end := (v_day::text || ' ' || v_slot.end_time::text || '+05:30')::timestamptz;

                IF NOT EXISTS (
                    SELECT 1 FROM public.lecture_sessions ls
                    WHERE ls.offering_id = v_slot.offering_id
                      AND ls.session_date = v_day
                      AND ls.scheduled_start = v_sched_start
                      AND ls.status <> 'CANCELLED'::session_status
                )
                AND NOT EXISTS (
                    SELECT 1 FROM public.lecture_sessions ls
                    WHERE ls.session_date = v_day
                      AND ls.classroom_id = COALESCE(v_slot.classroom_id, v_classroom_id)
                      AND ls.slot_id IS NULL
                      AND ls.status <> 'CANCELLED'::session_status
                      AND ls.scheduled_start < v_sched_end
                      AND ls.scheduled_end > v_sched_start
                ) THEN
                    v_status := CASE
                        WHEN v_day < v_today_ist OR v_slot.end_time <= v_now_time THEN 'COMPLETED'::session_status
                        ELSE 'IN_PROGRESS'::session_status
                    END;
                    INSERT INTO public.lecture_sessions (
                        slot_id, offering_id, classroom_id, session_date,
                        scheduled_start, scheduled_end, status, actual_faculty_id
                    ) VALUES (
                        v_slot.slot_id,
                        v_slot.offering_id,
                        COALESCE(v_slot.classroom_id, v_classroom_id),
                        v_day,
                        v_sched_start,
                        v_sched_end,
                        v_status,
                        v_slot.primary_faculty_id
                    );
                    v_created_count := v_created_count + 1;
                END IF;
            END LOOP;
        END LOOP;
    END IF;

    UPDATE public.lecture_sessions ls
    SET status = 'IN_PROGRESS'::session_status
    WHERE ls.status = 'SCHEDULED'::session_status
      AND ls.session_date = v_today_ist
      AND ls.scheduled_start <= NOW()
      AND ls.scheduled_end > NOW();
    GET DIAGNOSTICS v_activated_sessions = ROW_COUNT;

    FOR v_sess IN
        SELECT ls.session_id, ls.status, co.section_id, co.academic_year_id
        FROM public.lecture_sessions ls
        JOIN public.course_offerings co ON co.offering_id = ls.offering_id
        JOIN public.subjects s ON s.subject_id = co.subject_id
        WHERE ls.session_date >= DATE '2026-12-01'
          AND COALESCE(co.is_fixture, false) = false
          AND COALESCE(s.is_fixture, false) = false
          AND ls.status IN ('SCHEDULED'::session_status, 'IN_PROGRESS'::session_status, 'COMPLETED'::session_status)
          AND (ls.session_date < v_today_ist OR ls.scheduled_end <= NOW() OR ls.status = 'COMPLETED'::session_status)
    LOOP
        IF v_sess.status <> 'COMPLETED'::session_status THEN
            UPDATE public.lecture_sessions
            SET status = 'COMPLETED'::session_status
            WHERE session_id = v_sess.session_id;
            v_finalized_sessions := v_finalized_sessions + 1;
        END IF;

        INSERT INTO public.final_attendance_records (
            session_id, student_id, status, verification_method,
            verified_at, finalized_by, sync_status, conflict_flag
        )
        SELECT
            v_sess.session_id,
            se.student_id,
            'ABSENT'::attendance_status,
            'EDGE_KIOSK_AUTOMATED'::verification_channel,
            NOW(),
            v_sys_actor,
            'SYNCED',
            false
        FROM public.student_enrollments se
        JOIN public.students st ON st.student_id = se.student_id
        JOIN public.users u ON u.user_id = st.student_id
        WHERE se.section_id = v_sess.section_id
          AND se.academic_year_id = v_sess.academic_year_id
          AND u.is_active = true
          AND st.usn LIKE '4MN%'
        ON CONFLICT (session_id, student_id) DO NOTHING;

        GET DIAGNOSTICS v_rows = ROW_COUNT;
        v_marked_absent := v_marked_absent + v_rows;
    END LOOP;

    RETURN jsonb_build_object(
        'success', true,
        'created_sessions', v_created_count,
        'activated_sessions', v_activated_sessions,
        'finalized_sessions', v_finalized_sessions,
        'auto_absent_rows', v_marked_absent
    );
END;
$function$;

SELECT public.sync_and_finalize_live_sessions();
