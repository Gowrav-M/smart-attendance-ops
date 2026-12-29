-- Migration 022: Standardize Admin display name to 'Admin', promote Dr. Sunil C (FAC-SNC) to HOD,
-- and mark synthetic test fixture faculty designation non-HOD while preserving FKs/auth tests.

-- 1. Rename institutional admin profile from 'Prof. R. Ramanathan' to 'Admin'
UPDATE public.users
SET full_name = 'Admin'
WHERE user_id = 'e90cf5a6-5f36-46cd-cf58-945f88ce2e33'
   OR email = 'registrar@institution.edu.in';

UPDATE auth.users
SET raw_user_meta_data = COALESCE(raw_user_meta_data, '{}'::jsonb) || '{"full_name": "Admin"}'::jsonb,
    updated_at = NOW()
WHERE id = 'e90cf5a6-5f36-46cd-cf58-945f88ce2e33'
   OR email = 'registrar@institution.edu.in';

-- 2. Promote Dr. Sunil C (FAC-SNC) to HOD of CSE (AI & ML)
UPDATE public.faculty
SET designation = 'Professor & HOD'
WHERE faculty_id = 'f0000000-0000-0000-0000-000000000008'
   OR employee_code = 'FAC-SNC';

UPDATE public.users
SET role = 'HOD'
WHERE user_id = 'f0000000-0000-0000-0000-000000000008'
   OR email = 'sunil.c@institution.edu.in';

-- 3. Remove HOD title from legacy synthetic test fixture FAC-CSE-042 without breaking historical FKs
UPDATE public.faculty
SET designation = 'Test Fixture Faculty'
WHERE employee_code IN ('FAC-CSE-042', 'FAC-CSE-088');
