-- Add safe soft-deactivation flag on public.faculty so Admin can remove/deactivate
-- faculty members cleanly while preserving historical lecture_sessions & audit logs
ALTER TABLE public.faculty
ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT true;

-- Mark synthetic fixture faculty inactive while keeping real department faculty active
UPDATE public.faculty
SET is_active = false
WHERE upper(employee_code) IN ('FAC-CSE-042', 'FAC-CSE-088');
