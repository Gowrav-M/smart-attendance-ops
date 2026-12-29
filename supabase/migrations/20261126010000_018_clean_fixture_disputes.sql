-- Migration 018: Remove legacy E2E automated test fixture dispute rows
DELETE FROM public.student_correction_requests
WHERE reason ILIKE '%E2E Automated Test%'
   OR student_id = 'a56ec162-1b92-42ef-8b14-501b44ea8a99';
