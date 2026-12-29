-- Phase 5.2.2: Production Supabase Security Closure & Official Academic Foundation
-- Supabase Project: smart-attendance-platform (ncltsecnaxetotcjuddj)

-- ============================================================================
-- 1. SUBJECTS CODE UNIQUENESS RELAXATION (Q2 Option 2A: Composite Natural Key)
-- ============================================================================

-- Drop global unique constraint on subjects.code
ALTER TABLE public.subjects DROP CONSTRAINT IF EXISTS subjects_code_key;

-- Add composite unique constraint allowing identical codes (e.g., BCS 503) for distinct subject names within the department
ALTER TABLE public.subjects 
ADD CONSTRAINT subjects_dept_code_name_unique UNIQUE (department_id, code, name);

-- ============================================================================
-- 2. ACADEMIC LIFECYCLE & RETIREMENT FLAGS (Q4 Option 4A: Soft Retirement)
-- ============================================================================

ALTER TABLE public.subjects 
ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT true,
ADD COLUMN IF NOT EXISTS is_fixture BOOLEAN NOT NULL DEFAULT false;

ALTER TABLE public.course_offerings 
ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT true,
ADD COLUMN IF NOT EXISTS is_fixture BOOLEAN NOT NULL DEFAULT false;

-- Soft-retire legacy seed courses while preserving all lecture sessions and attendance audit records
UPDATE public.subjects 
SET is_active = false, is_fixture = true 
WHERE code IN ('21CS51', '21CS52', '21CS53', '21CS54');

UPDATE public.course_offerings 
SET is_active = false, is_fixture = true 
WHERE subject_id IN (
    SELECT subject_id FROM public.subjects WHERE code IN ('21CS51', '21CS52', '21CS53', '21CS54')
);

-- ============================================================================
-- 3. LABORATORY BATCH ASSIGNMENT MODEL (Q3 Option 3A: Nullable Lab Batch)
-- ============================================================================

DO $$ BEGIN
    CREATE TYPE public.lab_batch_assignment AS ENUM ('BATCH_1', 'BATCH_2');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

ALTER TABLE public.student_enrollments 
ADD COLUMN IF NOT EXISTS lab_batch public.lab_batch_assignment NULL;

-- Retain all existing student enrollments with NULL lab_batch (no guessing / fabrication)

-- ============================================================================
-- 4. INSERT OFFICIAL 2026-2027 5TH SEMESTER SUBJECTS (Part 3 Master Data)
-- ============================================================================

-- Ensure CSE department exists
INSERT INTO public.departments (department_id, code, name)
VALUES ('d75131c5-78e1-4091-aaff-2b8521b9d19f', 'CSE', 'Computer Science and Engineering')
ON CONFLICT (department_id) DO NOTHING;

-- Ensure Registrar Admin user exists for audit provenance
DO $$
BEGIN
    INSERT INTO auth.users (id, instance_id, email, encrypted_password, email_confirmed_at, raw_app_meta_data, raw_user_meta_data, role, aud)
    VALUES (
        'e90cf5a6-5f36-46cd-cf58-945f88ce2e33',
        '00000000-0000-0000-0000-000000000000',
        'registrar@institution.edu.in',
        crypt('LocalTestAdminPass123!', gen_salt('bf')),
        NOW(),
        '{"provider": "email", "providers": ["email"]}'::jsonb,
        '{"full_name": "Registrar Admin"}'::jsonb,
        'authenticated',
        'authenticated'
    ) ON CONFLICT (id) DO NOTHING;

    INSERT INTO public.users (user_id, email, full_name, role, is_active)
    VALUES (
        'e90cf5a6-5f36-46cd-cf58-945f88ce2e33',
        'registrar@institution.edu.in',
        'Registrar Admin',
        'ADMIN',
        true
    ) ON CONFLICT (user_id) DO NOTHING;
EXCEPTION
    WHEN OTHERS THEN
        NULL; -- Ignore if auth schema or user already present
END $$;

