-- Dynamic dated lecture sessions support:
-- 1) Keep weekday (Mon-Fri) recurring timetable generation in sync_and_finalize_live_sessions,
--    but do NOT re-create a recurring slot when a manual/replacement session overlaps that window
--    or when the slot was intentionally superseded on that date.
-- 2) Automatically promote SCHEDULED manual/weekend classes to IN_PROGRESS during their window
--    and finalize COMPLETED classes regardless of day-of-week.
-- 3) Ensure provision_kiosk_lecture_session ignores CANCELLED sessions when resolving active rows.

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
            CONTINUE WHEN EXTRACT(ISODOW FROM v_day)::int NOT BETWEEN 1 AND 5;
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

                -- Skip if this timetable slot is already present (non-cancelled), OR if an overlapping
                -- manual/substituted non-cancelled session exists in the same classroom, OR if this slot
                -- was explicitly superseded/replaced on v_day.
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
                )
                AND NOT EXISTS (
                    SELECT 1 FROM public.lecture_sessions ls_old
                    JOIN public.lecture_sessions ls_rep ON ls_rep.makeup_for_session_id = ls_old.session_id
                    WHERE ls_old.slot_id = v_slot.slot_id
                      AND ls_old.session_date = v_day
                      AND ls_rep.status <> 'CANCELLED'::session_status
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

    -- Activate scheduled ad-hoc / weekend / upcoming classes once their start time arrives
    UPDATE public.lecture_sessions ls
    SET status = 'IN_PROGRESS'::session_status
    WHERE ls.status = 'SCHEDULED'::session_status
      AND ls.session_date = v_today_ist
      AND ls.scheduled_start <= NOW()
      AND ls.scheduled_end > NOW();
    GET DIAGNOSTICS v_activated_sessions = ROW_COUNT;

    -- Finalize ended sessions (including manual weekend/extra classes) and default unmarked enrolled students to ABSENT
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

CREATE OR REPLACE FUNCTION public.provision_kiosk_lecture_session(
    p_device_uuid text,
    p_timestamp_raw text,
    p_nonce text,
    p_signature text,
    p_client_event_id text,
    p_session_id uuid,
    p_student_usn text,
    p_status attendance_status,
    p_verification_method verification_channel,
    p_payload_raw text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public', 'extensions', 'auth_ext', 'vault', 'pg_temp'
AS $function$
DECLARE
    v_device RECORD;
    v_device_secret TEXT;
    v_expected_sig VARCHAR(64);
    v_canonical_msg TEXT;
    v_timestamp_parsed TIMESTAMPTZ;
    v_payload JSONB;
    v_lecture_date DATE;
    v_subject_code TEXT;
    v_start_str TEXT;
    v_end_str TEXT;
    v_sched_start TIMESTAMPTZ;
    v_sched_end TIMESTAMPTZ;
    v_offering RECORD;
    v_slot_id UUID;
    v_classroom_id UUID;
    v_session_id UUID;
    v_session_status session_status;
BEGIN
    SELECT * INTO v_device FROM public.device_registrations WHERE hardware_uuid = p_device_uuid;
    IF NOT FOUND OR v_device.status <> 'ACTIVE' THEN
        RETURN jsonb_build_object('success', false, 'error', 'DEVICE_UNREGISTERED_OR_INACTIVE');
    END IF;

    SELECT decrypted_secret INTO v_device_secret
    FROM vault.decrypted_secrets
    WHERE name = 'device_secret:' || p_device_uuid;
    IF v_device_secret IS NULL THEN
        RETURN jsonb_build_object('success', false, 'error', 'DEVICE_SECRET_NOT_PROVISIONED_IN_VAULT');
    END IF;

    v_canonical_msg := 'v1' || E'\n' ||
        octet_length(convert_to(p_device_uuid, 'UTF8')) || ':' || p_device_uuid || E'\n' ||
        octet_length(convert_to(p_timestamp_raw, 'UTF8')) || ':' || p_timestamp_raw || E'\n' ||
        octet_length(convert_to(p_nonce, 'UTF8')) || ':' || p_nonce || E'\n' ||
        octet_length(convert_to(p_client_event_id, 'UTF8')) || ':' || p_client_event_id || E'\n' ||
        octet_length(convert_to(lower(p_session_id::text), 'UTF8')) || ':' || lower(p_session_id::text) || E'\n' ||
        octet_length(convert_to(p_student_usn, 'UTF8')) || ':' || p_student_usn || E'\n' ||
        octet_length(convert_to(p_status::text, 'UTF8')) || ':' || p_status::text || E'\n' ||
        octet_length(convert_to(p_verification_method::text, 'UTF8')) || ':' || p_verification_method::text || E'\n' ||
        octet_length(convert_to(p_payload_raw, 'UTF8')) || ':' || p_payload_raw;

    v_expected_sig := lower(encode(extensions.hmac(
        convert_to(v_canonical_msg, 'UTF8'),
        convert_to(v_device_secret, 'UTF8'),
        'sha256'
    ), 'hex'));

    IF NOT auth_ext.constant_time_compare_hex64(p_signature, v_expected_sig) THEN
        RETURN jsonb_build_object('success', false, 'error', 'INVALID_HMAC_SIGNATURE');
    END IF;

    v_timestamp_parsed := p_timestamp_raw::timestamptz;
    IF abs(EXTRACT(EPOCH FROM (NOW() - v_timestamp_parsed))) > 300 THEN
        RETURN jsonb_build_object('success', false, 'error', 'TIMESTAMP_OUT_OF_WINDOW');
    END IF;

    INSERT INTO public.ingested_nonces (device_hardware_uuid, nonce, consumed_at)
    VALUES (p_device_uuid, p_nonce, NOW());

    v_payload := p_payload_raw::jsonb;
    v_lecture_date := COALESCE((v_payload->>'lecture_date')::date, (NOW() AT TIME ZONE 'Asia/Kolkata')::date);
    v_subject_code := upper(regexp_replace(COALESCE(v_payload->>'subject_code', 'BCS502'), '\s+', '', 'g'));
    IF v_subject_code IN ('BCS503-CN', '21CS52', '') THEN v_subject_code := 'BCS502';
    ELSIF v_subject_code IN ('BCS503-TOC', '21CS54') THEN v_subject_code := 'BCS503';
    END IF;

    v_start_str := COALESCE(NULLIF(v_payload->>'start_time', ''), '09:00:00');
    v_end_str := COALESCE(NULLIF(v_payload->>'end_time', ''), '10:00:00');
    v_sched_start := (v_lecture_date::text || ' ' || v_start_str || '+05:30')::timestamptz;
    v_sched_end := (v_lecture_date::text || ' ' || v_end_str || '+05:30')::timestamptz;
    IF v_sched_end <= v_sched_start THEN
        v_sched_end := v_sched_start + interval '1 hour';
    END IF;

    SELECT co.offering_id, co.primary_faculty_id
    INTO v_offering
    FROM public.course_offerings co
    JOIN public.subjects s ON s.subject_id = co.subject_id
    WHERE co.is_active = true AND co.is_fixture = false
      AND upper(regexp_replace(s.code, '\s+', '', 'g')) = v_subject_code
    LIMIT 1;

    IF NOT FOUND THEN
        SELECT co.offering_id, co.primary_faculty_id
        INTO v_offering
        FROM public.course_offerings co
        JOIN public.subjects s ON s.subject_id = co.subject_id
        WHERE co.is_active = true AND co.is_fixture = false AND upper(s.code) = 'BCS502'
        LIMIT 1;
    END IF;

    SELECT ls.session_id, ls.status
    INTO v_session_id, v_session_status
    FROM public.lecture_sessions ls
    WHERE ls.offering_id = v_offering.offering_id
      AND ls.session_date = v_lecture_date
      AND ls.scheduled_start = v_sched_start
      AND ls.status <> 'CANCELLED'::session_status
    LIMIT 1;

    IF NOT FOUND THEN
        SELECT ls.session_id, ls.status
        INTO v_session_id, v_session_status
        FROM public.lecture_sessions ls
        WHERE ls.offering_id = v_offering.offering_id
          AND ls.session_date = v_lecture_date
          AND ls.status <> 'CANCELLED'::session_status
        ORDER BY ls.scheduled_start DESC
        LIMIT 1;
    END IF;

    IF v_session_id IS NOT NULL THEN
        IF v_session_status = 'SCHEDULED'::session_status THEN
            UPDATE public.lecture_sessions
            SET status = 'IN_PROGRESS'::session_status
            WHERE session_id = v_session_id;
        END IF;
        RETURN jsonb_build_object('success', true, 'session_id', v_session_id::text, 'created', false);
    END IF;

    SELECT ts.slot_id INTO v_slot_id
    FROM public.timetable_slots ts
    WHERE ts.offering_id = v_offering.offering_id
      AND ts.day_of_week = EXTRACT(ISODOW FROM v_lecture_date)::int
    ORDER BY ts.start_time ASC
    LIMIT 1;

    SELECT COALESCE(v_device.registered_classroom_id, c.classroom_id)
    INTO v_classroom_id
    FROM public.classrooms c
    WHERE c.is_active = true
    LIMIT 1;

    INSERT INTO public.lecture_sessions (
        slot_id, offering_id, classroom_id, session_date,
        scheduled_start, scheduled_end, status, actual_faculty_id
    ) VALUES (
        v_slot_id, v_offering.offering_id, v_classroom_id, v_lecture_date,
        v_sched_start, v_sched_end, 'IN_PROGRESS'::session_status, v_offering.primary_faculty_id
    )
    RETURNING session_id INTO v_session_id;

    RETURN jsonb_build_object('success', true, 'session_id', v_session_id::text, 'created', true);
END;
$function$;
