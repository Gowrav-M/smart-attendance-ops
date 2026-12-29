-- Migration: Schedule all 11 Section 5A subjects (Mini Project BAI586, Labs, Placement, MUSIC, NPTEL)
-- and enable biometric face recognition + kiosk session resolution across all subjects.

-- 1. Ensure all 8 missing Mon-Fri timetable slots exist in Room CS-502
INSERT INTO public.timetable_slots (
    slot_id, offering_id, classroom_id, day_of_week, start_time, end_time, is_active, target_batch
)
SELECT
    v.slot_id::uuid,
    v.offering_id::uuid,
    'cd494e1d-1648-45ca-9a22-bc16aac48ff5'::uuid,
    v.day_of_week,
    v.start_time::time,
    v.end_time::time,
    true,
    NULL
FROM (
    VALUES
        -- Monday Period 6 & Period 7
        ('51000001-0000-0000-0000-000000000001', '50000001-0000-0000-0000-000000000009', 1, '14:35:00', '15:30:00'),
        ('51000001-0000-0000-0000-000000000002', '50000001-0000-0000-0000-000000000010', 1, '15:30:00', '16:15:00'),
        -- Tuesday Period 4 (NPTEL) & Periods 5-7 (Data Visualization Lab)
        ('51000001-0000-0000-0000-000000000003', '50000001-0000-0000-0000-000000000011', 2, '12:00:00', '13:00:00'),
        ('51000001-0000-0000-0000-000000000004', '50000001-0000-0000-0000-000000000007', 2, '13:45:00', '16:15:00'),
        -- Wednesday Period 6 & Period 7
        ('51000001-0000-0000-0000-000000000005', '50000001-0000-0000-0000-000000000009', 3, '14:35:00', '15:30:00'),
        ('51000001-0000-0000-0000-000000000006', '50000001-0000-0000-0000-000000000010', 3, '15:30:00', '16:15:00'),
        -- Thursday Periods 5-7 (Data Visualization Lab)
        ('51000001-0000-0000-0000-000000000007', '50000001-0000-0000-0000-000000000007', 4, '13:45:00', '16:15:00'),
        -- Friday Periods 5-7 (Mini Project BAI586)
        ('51000001-0000-0000-0000-000000000008', '50000001-0000-0000-0000-000000000008', 5, '13:45:00', '16:15:00')
) AS v(slot_id, offering_id, day_of_week, start_time, end_time)
WHERE NOT EXISTS (
    SELECT 1 FROM public.timetable_slots ts
    WHERE ts.offering_id = v.offering_id::uuid
      AND ts.day_of_week = v.day_of_week
      AND ts.start_time = v.start_time::time
)
ON CONFLICT (slot_id) DO UPDATE SET
    is_active = true,
    end_time = EXCLUDED.end_time;

-- 2. Upgrade provision_kiosk_lecture_session to normalize Mini Project, Labs, Placement, MUSIC, and NPTEL aliases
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
    ELSIF v_subject_code IN ('MINIPROJECT', 'MP') THEN v_subject_code := 'BAI586';
    ELSIF v_subject_code IN ('DV', 'DVLAB', 'DATAVISUALIZATION', 'DATAVISUALIZATIONLAB') THEN v_subject_code := 'BAIL504';
    ELSIF v_subject_code IN ('PTT', 'PLACEMENT', 'PLACEMENTANDTRAINING', 'PLACEMENT&TRAINING') THEN v_subject_code := 'TRAIN501';
    ELSIF v_subject_code IN ('MUSIC') THEN v_subject_code := 'BPEK559';
    ELSIF v_subject_code IN ('NPTEL', 'NPTELVIDEOS') THEN v_subject_code := 'NPTEL501';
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
    LIMIT 1;

    IF NOT FOUND THEN
        SELECT ls.session_id, ls.status
        INTO v_session_id, v_session_status
        FROM public.lecture_sessions ls
        WHERE ls.offering_id = v_offering.offering_id
          AND ls.session_date = v_lecture_date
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

-- 3. Upgrade auto_mark_biometric_attendance so Hermes biometric roll-call works cleanly for BAI586 (Mini Project) and all 11 subjects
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
    v_caller_role public.user_role := 'FACULTY'::public.user_role;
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
        SELECT role INTO v_caller_role FROM public.users WHERE user_id = v_caller_id AND is_active = true;
        IF v_caller_role IS NULL OR v_caller_role NOT IN ('FACULTY'::public.user_role, 'ADMIN'::public.user_role, 'SYSTEM'::public.user_role) THEN
            RAISE EXCEPTION 'Unauthorized: Only Faculty or Admin can trigger classroom biometric roll-call';
        END IF;
        v_actor := v_caller_id;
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
              AND COALESCE(co.is_fixture, false) = false
              AND NOW() BETWEEN ls.scheduled_start AND ls.scheduled_end
            ORDER BY ls.scheduled_start DESC
            LIMIT 1;
        END IF;

        IF v_target_session_id IS NULL THEN
            SELECT ts.slot_id, ts.offering_id, ts.classroom_id, ts.start_time, ts.end_time, co.primary_faculty_id
            INTO v_slot
            FROM public.timetable_slots ts
            JOIN public.course_offerings co ON co.offering_id = ts.offering_id
            JOIN public.subjects s ON s.subject_id = co.subject_id
            WHERE ts.is_active = true AND co.is_active = true AND COALESCE(co.is_fixture, false) = false
              AND (v_subj_norm = '' OR upper(regexp_replace(s.code, '\s+', '', 'g')) = v_subj_norm)
            ORDER BY
                (ts.day_of_week = EXTRACT(ISODOW FROM v_today_ist)::int AND v_now_time BETWEEN ts.start_time AND ts.end_time) DESC,
                (ts.day_of_week = EXTRACT(ISODOW FROM v_today_ist)::int) DESC,
                ts.start_time DESC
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
                    'IN_PROGRESS'::session_status,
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
                        (v_today_ist::text || ' 13:45:00+05:30')::timestamptz,
                        (v_today_ist::text || ' 16:15:00+05:30')::timestamptz,
                        'IN_PROGRESS'::session_status,
                        v_offering.primary_faculty_id
                    )
                    RETURNING session_id INTO v_target_session_id;
                END IF;
            END IF;
        END IF;
    END IF;

    IF v_target_session_id IS NULL THEN
        RETURN jsonb_build_object('success', false, 'error', 'NO_SESSION_RESOLVED');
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
