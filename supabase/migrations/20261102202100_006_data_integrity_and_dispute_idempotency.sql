-- Phase 5.2.1: Data Integrity, Dispute Idempotency, and Entity Separation Migration
-- Supabase Project: smart-attendance-platform (ncltsecnaxetotcjuddj)

-- 1. Archive automated duplicate test dispute requests
UPDATE public.student_correction_requests
SET status = 'REJECTED', adjudication_notes = 'Archived duplicate automated test fixture.'
WHERE session_id = '4df04e09-f994-4753-8039-8f66e4b1d262'
  AND request_id != '16f3d2a1-4509-4fa9-91fd-1cee0b8d78f1';

-- 2. Partial Unique Index to ensure idempotent correction requests:
-- A student can only have at most one PENDING correction request per lecture session.
CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_pending_correction_request 
ON public.student_correction_requests (student_id, session_id) 
WHERE status = 'PENDING';

-- 3. Student Identity Separation & Provisioning
-- Provision authentic student record for authorized Google user (ops@institution.example.edu)
UPDATE public.users 
SET full_name = 'Gowrav M.' 
WHERE user_id = '25fb581e-5d1a-438e-8b84-16c701947e2c';

UPDATE public.students 
SET usn = '4MN24CI014', current_semester = 5 
WHERE student_id = '25fb581e-5d1a-438e-8b84-16c701947e2c';

-- Cleanly label and archive the initial seed/E2E test fixture student
UPDATE public.users 
SET full_name = '[FIXTURE] Gaurav M.' 
WHERE user_id = 'a56ec162-1b92-42ef-8b14-501b44ea8a99';

-- 4. Mark Edge Laptop Device as Synthetic Simulator
UPDATE public.device_registrations
SET device_type = 'SYNTHETIC_SIMULATOR'
WHERE hardware_uuid = 'dev-sim-laptop-gateway-001';
