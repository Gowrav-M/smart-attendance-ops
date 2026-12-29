-- Standardize department code & full name across live database to canonical
-- CSE (AI & ML) / Computer Science & Engineering (AI & ML) while preserving
-- cohort auto-provisioning compatibility.

UPDATE public.departments
SET
    code = 'CSE (AI & ML)',
    name = 'Computer Science & Engineering (AI & ML)'
WHERE department_id = 'd75131c5-78e1-4091-aaff-2b8521b9d19f'
   OR upper(btrim(code)) IN ('CSE', 'CSE-AIML', 'CSE (AIML)', 'CSE(AIML)');

UPDATE public.student_biometrics
SET department = 'CSE (AI & ML)'
WHERE department IS NULL
   OR upper(btrim(department)) IN (
       '',
       'CSE',
       'CSE-AIML',
       'CSE (AIML)',
       'CSE(AIML)',
       'CSE(AI&ML)',
       'COMPUTER SCIENCE AND ENGINEERING',
       'COMPUTER SCIENCE & ENGINEERING'
   );

CREATE OR REPLACE FUNCTION public._provision_cohort_student_account(
    p_user_id uuid,
    p_email text,
    p_raw_full_name text DEFAULT NULL::text
)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'auth', 'pg_temp'
AS $function$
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
       OR code IN ('CSE', 'CSE (AI & ML)', 'CSE(AI & ML)')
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
$function$;