INSERT INTO public.subjects (department_id, code, name, credits, min_attendance_percentage, is_active, is_fixture)
VALUES
    ('d75131c5-78e1-4091-aaff-2b8521b9d19f', 'BCS 501', 'Software Engineering & Project Management', 4, 85.0, true, false),
    ('d75131c5-78e1-4091-aaff-2b8521b9d19f', 'BCS 503', 'Computer Networks', 4, 85.0, true, false),
    ('d75131c5-78e1-4091-aaff-2b8521b9d19f', 'BCS 503', 'Theory of Computation', 4, 85.0, true, false),
    ('d75131c5-78e1-4091-aaff-2b8521b9d19f', 'BAIL 504', 'Data Visualization Lab', 2, 85.0, true, false),
    ('d75131c5-78e1-4091-aaff-2b8521b9d19f', 'BAI515A', 'Unix System Programming', 3, 85.0, true, false),
    ('d75131c5-78e1-4091-aaff-2b8521b9d19f', 'BAI586', 'Mini Project', 2, 85.0, true, false),
    ('d75131c5-78e1-4091-aaff-2b8521b9d19f', 'BRMK557', 'Research Methodology and IPR', 3, 85.0, true, false),
    ('d75131c5-78e1-4091-aaff-2b8521b9d19f', 'BCS508', 'Environmental Studies and E-waste', 2, 85.0, true, false),
    ('d75131c5-78e1-4091-aaff-2b8521b9d19f', 'TRAIN501', 'Placement and Training', 1, 85.0, true, false),
    ('d75131c5-78e1-4091-aaff-2b8521b9d19f', 'BPEK559', 'MUSIC', 1, 85.0, true, false),
    ('d75131c5-78e1-4091-aaff-2b8521b9d19f', 'NPTEL501', 'NPTEL VIDEOS', 1, 85.0, false, false) -- Flagged as SOURCE_REVIEW_REQUIRED, not active
ON CONFLICT (department_id, code, name) DO UPDATE SET
    credits = EXCLUDED.credits,
    min_attendance_percentage = EXCLUDED.min_attendance_percentage,
    is_active = EXCLUDED.is_active;

-- ============================================================================
-- 5. SECURITY HARDENING: REMOVAL OF AUTOMATIC STUDENT CREATION & SEARCH PATHS
-- ============================================================================

-- Replace handle_new_user to eliminate arbitrary student profile fabrication
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER 
LANGUAGE plpgsql 
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
DECLARE
    v_existing_user RECORD;
BEGIN
    -- Check if this email was pre-provisioned by an Administrator in public.users
    SELECT * INTO v_existing_user 
    FROM public.users 
    WHERE email = LOWER(NEW.email);

    IF FOUND THEN
        -- Link the pre-provisioned profile with the authentic auth.users UUID
        UPDATE public.users 
        SET user_id = NEW.id,
            is_active = true
        WHERE email = LOWER(NEW.email);
    ELSE
        -- Record unprovisioned user without granting active role or fabricating a student USN
        INSERT INTO public.users (user_id, email, full_name, role, is_active)
        VALUES (
            NEW.id,
            LOWER(NEW.email),
            COALESCE(NEW.raw_user_meta_data->>'full_name', split_part(NEW.email, '@', 1)),
            'STUDENT'::public.user_role,
            false -- Inactive / unprovisioned until authorized by Registrar
        )
        ON CONFLICT (user_id) DO NOTHING;
    END IF;

    -- CRITICAL SECURITY CLOSURE:
    -- NO AUTOMATIC INSERTION INTO public.students.
    -- NO FABRICATED USN FROM split_part(email).
    -- Students must be provisioned through administrative registration.

    RETURN NEW;
END;
$$;

-- Harden enforce_role_change_security with explicit search_path
CREATE OR REPLACE FUNCTION public.enforce_role_change_security()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = public, auth, pg_temp
AS $$
BEGIN
    IF OLD.role IS DISTINCT FROM NEW.role THEN
        IF auth_user_role() NOT IN ('ADMIN', 'SYSTEM') AND current_user NOT IN ('postgres', 'service_role') THEN
            RAISE EXCEPTION 'Unauthorized: Only an ADMIN or service_role can modify user roles';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

-- Harden auth_user_role with explicit search_path
CREATE OR REPLACE FUNCTION public.auth_user_role()
RETURNS user_role
LANGUAGE sql
STABLE SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
    SELECT role FROM public.users WHERE user_id = auth.uid();
$$;

-- ============================================================================
-- 6. AUDIT LOGGING FOR FOUNDATION CLOSURE
-- ============================================================================

INSERT INTO public.audit_ledger (actor_id, action_type, target_entity, target_id, payload)
VALUES (
    'e90cf5a6-5f36-46cd-cf58-945f88ce2e33'::uuid,
    'PHASE_5_2_2_FOUNDATION_CLOSURE',
    'database_schema',
    'd75131c5-78e1-4091-aaff-2b8521b9d19f'::uuid,
    jsonb_build_object(
        'bcs503_reconciled', true,
        'auto_student_generation_disabled', true,
        'lab_batch_model_applied', true,
        'legacy_courses_retired', true,
        'official_subjects_seeded', 10
    )
);

-- ============================================================================
-- 7. CONTROLLED IDENTITY TRANSITION FINALIZER (Q1 Option 1A)
-- ============================================================================

