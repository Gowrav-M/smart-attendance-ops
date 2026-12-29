-- Migration: Auto-provision all 64 verified Section 5A cohort students on Google OAuth sign-in
-- + Backfill Student 21 (4MN24CI022 / student022@example.edu) user, enrollment, and student_biometrics.

CREATE OR REPLACE FUNCTION public.lookup_section_5a_cohort_student(p_email text)
RETURNS TABLE(usn text, full_name text)
LANGUAGE sql
IMMUTABLE
SET search_path = public, pg_temp
AS $$
    WITH cohort(usn, full_name) AS (
        VALUES
            ('4MN23CI042', 'Student 01'),
            ('4MN24CI001', 'Student 02'),
            ('4MN24CI002', 'Student 03'),
            ('4MN24CI003', 'Student 04'),
            ('4MN24CI004', 'Student 05'),
            ('4MN24CI005', 'Student 06'),
            ('4MN24CI006', 'Student 07'),
            ('4MN24CI007', 'Student 08'),
            ('4MN24CI008', 'Student 09'),
            ('4MN24CI009', 'Student 10'),
            ('4MN24CI011', 'Student 11'),
            ('4MN24CI012', 'Student 12'),
            ('4MN24CI013', 'Student 13'),
            ('4MN24CI014', 'GOWRAV M'),
            ('4MN24CI015', 'Student 14'),
            ('4MN24CI016', 'Student 15'),
            ('4MN24CI017', 'Student 16'),
            ('4MN24CI018', 'Student 17'),
            ('4MN24CI019', 'Student 18'),
            ('4MN24CI020', 'Student 19'),
            ('4MN24CI021', 'Student 20'),
            ('4MN24CI022', 'Student 21'),
            ('4MN24CI023', 'Student 22'),
            ('4MN24CI024', 'Student 23'),
            ('4MN24CI025', 'Student 24'),
            ('4MN24CI026', 'Student 25'),
            ('4MN24CI027', 'Student 26'),
            ('4MN24CI028', 'Student 27'),
            ('4MN24CI029', 'Student 28'),
            ('4MN24CI030', 'Student 29'),
            ('4MN24CI031', 'Student 30'),
            ('4MN24CI032', 'Student 31'),
            ('4MN24CI033', 'Student 32'),
            ('4MN24CI034', 'Student 33'),
            ('4MN24CI036', 'Student 34'),
            ('4MN24CI037', 'Student 35'),
            ('4MN24CI038', 'Student 36'),
            ('4MN24CI039', 'Student 37'),
            ('4MN24CI040', 'Student 38'),
            ('4MN24CI041', 'Student 39'),
            ('4MN24CI042', 'Student 40'),
            ('4MN24CI043', 'Student 41'),
            ('4MN24CI044', 'Student 42'),
            ('4MN24CI045', 'Student 43'),
            ('4MN24CI046', 'Student 44'),
            ('4MN24CI047', 'Student 45'),
            ('4MN24CI048', 'Student 46'),
            ('4MN24CI049', 'Student 47'),
            ('4MN24CI050', 'Student 48'),
            ('4MN24CI051', 'Student 49'),
            ('4MN24CI052', 'Student 50'),
            ('4MN24CI053', 'Student 51'),
            ('4MN24CI054', 'Student 52'),
            ('4MN24CI055', 'Student 53'),
            ('4MN24CI056', 'Student 54'),
            ('4MN24CI057', 'Student 55'),
            ('4MN24CI058', 'Student 56'),
            ('4MN24CI059', 'Student 57'),
            ('4MN24CI060', 'Student 58'),
            ('4MN24CI061', 'Student 59'),
            ('4MN25CI400', 'Student 60'),
            ('4MN25CI401', 'Student 61'),
            ('4MN25CI404', 'Student 62'),
            ('4MN25CI405', 'Student 63')
    )
    SELECT c.usn, c.full_name
    FROM cohort c
    WHERE lower(btrim(COALESCE(p_email, ''))) = lower(c.usn) || '@gmail.com';
