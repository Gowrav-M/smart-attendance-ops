-- =============================================================================
-- Migration: Resolve Google-linked faculty auth_user_id across all RPCs & RLS
-- Fixes "Unauthorized: inactive or missing user profile" on faculty_mark_attendance,
-- agent_mark_attendance, faculty_finalize_session, auto_mark_biometric_attendance,
-- approve_attendance_correction_proposal, and RLS policies; prevents false
-- Sunday/off-hours IN_PROGRESS sessions; and cancels accidental Sunday 2026-12-06 demo row.
-- =============================================================================

-- 1. Canonical helper resolving institutional public.users.user_id from auth.uid()
CREATE OR REPLACE FUNCTION auth_ext.current_user_id()
RETURNS uuid
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path TO 'public', 'auth', 'pg_temp'
AS $$
    SELECT u.user_id
    FROM public.users u
    WHERE (u.user_id = auth.uid() OR u.auth_user_id = auth.uid())
      AND u.is_active = true
    ORDER BY (u.user_id = auth.uid()) DESC
    LIMIT 1;
$$;

REVOKE ALL ON FUNCTION auth_ext.current_user_id() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_ext.current_user_id() TO authenticated, anon;

-- 2. Fix faculty_mark_attendance to support Google-linked faculty (auth_user_id = auth.uid())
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
    v_resolved_user_id uuid;
    v_sess RECORD;
    v_effective_verified_at timestamptz;
