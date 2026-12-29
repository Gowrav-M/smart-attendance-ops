-- Migration 019: Live Kiosk Session Provisioning RPC, Biometrics Directory Parity & Cohort Enrollment
-- Matches Cloud migration 20261127104426_enable_live_kiosk_sync_and_enroll_060.

CREATE TABLE IF NOT EXISTS public.student_biometrics (
    usn TEXT PRIMARY KEY,
    student_name TEXT NOT NULL,
    student_email TEXT,
    department TEXT DEFAULT 'CSE (AIML)',
    section TEXT DEFAULT '5A',
    semester INTEGER DEFAULT 5,
    enrolled_poses_count INTEGER NOT NULL DEFAULT 8,
    model_version TEXT DEFAULT 'OpenCV-SFace-2021dec',
    enrolled_by TEXT DEFAULT 'registrar@institution.edu.in',
    enrolled_at TIMESTAMPTZ DEFAULT now(),
    is_active BOOLEAN DEFAULT true
);

ALTER TABLE public.student_biometrics ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Allow public read access" ON public.student_biometrics;
CREATE POLICY "Allow public read access"
ON public.student_biometrics
FOR SELECT
USING (true);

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