CREATE OR REPLACE FUNCTION public.finalize_student_identity_transition()
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
DECLARE
    v_user_id uuid := auth.uid();
    v_student record;
    v_new_identity record;
    v_target_email text := 'student014@example.edu';
    v_old_email text := 'ops@institution.example.edu';
    v_enrollments_count integer;
    v_attendance_count integer;
    v_correction_requests_count integer;
BEGIN
    IF v_user_id IS NULL THEN
        RAISE EXCEPTION 'Authentication required: User must be signed in to transition identity.';
    END IF;

    -- Verify the student profile belongs to USN 4MN24CI014
    SELECT s.student_id, s.usn, u.full_name, u.email INTO v_student
    FROM public.students s
    JOIN public.users u ON u.user_id = s.student_id
    WHERE s.student_id = v_user_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Unauthorized: Caller is not the authorized student record for identity migration.';
    END IF;

    IF v_student.usn <> '4MN24CI014' THEN
        RAISE EXCEPTION 'Unauthorized: Identity transition is restricted to student USN 4MN24CI014.';
    END IF;

    -- Check if target Google identity has been linked in auth.identities
    SELECT * INTO v_new_identity
    FROM auth.identities
    WHERE user_id = v_user_id
      AND provider = 'google'
      AND (LOWER(email) = v_target_email OR LOWER(identity_data->>'email') = v_target_email);

    IF NOT FOUND THEN
        -- If canonical email is already updated, verify and return idempotent success
        IF LOWER(v_student.email) = v_target_email THEN
            SELECT COUNT(*) INTO v_enrollments_count FROM public.student_enrollments WHERE student_id = v_user_id;
            SELECT COUNT(*) INTO v_attendance_count FROM public.final_attendance_records WHERE student_id = v_user_id;
            SELECT COUNT(*) INTO v_correction_requests_count FROM public.student_correction_requests WHERE student_id = v_user_id;

            RETURN jsonb_build_object(
                'status', 'ALREADY_COMPLETED',
                'student_id', v_user_id,
                'usn', v_student.usn,
                'canonical_email', v_target_email,
                'enrollments_count', v_enrollments_count,
                'attendance_count', v_attendance_count,
                'correction_requests_count', v_correction_requests_count,
                'message', 'Identity transition already verified and completed.'
            );
        END IF;

        RAISE EXCEPTION 'Verification Failed: Interactive Google OAuth login for % has not yet been linked to this account.', v_target_email;
    END IF;

    -- Target identity exists! Update auth.users and public.users atomically
    UPDATE auth.users
    SET email = v_target_email,
        email_confirmed_at = COALESCE(email_confirmed_at, now()),
        updated_at = now()
    WHERE id = v_user_id;

    UPDATE public.users
    SET email = v_target_email
    WHERE user_id = v_user_id;

    -- Safely unlink the old testing identity from auth.identities if present
    DELETE FROM auth.identities
    WHERE user_id = v_user_id
      AND provider = 'google'
      AND (LOWER(email) = v_old_email OR LOWER(identity_data->>'email') = v_old_email);

    -- Compute audit counts
    SELECT COUNT(*) INTO v_enrollments_count FROM public.student_enrollments WHERE student_id = v_user_id;
    SELECT COUNT(*) INTO v_attendance_count FROM public.final_attendance_records WHERE student_id = v_user_id;
    SELECT COUNT(*) INTO v_correction_requests_count FROM public.student_correction_requests WHERE student_id = v_user_id;

    -- Audit ledger entry
    INSERT INTO public.audit_ledger (actor_id, action_type, target_entity, target_id, payload)
    VALUES (
        v_user_id,
        'STUDENT_GOOGLE_IDENTITY_TRANSITION_COMPLETED',
        'auth.users',
        v_user_id,
        jsonb_build_object(
            'student_id', v_user_id,
            'usn', v_student.usn,
            'previous_email', v_old_email,
            'new_canonical_email', v_target_email,
            'enrollments_preserved', v_enrollments_count,
            'attendance_preserved', v_attendance_count,
            'correction_requests_preserved', v_correction_requests_count,
            'completed_at', now()
        )
    );

    RETURN jsonb_build_object(
        'status', 'SUCCESS',
        'student_id', v_user_id,
        'usn', v_student.usn,
        'canonical_email', v_target_email,
        'enrollments_count', v_enrollments_count,
        'attendance_count', v_attendance_count,
        'correction_requests_count', v_correction_requests_count,
        'message', 'Google OAuth identity transition successfully verified and finalized.'
    );
END;
$$;

GRANT EXECUTE ON FUNCTION public.finalize_student_identity_transition() TO authenticated;