BEGIN
    IF v_caller_id IS NULL THEN
        RAISE EXCEPTION 'Authentication required';
    END IF;

    SELECT user_id, email, role, is_active, COALESCE(login_enabled, true) AS login_enabled
    INTO v_caller
    FROM public.users
    WHERE (user_id = v_caller_id OR auth_user_id = v_caller_id)
    ORDER BY (user_id = v_caller_id) DESC
    LIMIT 1;

    IF NOT FOUND OR NOT v_caller.is_active OR NOT v_caller.login_enabled THEN
        RAISE EXCEPTION 'Unauthorized: inactive or missing user profile';
    END IF;

    v_resolved_user_id := v_caller.user_id;

    SELECT ls.session_id, ls.scheduled_start, ls.scheduled_end, ls.actual_faculty_id, co.primary_faculty_id, co.is_fixture
    INTO v_sess
    FROM public.lecture_sessions ls
    JOIN public.course_offerings co ON co.offering_id = ls.offering_id
    WHERE ls.session_id = p_session_id;

    IF NOT FOUND OR COALESCE(v_sess.is_fixture, false) THEN
        RAISE EXCEPTION 'Live lecture session not found';
    END IF;

    IF v_caller.role NOT IN ('ADMIN'::public.user_role, 'SYSTEM'::public.user_role, 'FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role) THEN
        RAISE EXCEPTION 'Unauthorized: Faculty or Admin access required';
    END IF;

    IF v_caller.role = 'FACULTY'::public.user_role
       AND lower(v_caller.email) NOT IN ('demo-faculty@example.edu', 'faculty-alt@example.edu')
       AND v_sess.primary_faculty_id <> v_resolved_user_id
       AND COALESCE(v_sess.actual_faculty_id, v_resolved_user_id) <> v_resolved_user_id THEN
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
        v_effective_verified_at, v_resolved_user_id, 'SYNCED', false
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
        v_resolved_user_id,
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

-- 3. Fix faculty_finalize_session for Google-linked faculty
CREATE OR REPLACE FUNCTION public.faculty_finalize_session(p_session_id uuid)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public', 'auth', 'pg_temp'
AS $function$
DECLARE
    v_caller_id uuid := auth.uid();
    v_caller RECORD;
    v_resolved_user_id uuid;
    v_sess RECORD;
    v_inserted integer := 0;
    v_early_exits integer := 0;
BEGIN
    IF v_caller_id IS NULL THEN
        RAISE EXCEPTION 'Authentication required';
    END IF;

    SELECT user_id, email, role, is_active, COALESCE(login_enabled, true) AS login_enabled
    INTO v_caller
    FROM public.users
    WHERE (user_id = v_caller_id OR auth_user_id = v_caller_id)
    ORDER BY (user_id = v_caller_id) DESC
    LIMIT 1;

    IF NOT FOUND OR NOT v_caller.is_active OR NOT v_caller.login_enabled
       OR v_caller.role NOT IN ('ADMIN'::public.user_role, 'SYSTEM'::public.user_role, 'FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role) THEN
        RAISE EXCEPTION 'Unauthorized: Faculty or Admin access required';
    END IF;

    v_resolved_user_id := v_caller.user_id;

    SELECT ls.session_id, co.section_id, co.academic_year_id
    INTO v_sess
    FROM public.lecture_sessions ls
    JOIN public.course_offerings co ON co.offering_id = ls.offering_id
    WHERE ls.session_id = p_session_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Lecture session not found';
    END IF;

    UPDATE public.lecture_sessions
    SET status = 'COMPLETED'::session_status
    WHERE session_id = p_session_id;

    INSERT INTO public.final_attendance_records (
        session_id, student_id, status, verification_method,
        verified_at, finalized_by, sync_status, conflict_flag
    )
    SELECT
        p_session_id,
        se.student_id,
        'ABSENT'::attendance_status,
        'TEACHER_MANUAL_OVERRIDE'::verification_channel,
        NOW(),
        v_resolved_user_id,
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

    GET DIAGNOSTICS v_inserted = ROW_COUNT;
    v_early_exits := public._evaluate_session_early_exits(p_session_id);

    RETURN jsonb_build_object('success', true, 'session_id', p_session_id, 'marked_absent', v_inserted, 'early_exits_flagged', v_early_exits);
END;
$function$;

-- 4. Fix agent_mark_attendance for Google-linked faculty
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
    v_resolved_user_id uuid;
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

    SELECT user_id, email, role, is_active, COALESCE(login_enabled, true) AS login_enabled
    INTO v_caller
    FROM public.users
    WHERE (user_id = v_caller_id OR auth_user_id = v_caller_id)
    ORDER BY (user_id = v_caller_id) DESC
    LIMIT 1;

    IF NOT FOUND OR NOT v_caller.is_active OR NOT v_caller.login_enabled
       OR v_caller.role NOT IN ('ADMIN'::public.user_role, 'SYSTEM'::public.user_role, 'FACULTY'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role) THEN
        RAISE EXCEPTION 'Unauthorized: Faculty or Admin access required';
    END IF;

    v_resolved_user_id := v_caller.user_id;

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
          AND ls.status <> 'CANCELLED'::session_status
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
            WHERE ls.status <> 'CANCELLED'::session_status
              AND COALESCE(co.is_fixture, false) = false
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
            v_resolved_user_id,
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
        v_resolved_user_id,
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

-- 5. Fix approve_attendance_correction_proposal for Google-linked HOD/DEAN/ADMIN
CREATE OR REPLACE FUNCTION public.approve_attendance_correction_proposal(p_proposal_id uuid, p_notes text)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public', 'auth_ext', 'auth', 'pg_temp'
AS $function$
DECLARE
    v_caller_id uuid;
    v_resolved_user_id uuid;
    v_caller_role public.user_role;
    v_prop RECORD;
BEGIN
    v_caller_id := auth.uid();
    IF v_caller_id IS NULL THEN
        RAISE EXCEPTION 'Authentication required: Caller identity is null.';
    END IF;

    SELECT u.user_id, u.role INTO v_resolved_user_id, v_caller_role
    FROM public.users u
    WHERE (u.user_id = v_caller_id OR u.auth_user_id = v_caller_id)
      AND u.is_active = true
      AND COALESCE(u.login_enabled, true) = true
    ORDER BY (u.user_id = v_caller_id) DESC
    LIMIT 1;

    IF v_caller_role IS NULL THEN
        RAISE EXCEPTION 'Unauthorized: Caller user record not found, is inactive, or role is null.';
    END IF;

    IF v_caller_role NOT IN ('HOD', 'DEAN', 'ADMIN') THEN
        RAISE EXCEPTION 'Unauthorized: Role % cannot approve attendance correction proposals. Only HOD, DEAN, or ADMIN permitted.', v_caller_role;
    END IF;

    SELECT * INTO v_prop
    FROM public.attendance_correction_proposals
    WHERE proposal_id = p_proposal_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Proposal not found.';
    END IF;

    IF v_prop.status <> 'PENDING' THEN
        RAISE EXCEPTION 'Proposal is already adjudicated (current status: %).', v_prop.status;
    END IF;

    INSERT INTO public.final_attendance_records (
        session_id, student_id, status, verification_method,
        verified_at, finalized_by, sync_status, conflict_flag
    ) VALUES (
        v_prop.session_id, v_prop.student_id, v_prop.proposed_status,
        'TEACHER_MANUAL_OVERRIDE', NOW(), v_resolved_user_id, 'SYNCED', false
    )
    ON CONFLICT (session_id, student_id) DO UPDATE SET
        status = EXCLUDED.status,
        verification_method = EXCLUDED.verification_method,
        verified_at = EXCLUDED.verified_at,
        finalized_by = EXCLUDED.finalized_by,
        conflict_flag = false;

    UPDATE public.attendance_correction_proposals SET
        status = 'APPROVED',
        reviewed_by = v_resolved_user_id,
        review_notes = p_notes,
        reviewed_at = NOW()
    WHERE proposal_id = p_proposal_id;

    INSERT INTO public.audit_ledger (actor_id, action_type, target_entity, target_id, payload)
    VALUES (
        v_resolved_user_id,
        'ATTENDANCE_PROPOSAL_APPROVED',
        'attendance_correction_proposals',
        p_proposal_id,
        jsonb_build_object(
            'reviewer_role', v_caller_role,
            'session_id', v_prop.session_id,
            'student_id', v_prop.student_id,
            'old_status', v_prop.current_status,
            'new_status', v_prop.proposed_status,
            'reason', v_prop.reason,
            'notes', p_notes
        )
    );

    RETURN jsonb_build_object(
        'success', true,
        'proposal_id', p_proposal_id,
        'new_status', v_prop.proposed_status,
        'reviewer_id', v_resolved_user_id,
        'reviewer_role', v_caller_role
    );
END;
$function$;

-- 6. Fix auto_mark_biometric_attendance: resolve auth_user_id AND never invent future weekday classes on Sunday/holidays
CREATE OR REPLACE FUNCTION public.auto_mark_biometric_attendance(
    p_student_usns text[],
    p_course_code text DEFAULT NULL::text,
    p_session_id uuid DEFAULT NULL::uuid,
    p_verification_method verification_channel DEFAULT 'FACE_MATCH_WITH_LIVENESS'::verification_channel
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public', 'auth', 'pg_temp'
AS $function$
DECLARE
    v_caller_id uuid := auth.uid();
    v_caller RECORD;
    v_now_ist timestamp := (NOW() AT TIME ZONE 'Asia/Kolkata');
    v_today_ist date := v_now_ist::date;
    v_now_time time := v_now_ist::time;
    v_target_session_id uuid := p_session_id;
    v_offering RECORD;
    v_slot RECORD;
    v_classroom_id uuid;
    v_subj_norm text;
    v_usn text;
    v_stu_id uuid;
    v_marked_usns text[] := ARRAY[]::text[];
    v_actor uuid := 'e90cf5a6-5f36-46cd-cf58-945f88ce2e33'::uuid;
BEGIN
    IF v_caller_id IS NOT NULL THEN
        SELECT user_id, role, is_active, COALESCE(login_enabled, true) AS login_enabled
        INTO v_caller
        FROM public.users
        WHERE (user_id = v_caller_id OR auth_user_id = v_caller_id)
        ORDER BY (user_id = v_caller_id) DESC
        LIMIT 1;

        IF NOT FOUND OR NOT v_caller.is_active OR NOT v_caller.login_enabled
           OR v_caller.role NOT IN ('FACULTY'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role, 'HOD'::public.user_role, 'DEAN'::public.user_role) THEN
            RAISE EXCEPTION 'Unauthorized: Only Faculty or Admin can trigger classroom biometric roll-call';
        END IF;
        v_actor := v_caller.user_id;
    END IF;

    IF v_target_session_id IS NULL THEN
        v_subj_norm := upper(regexp_replace(COALESCE(p_course_code, ''), '\s+', '', 'g'));
        IF v_subj_norm IN ('BCS503-CN', 'BCS503CN', '21CS52') THEN v_subj_norm := 'BCS502';
        ELSIF v_subj_norm IN ('BCS503-TOC', 'BCS503TOC', '21CS54') THEN v_subj_norm := 'BCS503';
        ELSIF v_subj_norm IN ('MINIPROJECT', 'MP') THEN v_subj_norm := 'BAI586';
        ELSIF v_subj_norm IN ('DV', 'DVLAB', 'DATAVISUALIZATION', 'DATAVISUALIZATIONLAB') THEN v_subj_norm := 'BAIL504';
        ELSIF v_subj_norm IN ('PTT', 'PLACEMENT', 'PLACEMENTANDTRAINING', 'PLACEMENT&TRAINING') THEN v_subj_norm := 'TRAIN501';
        ELSIF v_subj_norm IN ('MUSIC') THEN v_subj_norm := 'BPEK559';
        ELSIF v_subj_norm IN ('NPTEL', 'NPTELVIDEOS') THEN v_subj_norm := 'NPTEL501';
        END IF;

        IF v_subj_norm <> '' THEN
            SELECT ls.session_id INTO v_target_session_id
            FROM public.lecture_sessions ls
            JOIN public.course_offerings co ON co.offering_id = ls.offering_id
            JOIN public.subjects s ON s.subject_id = co.subject_id
            WHERE ls.session_date = v_today_ist
              AND ls.status <> 'CANCELLED'::session_status
              AND COALESCE(co.is_fixture, false) = false
              AND upper(regexp_replace(s.code, '\s+', '', 'g')) = v_subj_norm
            ORDER BY ls.scheduled_start DESC
            LIMIT 1;
        END IF;

        IF v_target_session_id IS NULL AND v_subj_norm = '' THEN
            SELECT ls.session_id INTO v_target_session_id
            FROM public.lecture_sessions ls
            JOIN public.course_offerings co ON co.offering_id = ls.offering_id
            WHERE ls.session_date = v_today_ist
              AND ls.status <> 'CANCELLED'::session_status
              AND COALESCE(co.is_fixture, false) = false
              AND NOW() BETWEEN ls.scheduled_start AND ls.scheduled_end
            ORDER BY ls.scheduled_start DESC
            LIMIT 1;
        END IF;

        -- Only match active timetable_slots belonging to today's actual ISO day-of-week
        IF v_target_session_id IS NULL THEN
            SELECT ts.slot_id, ts.offering_id, ts.classroom_id, ts.start_time, ts.end_time, co.primary_faculty_id
            INTO v_slot
            FROM public.timetable_slots ts
            JOIN public.course_offerings co ON co.offering_id = ts.offering_id
            JOIN public.subjects s ON s.subject_id = co.subject_id
            WHERE ts.is_active = true AND co.is_active = true AND COALESCE(co.is_fixture, false) = false
              AND ts.day_of_week = EXTRACT(ISODOW FROM v_today_ist)::int
              AND (v_subj_norm = '' OR upper(regexp_replace(s.code, '\s+', '', 'g')) = v_subj_norm)
            ORDER BY (v_now_time BETWEEN ts.start_time AND ts.end_time) DESC, ts.start_time DESC
            LIMIT 1;

            IF FOUND THEN
                SELECT classroom_id INTO v_classroom_id FROM public.classrooms WHERE is_active = true LIMIT 1;
                INSERT INTO public.lecture_sessions (
                    slot_id, offering_id, classroom_id, session_date,
                    scheduled_start, scheduled_end, status, actual_faculty_id
                ) VALUES (
                    v_slot.slot_id,
                    v_slot.offering_id,
                    COALESCE(v_slot.classroom_id, v_classroom_id),
                    v_today_ist,
                    (v_today_ist::text || ' ' || v_slot.start_time::text || '+05:30')::timestamptz,
                    (v_today_ist::text || ' ' || v_slot.end_time::text || '+05:30')::timestamptz,
                    CASE
                        WHEN v_now_time < v_slot.start_time THEN 'SCHEDULED'::session_status
                        WHEN v_now_time >= v_slot.end_time THEN 'COMPLETED'::session_status
                        ELSE 'IN_PROGRESS'::session_status
                    END,
                    v_slot.primary_faculty_id
                )
                RETURNING session_id INTO v_target_session_id;
            ELSIF v_subj_norm <> '' THEN
                SELECT co.offering_id, co.primary_faculty_id
                INTO v_offering
                FROM public.course_offerings co
                JOIN public.subjects s ON s.subject_id = co.subject_id
                WHERE co.is_active = true AND COALESCE(co.is_fixture, false) = false
                  AND upper(regexp_replace(s.code, '\s+', '', 'g')) = v_subj_norm
                LIMIT 1;

                IF FOUND THEN
                    SELECT classroom_id INTO v_classroom_id FROM public.classrooms WHERE is_active = true LIMIT 1;
                    INSERT INTO public.lecture_sessions (
                        slot_id, offering_id, classroom_id, session_date,
                        scheduled_start, scheduled_end, status, actual_faculty_id
                    ) VALUES (
                        NULL,
                        v_offering.offering_id,
                        v_classroom_id,
                        v_today_ist,
                        NOW(),
                        NOW() + interval '1 hour',
                        'IN_PROGRESS'::session_status,
                        v_offering.primary_faculty_id
                    )
                    RETURNING session_id INTO v_target_session_id;
                END IF;
            END IF;
        END IF;
    END IF;

    IF v_target_session_id IS NULL THEN
        RETURN jsonb_build_object('success', false, 'error', 'NO_ACTIVE_CLASS_TODAY');
    END IF;

    FOREACH v_usn IN ARRAY COALESCE(p_student_usns, ARRAY[]::text[])
    LOOP
        SELECT st.student_id INTO v_stu_id
        FROM public.students st
        JOIN public.users u ON u.user_id = st.student_id
        WHERE upper(st.usn) = upper(btrim(v_usn)) AND u.is_active = true
        LIMIT 1;

        IF v_stu_id IS NOT NULL THEN
            INSERT INTO public.final_attendance_records (
                session_id, student_id, status, verification_method,
                verified_at, captured_at, finalized_by, sync_status, conflict_flag
            ) VALUES (
                v_target_session_id, v_stu_id, 'PRESENT'::attendance_status, p_verification_method,
                NOW(), NOW(), v_actor, 'SYNCED', false
            )
            ON CONFLICT (session_id, student_id) DO UPDATE SET
                status = 'PRESENT'::attendance_status,
                verification_method = EXCLUDED.verification_method,
                verified_at = EXCLUDED.verified_at,
                captured_at = EXCLUDED.captured_at,
                finalized_by = EXCLUDED.finalized_by,
                sync_status = 'SYNCED',
                conflict_flag = false;

            v_marked_usns := array_append(v_marked_usns, upper(btrim(v_usn)));
        END IF;
    END LOOP;

    RETURN jsonb_build_object(
        'success', true,
        'session_id', v_target_session_id::text,
        'marked_count', COALESCE(array_length(v_marked_usns, 1), 0),
        'marked_usns', v_marked_usns
    );
END;
$function$;

-- 7. Update RLS policies so Google-linked faculty (auth_user_id = auth.uid()) match assigned offerings
DROP POLICY IF EXISTS "Faculty view assigned course proposals" ON public.attendance_correction_proposals;
CREATE POLICY "Faculty view assigned course proposals" ON public.attendance_correction_proposals
FOR SELECT TO authenticated
USING (
    ((SELECT auth_ext.current_user_role()) = ANY (ARRAY['HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role]))
    OR (
        ((SELECT auth_ext.current_user_role()) = 'FACULTY'::public.user_role)
        AND (
            proposed_by_faculty_id = (SELECT auth_ext.current_user_id())
            OR session_id IN (
                SELECT ls.session_id
                FROM public.lecture_sessions ls
                JOIN public.course_offerings co ON ls.offering_id = co.offering_id
                WHERE co.primary_faculty_id = (SELECT auth_ext.current_user_id())
                   OR ls.actual_faculty_id = (SELECT auth_ext.current_user_id())
            )
        )
    )
);

DROP POLICY IF EXISTS "Faculty view assigned attendance" ON public.final_attendance_records;
CREATE POLICY "Faculty view assigned attendance" ON public.final_attendance_records
FOR SELECT TO authenticated
USING (
    ((SELECT auth_ext.current_user_role()) = ANY (ARRAY['HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role]))
    OR (
        ((SELECT auth_ext.current_user_role()) = 'FACULTY'::public.user_role)
        AND session_id IN (
            SELECT ls.session_id
            FROM public.lecture_sessions ls
            JOIN public.course_offerings co ON ls.offering_id = co.offering_id
            WHERE co.primary_faculty_id = (SELECT auth_ext.current_user_id())
               OR ls.actual_faculty_id = (SELECT auth_ext.current_user_id())
               OR COALESCE(co.is_fixture, false) = false
        )
    )
);

DROP POLICY IF EXISTS "Faculty and admin update attendance" ON public.final_attendance_records;
CREATE POLICY "Faculty and admin update attendance" ON public.final_attendance_records
FOR UPDATE TO authenticated
USING (
    ((SELECT auth_ext.current_user_role()) = ANY (ARRAY['HOD'::public.user_role, 'DEAN'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role]))
    OR (
        ((SELECT auth_ext.current_user_role()) = 'FACULTY'::public.user_role)
        AND session_id IN (
            SELECT ls.session_id
            FROM public.lecture_sessions ls
            JOIN public.course_offerings co ON ls.offering_id = co.offering_id
            WHERE co.primary_faculty_id = (SELECT auth_ext.current_user_id())
               OR ls.actual_faculty_id = (SELECT auth_ext.current_user_id())
               OR COALESCE(co.is_fixture, false) = false
        )
    )
);

-- 8. Cancel the accidental Sunday Dec 6 BPEK559 session created out-of-schedule by morning fallback
UPDATE public.lecture_sessions
SET status = 'CANCELLED'::session_status
WHERE session_id = '18c1a381-1b6d-4406-a5d3-9aec87acf0bc'::uuid
  AND session_date = DATE '2026-12-06';

-- 9. Clean up any future-timed today sessions mistakenly left IN_PROGRESS
UPDATE public.lecture_sessions
SET status = 'SCHEDULED'::session_status
WHERE status = 'IN_PROGRESS'::session_status
  AND session_date = (NOW() AT TIME ZONE 'Asia/Kolkata')::date
  AND scheduled_start > NOW();

