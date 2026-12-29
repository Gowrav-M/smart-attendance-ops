-- Fix seeded faculty rows that mistakenly had users.role = 'STUDENT'
UPDATE public.users u
SET
  role = 'FACULTY'::public.user_role,
  login_enabled = u.is_active
FROM public.faculty f
WHERE f.faculty_id = u.user_id
  AND u.role = 'STUDENT'::public.user_role;

UPDATE public.users u
SET login_enabled = u.is_active
FROM public.faculty f
WHERE f.faculty_id = u.user_id
  AND u.role = 'FACULTY'::public.user_role;