$$;

CREATE OR REPLACE FUNCTION public._provision_cohort_student_account(
    p_user_id uuid,
    p_email text,
    p_raw_full_name text DEFAULT NULL
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
DECLARE
    v_roster RECORD;
    v_existing_user RECORD;
    v_clean_email text := lower(btrim(COALESCE(p_email, '')));
    v_dept_id uuid;
    v_year_id uuid;
    v_section_id uuid;
BEGIN
    SELECT * INTO v_roster FROM public.lookup_section_5a_cohort_student(v_clean_email);
    IF NOT FOUND THEN
        RETURN jsonb_build_object('provisioned', false, 'reason', 'NOT_IN_VERIFIED_COHORT');
    END IF;

    SELECT * INTO v_existing_user FROM public.users WHERE user_id = p_user_id;
    IF FOUND THEN
        IF v_existing_user.role = 'STUDENT'::public.user_role THEN
            UPDATE public.users
            SET is_active = true,
                full_name = CASE
                    WHEN full_name IS NULL
                      OR btrim(full_name) = ''
                      OR upper(btrim(full_name)) = upper(v_roster.usn)
                    THEN v_roster.full_name
                    ELSE full_name
                END
            WHERE user_id = p_user_id;
        END IF;
    ELSE
        IF NOT EXISTS (SELECT 1 FROM public.users WHERE lower(email) = v_clean_email) THEN
            INSERT INTO public.users (user_id, email, full_name, role, is_active)
            VALUES (
                p_user_id,
                v_clean_email,
                COALESCE(
                    NULLIF(CASE WHEN upper(btrim(COALESCE(p_raw_full_name, ''))) = upper(v_roster.usn) THEN '' ELSE btrim(COALESCE(p_raw_full_name, '')) END, ''),
                    v_roster.full_name
                ),
                'STUDENT'::public.user_role,
                true
            )
            ON CONFLICT (user_id) DO NOTHING;
        END IF;
    END IF;

    SELECT department_id INTO v_dept_id
    FROM public.departments
    WHERE department_id = 'd75131c5-78e1-4091-aaff-2b8521b9d19f'
       OR code = 'CSE'
    ORDER BY (department_id = 'd75131c5-78e1-4091-aaff-2b8521b9d19f') DESC
    LIMIT 1;

    SELECT academic_year_id INTO v_year_id
    FROM public.academic_years
    WHERE academic_year_id = '8915df7f-b637-440c-a549-2267d1703623'
       OR is_current = true
    ORDER BY (academic_year_id = '8915df7f-b637-440c-a549-2267d1703623') DESC
    LIMIT 1;

    SELECT section_id INTO v_section_id
    FROM public.class_sections
    WHERE section_id = '432b2310-a3bd-42e0-bb85-d84631ba952b'
       OR (name = '5A' AND semester = 5)
    ORDER BY (section_id = '432b2310-a3bd-42e0-bb85-d84631ba952b') DESC
    LIMIT 1;

    IF v_dept_id IS NOT NULL
       AND EXISTS (SELECT 1 FROM public.users WHERE user_id = p_user_id)
       AND NOT EXISTS (SELECT 1 FROM public.students WHERE usn = v_roster.usn)
    THEN
        INSERT INTO public.students (student_id, usn, department_id, current_semester)
        VALUES (p_user_id, v_roster.usn, v_dept_id, 5)
        ON CONFLICT DO NOTHING;
    END IF;

    IF v_section_id IS NOT NULL
       AND v_year_id IS NOT NULL
       AND EXISTS (SELECT 1 FROM public.students WHERE student_id = p_user_id)
    THEN
        INSERT INTO public.student_enrollments (student_id, section_id, academic_year_id)
        VALUES (p_user_id, v_section_id, v_year_id)
        ON CONFLICT (student_id, section_id, academic_year_id) DO NOTHING;
    END IF;

    RETURN jsonb_build_object(
        'provisioned', true,
        'usn', v_roster.usn,
        'full_name', v_roster.full_name
    );
END;
$$;

REVOKE ALL ON FUNCTION public._provision_cohort_student_account(uuid, text, text) FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
DECLARE
    v_existing_user RECORD;
    v_roster RECORD;
BEGIN
    SELECT * INTO v_roster FROM public.lookup_section_5a_cohort_student(NEW.email);

    IF FOUND AND NEW.email_confirmed_at IS NOT NULL THEN
        PERFORM public._provision_cohort_student_account(
            NEW.id,
            NEW.email,
            NEW.raw_user_meta_data->>'full_name'
        );
        RETURN NEW;
    END IF;

    SELECT * INTO v_existing_user
    FROM public.users
    WHERE email = LOWER(NEW.email);

    IF FOUND THEN
        IF v_existing_user.user_id = NEW.id THEN
            UPDATE public.users
            SET full_name = COALESCE(NEW.raw_user_meta_data->>'full_name', v_existing_user.full_name)
            WHERE user_id = NEW.id;
        END IF;
    ELSE
        INSERT INTO public.users (user_id, email, full_name, role, is_active)
        VALUES (
            NEW.id,
            LOWER(NEW.email),
            COALESCE(NEW.raw_user_meta_data->>'full_name', split_part(NEW.email, '@', 1)),
            'STUDENT'::public.user_role,
            false
        )
        ON CONFLICT (user_id) DO NOTHING;
    END IF;

    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION public.handle_new_user() FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE FUNCTION public.provision_verified_student_self()
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
DECLARE
    v_user_id uuid := auth.uid();
    v_auth_user RECORD;
BEGIN
    IF v_user_id IS NULL THEN
        RAISE EXCEPTION 'Authentication required';
    END IF;

    SELECT id, email, email_confirmed_at, raw_user_meta_data->>'full_name' AS meta_name
    INTO v_auth_user
    FROM auth.users
    WHERE id = v_user_id;

    IF NOT FOUND OR v_auth_user.email_confirmed_at IS NULL THEN
        RETURN jsonb_build_object('provisioned', false, 'reason', 'EMAIL_NOT_CONFIRMED');
    END IF;

    RETURN public._provision_cohort_student_account(
        v_user_id,
        v_auth_user.email,
        v_auth_user.meta_name
    );
END;
$$;

REVOKE ALL ON FUNCTION public.provision_verified_student_self() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.provision_verified_student_self() TO authenticated;

-- Backfill all confirmed Section 5A cohort students already present in auth.users (including student022@example.edu)
DO $$
DECLARE
    rec RECORD;
BEGIN
    FOR rec IN
        SELECT au.id, au.email, au.raw_user_meta_data->>'full_name' AS meta_name
        FROM auth.users au
        CROSS JOIN LATERAL public.lookup_section_5a_cohort_student(au.email) c
        WHERE au.email_confirmed_at IS NOT NULL
    LOOP
        PERFORM public._provision_cohort_student_account(rec.id, rec.email, rec.meta_name);
    END LOOP;
END $$;

-- Sync Student 21 (4MN24CI022, 6 poses) into public.student_biometrics directory
INSERT INTO public.student_biometrics (
    usn, student_name, student_email, department, section, semester,
    enrolled_poses_count, model_version, enrolled_by, enrolled_at, is_active
)
VALUES (
    '4MN24CI022',
    'Student 21',
    'student022@example.edu',
    'CSE (AIML)',
    '5A',
    5,
    6,
    'OpenCV-SFace-2021dec',
    'registrar@institution.edu.in',
    NOW(),
    true
)
ON CONFLICT (usn) DO UPDATE SET
    student_name = EXCLUDED.student_name,
    student_email = EXCLUDED.student_email,
    enrolled_poses_count = EXCLUDED.enrolled_poses_count,
    model_version = EXCLUDED.model_version,
    enrolled_at = EXCLUDED.enrolled_at,
    is_active = true;
