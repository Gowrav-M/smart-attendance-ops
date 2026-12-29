-- Migration 020: Supabase Realtime Publication, Device Telemetry Visibility & Biometric Guards

-- 1. Enable Supabase Realtime replication across all live operational attendance tables
DO $$
DECLARE
  tbl text;
  realtime_tables text[] := ARRAY[
    'final_attendance_records',
    'lecture_sessions',
    'attendance_conflicts',
    'attendance_correction_proposals',
    'student_correction_requests',
    'device_registrations',
    'student_biometrics'
  ];
BEGIN
  FOREACH tbl IN ARRAY realtime_tables LOOP
    EXECUTE format('ALTER TABLE public.%I REPLICA IDENTITY FULL', tbl);
    IF NOT EXISTS (
      SELECT 1
      FROM pg_publication_tables
      WHERE pubname = 'supabase_realtime'
        AND schemaname = 'public'
        AND tablename = tbl
    ) THEN
      EXECUTE format('ALTER PUBLICATION supabase_realtime ADD TABLE public.%I', tbl);
    END IF;
  END LOOP;
END $$;

-- 2. Allow Faculty/HOD/Dean/Admin to read Kiosk gateway heartbeats on device_registrations
DROP POLICY IF EXISTS "Faculty and admin view devices" ON public.device_registrations;
CREATE POLICY "Faculty and admin view devices"
ON public.device_registrations
FOR SELECT
USING (
  (SELECT auth_ext.current_user_role() AS current_user_role) = ANY (
    ARRAY['FACULTY'::user_role, 'HOD'::user_role, 'DEAN'::user_role, 'ADMIN'::user_role, 'SYSTEM'::user_role]
  )
);

-- 3. Restrict student_biometrics writes to Faculty/Admin/System/service_role (prevent student self/peer tamper)
DROP POLICY IF EXISTS "Allow write for authenticated" ON public.student_biometrics;
DROP POLICY IF EXISTS "Faculty and admin manage student biometrics" ON public.student_biometrics;
CREATE POLICY "Faculty and admin manage student biometrics"
ON public.student_biometrics
FOR ALL
USING (
  auth.role() = 'service_role'::text
  OR (SELECT auth_ext.current_user_role() AS current_user_role) = ANY (
    ARRAY['FACULTY'::user_role, 'HOD'::user_role, 'DEAN'::user_role, 'ADMIN'::user_role, 'SYSTEM'::user_role]
  )
)
WITH CHECK (
  auth.role() = 'service_role'::text
  OR (SELECT auth_ext.current_user_role() AS current_user_role) = ANY (
    ARRAY['FACULTY'::user_role, 'HOD'::user_role, 'DEAN'::user_role, 'ADMIN'::user_role, 'SYSTEM'::user_role]
  )
);
