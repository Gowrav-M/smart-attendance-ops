-- Time-travel / retroactive check-in timestamp support for agent_mark_attendance & faculty_mark_attendance,
-- plus fix for the 30 Dec 2 Period 1 BAI515A rows marked at 21:00 IST -> class start 08:30 AM IST.

DROP FUNCTION IF EXISTS public.agent_mark_attendance(
    text[],
    public.attendance_status,
    uuid,
    text,
    date,
    time without time zone,
    text
);

CREATE OR REPLACE FUNCTION public.agent_mark_attendance(
    p_student_usns text[],
    p_status public.attendance_status DEFAULT 'PRESENT'::public.attendance_status,
    p_session_id uuid DEFAULT NULL::uuid,
    p_course_code text DEFAULT NULL::text,
    p_target_date date DEFAULT NULL::date,
    p_start_time time without time zone DEFAULT NULL::time without time zone,
    p_notes text DEFAULT NULL::text,
    p_checkin_time time without time zone DEFAULT NULL::time without time zone
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public', 'auth', 'pg_temp'
AS $function$
DECLARE
    v_caller_id uuid := auth.uid();
    v_caller RECORD;
    v_today_ist date := (NOW() AT TIME ZONE 'Asia/Kolkata')::date;
    v_target_date date := COALESCE(p_target_date, v_today_ist);
    v_sess RECORD;
    v_norm_course text := upper(regexp_replace(COALESCE(p_course_code, ''), '[^A-Za-z0-9]', '', 'g'));
    v_usns text[];
    v_marked_usns text[] := ARRAY[]::text[];
    v_stu RECORD;
    v_effective_verified_at timestamptz;
BEGIN
    IF v_caller_id IS NULL THEN
        RAISE EXCEPTION 'Authentication required';
    END IF;

    SELECT user_id, email, role, is_active INTO v_caller
    FROM public.users
    WHERE user_id = v_caller_id;

    IF NOT FOUND OR NOT v_caller.is_active OR v_caller.role NOT IN ('ADMIN'::public.user_role, 'SYSTEM'::public.user_role, 'FACULTY'::public.user_role) THEN
        RAISE EXCEPTION 'Unauthorized: Faculty or Admin access required';
    END IF;

    SELECT ARRAY(
        SELECT DISTINCT upper(trim(x))
        FROM unnest(COALESCE(p_student_usns, ARRAY[]::text[])) AS x
        WHERE trim(x) <> ''
    ) INTO v_usns;

    IF array_length(v_usns, 1) IS NULL THEN
        RETURN jsonb_build_object('success', false, 'error', 'NO_USNS_PROVIDED', 'marked_count', 0);
    END IF;

    PERFORM public.sync_and_finalize_live_sessions(v_target_date);

    IF p_session_id IS NOT NULL THEN
        SELECT ls.session_id, ls.session_date, ls.scheduled_start, ls.scheduled_end,
               (ls.scheduled_start AT TIME ZONE 'Asia/Kolkata')::time AS start_time_ist,
               s.code AS subject_code, s.name AS subject_name,
               co.section_id, co.academic_year_id
        INTO v_sess
        FROM public.lecture_sessions ls
        JOIN public.course_offerings co ON co.offering_id = ls.offering_id
        JOIN public.subjects s ON s.subject_id = co.subject_id
        WHERE ls.session_id = p_session_id
          AND COALESCE(co.is_fixture, false) = false
          AND COALESCE(s.is_fixture, false) = false
        LIMIT 1;
    ELSE
        SELECT ls.session_id, ls.session_date, ls.scheduled_start, ls.scheduled_end,
               (ls.scheduled_start AT TIME ZONE 'Asia/Kolkata')::time AS start_time_ist,
               s.code AS subject_code, s.name AS subject_name,
               co.section_id, co.academic_year_id
        INTO v_sess
        FROM public.lecture_sessions ls
        JOIN public.course_offerings co ON co.offering_id = ls.offering_id
        JOIN public.subjects s ON s.subject_id = co.subject_id
        WHERE ls.session_date = v_target_date
          AND COALESCE(co.is_fixture, false) = false
          AND COALESCE(s.is_fixture, false) = false
          AND (
              p_start_time IS NULL
              OR abs(EXTRACT(EPOCH FROM (((ls.scheduled_start AT TIME ZONE 'Asia/Kolkata')::time) - p_start_time))) < 600
          )
          AND (
              v_norm_course = ''
              OR upper(regexp_replace(s.code, '[^A-Za-z0-9]', '', 'g')) LIKE '%' || v_norm_course || '%'
              OR upper(regexp_replace(s.name, '[^A-Za-z0-9]', '', 'g')) LIKE '%' || v_norm_course || '%'
          )
        ORDER BY ls.scheduled_start DESC
        LIMIT 1;

        IF NOT FOUND THEN
            SELECT ls.session_id, ls.session_date, ls.scheduled_start, ls.scheduled_end,
                   (ls.scheduled_start AT TIME ZONE 'Asia/Kolkata')::time AS start_time_ist,
                   s.code AS subject_code, s.name AS subject_name,
                   co.section_id, co.academic_year_id
            INTO v_sess
            FROM public.lecture_sessions ls
            JOIN public.course_offerings co ON co.offering_id = ls.offering_id
            JOIN public.subjects s ON s.subject_id = co.subject_id
            WHERE COALESCE(co.is_fixture, false) = false
              AND COALESCE(s.is_fixture, false) = false
              AND (
                  v_norm_course = ''
                  OR upper(regexp_replace(s.code, '[^A-Za-z0-9]', '', 'g')) LIKE '%' || v_norm_course || '%'
              )
            ORDER BY ls.session_date DESC, ls.scheduled_start DESC
            LIMIT 1;
        END IF;
    END IF;

    IF v_sess.session_id IS NULL THEN
        RETURN jsonb_build_object(
            'success', false,
            'error', 'NO_MATCHING_LIVE_SESSION',
            'target_date', v_target_date,
            'course_code', p_course_code
        );
    END IF;

    -- Use explicit check-in time if supplied; otherwise use NOW() only while lecture is actively running,
    -- and default retroactive / "time-travel" faculty marks to the lecture's scheduled_start time.
    IF p_checkin_time IS NOT NULL THEN
        v_effective_verified_at := ((v_sess.session_date::timestamp + p_checkin_time) AT TIME ZONE 'Asia/Kolkata');
    ELSIF NOW() BETWEEN v_sess.scheduled_start AND v_sess.scheduled_end THEN
        v_effective_verified_at := NOW();
    ELSE
        v_effective_verified_at := v_sess.scheduled_start;
    END IF;

    FOR v_stu IN
        SELECT st.student_id, st.usn
        FROM public.students st
        JOIN public.users u ON u.user_id = st.student_id
        WHERE upper(st.usn) = ANY(v_usns)
          AND u.is_active = true
          AND st.usn LIKE '4MN%'
        ORDER BY st.usn ASC
    LOOP
        INSERT INTO public.final_attendance_records (
            session_id, student_id, status, verification_method,
            captured_at, verified_at, finalized_at, finalized_by, sync_status, conflict_flag
        ) VALUES (
            v_sess.session_id,
            v_stu.student_id,
            p_status,
            'TEACHER_MANUAL_OVERRIDE'::verification_channel,
            CASE WHEN p_checkin_time IS NOT NULL THEN v_effective_verified_at ELSE NULL END,
            v_effective_verified_at,
            NOW(),
            v_caller_id,
            'SYNCED',
            false
        )
        ON CONFLICT (session_id, student_id) DO UPDATE SET
            status = EXCLUDED.status,
            verification_method = EXCLUDED.verification_method,
            captured_at = CASE
                WHEN p_checkin_time IS NOT NULL THEN v_effective_verified_at
                ELSE final_attendance_records.captured_at
            END,
            verified_at = EXCLUDED.verified_at,
            finalized_at = EXCLUDED.finalized_at,
            finalized_by = EXCLUDED.finalized_by,
            sync_status = 'SYNCED',
            conflict_flag = false;

        v_marked_usns := array_append(v_marked_usns, v_stu.usn);
    END LOOP;

    INSERT INTO public.audit_ledger (actor_id, action_type, target_entity, target_id, payload)
    VALUES (
        v_caller_id,
        'AGENT_FACULTY_ATTENDANCE_MARK',
        'final_attendance_records',
        v_sess.session_id,
        jsonb_build_object(
            'session_id', v_sess.session_id,
            'session_date', v_sess.session_date,
            'subject_code', v_sess.subject_code,
            'status', p_status,
            'marked_usns', v_marked_usns,
            'marked_count', COALESCE(array_length(v_marked_usns, 1), 0),
            'check_in_time_ist', to_char(v_effective_verified_at AT TIME ZONE 'Asia/Kolkata', 'HH12:MI AM'),
            'notes', COALESCE(p_notes, 'Marked via Hermes Faculty Assistant'),
            'role', v_caller.role
        )
    );

    RETURN jsonb_build_object(
        'success', true,
        'session_id', v_sess.session_id,
        'session_date', v_sess.session_date,
        'start_time', v_sess.start_time_ist,
        'check_in_time_ist', to_char(v_effective_verified_at AT TIME ZONE 'Asia/Kolkata', 'HH12:MI AM'),
        'verified_at_utc', v_effective_verified_at,
        'subject_code', v_sess.subject_code,
        'subject_name', v_sess.subject_name,
        'status', p_status,
        'marked_count', COALESCE(array_length(v_marked_usns, 1), 0),
        'marked_usns', v_marked_usns
    );
END;
$function$;

CREATE OR REPLACE FUNCTION public.faculty_mark_attendance(
    p_session_id uuid,
    p_student_id uuid,
    p_status public.attendance_status,
    p_notes text DEFAULT NULL::text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public', 'auth', 'pg_temp'
AS $function$
DECLARE
    v_caller_id uuid := auth.uid();
    v_caller RECORD;
    v_sess RECORD;
    v_effective_verified_at timestamptz;
BEGIN
    IF v_caller_id IS NULL THEN
        RAISE EXCEPTION 'Authentication required';
    END IF;

    SELECT user_id, email, role, is_active INTO v_caller
    FROM public.users
    WHERE user_id = v_caller_id;

    IF NOT FOUND OR NOT v_caller.is_active THEN
        RAISE EXCEPTION 'Unauthorized: inactive or missing user profile';
    END IF;

    SELECT ls.session_id, ls.scheduled_start, ls.scheduled_end, ls.actual_faculty_id, co.primary_faculty_id, co.is_fixture
    INTO v_sess
    FROM public.lecture_sessions ls
    JOIN public.course_offerings co ON co.offering_id = ls.offering_id
    WHERE ls.session_id = p_session_id;

    IF NOT FOUND OR COALESCE(v_sess.is_fixture, false) THEN
        RAISE EXCEPTION 'Live lecture session not found';
    END IF;

    IF v_caller.role NOT IN ('ADMIN'::public.user_role, 'SYSTEM'::public.user_role, 'FACULTY'::public.user_role) THEN
        RAISE EXCEPTION 'Unauthorized: Faculty or Admin access required';
    END IF;

    IF v_caller.role = 'FACULTY'::public.user_role
       AND lower(v_caller.email) <> 'demo-faculty@example.edu'
       AND v_sess.primary_faculty_id <> v_caller_id
       AND COALESCE(v_sess.actual_faculty_id, v_caller_id) <> v_caller_id THEN
        RAISE EXCEPTION 'Unauthorized: Faculty not assigned to this offering';
    END IF;

    IF NOW() BETWEEN v_sess.scheduled_start AND v_sess.scheduled_end THEN
        v_effective_verified_at := NOW();
    ELSE
        v_effective_verified_at := v_sess.scheduled_start;
    END IF;

    INSERT INTO public.final_attendance_records (
        session_id, student_id, status, verification_method,
        verified_at, finalized_by, sync_status, conflict_flag
    ) VALUES (
        p_session_id, p_student_id, p_status, 'TEACHER_MANUAL_OVERRIDE'::verification_channel,
        v_effective_verified_at, v_caller_id, 'SYNCED', false
    )
    ON CONFLICT (session_id, student_id) DO UPDATE SET
        status = EXCLUDED.status,
        verification_method = EXCLUDED.verification_method,
        verified_at = EXCLUDED.verified_at,
        finalized_by = EXCLUDED.finalized_by,
        sync_status = 'SYNCED',
        conflict_flag = false;

    INSERT INTO public.audit_ledger (actor_id, action_type, target_entity, target_id, payload)
    VALUES (
        v_caller_id,
        'FACULTY_DIRECT_ATTENDANCE_UPDATE',
        'final_attendance_records',
        p_session_id,
        jsonb_build_object(
            'session_id', p_session_id,
            'student_id', p_student_id,
            'new_status', p_status,
            'check_in_time_ist', to_char(v_effective_verified_at AT TIME ZONE 'Asia/Kolkata', 'HH12:MI AM'),
            'notes', COALESCE(p_notes, 'Updated via Faculty Portal'),
            'role', v_caller.role
        )
    );

    RETURN jsonb_build_object(
        'success', true,
        'session_id', p_session_id,
        'student_id', p_student_id,
        'status', p_status,
        'check_in_time_ist', to_char(v_effective_verified_at AT TIME ZONE 'Asia/Kolkata', 'HH12:MI AM')
    );
END;
$function$;

-- Fix the 30 Dec 2 Period 1 BAI515A PRESENT rows that were marked at 21:00 IST -> 08:30 AM IST (scheduled_start)
UPDATE public.final_attendance_records far
SET verified_at = ls.scheduled_start
FROM public.lecture_sessions ls
WHERE far.session_id = ls.session_id
  AND far.session_id = '74bada13-2a02-450d-90b2-8b8786c6ea2e'::uuid
  AND far.status = 'PRESENT'
  AND far.verification_method = 'TEACHER_MANUAL_OVERRIDE';
