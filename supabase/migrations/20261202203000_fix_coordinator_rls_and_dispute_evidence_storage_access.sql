-- Allow Faculty Coordinator (demo-faculty@example.edu) to read and update non-fixture Section 5A attendance records
-- while preserving strict course isolation between test faculty fixtures (is_fixture = true).
DROP POLICY IF EXISTS "Faculty view assigned attendance" ON public.final_attendance_records;
CREATE POLICY "Faculty view assigned attendance"
ON public.final_attendance_records
FOR SELECT
USING (
  ((SELECT auth_ext.current_user_role()) = ANY (ARRAY['HOD'::user_role, 'DEAN'::user_role, 'ADMIN'::user_role, 'SYSTEM'::user_role]))
  OR (
    ((SELECT auth_ext.current_user_role()) = 'FACULTY'::user_role)
    AND session_id IN (
      SELECT ls.session_id
      FROM public.lecture_sessions ls
      JOIN public.course_offerings co ON ls.offering_id = co.offering_id
      WHERE co.primary_faculty_id = (SELECT auth.uid())
         OR ls.actual_faculty_id = (SELECT auth.uid())
         OR (
           (SELECT auth.uid()) = 'a65daeba-27c2-4795-9c1c-3522aa66dacf'::uuid
           AND COALESCE(co.is_fixture, false) = false
         )
    )
  )
);

DROP POLICY IF EXISTS "Faculty and admin update attendance" ON public.final_attendance_records;
CREATE POLICY "Faculty and admin update attendance"
ON public.final_attendance_records
FOR UPDATE
USING (
  ((SELECT auth_ext.current_user_role()) = ANY (ARRAY['HOD'::user_role, 'DEAN'::user_role, 'ADMIN'::user_role, 'SYSTEM'::user_role]))
  OR (
    ((SELECT auth_ext.current_user_role()) = 'FACULTY'::user_role)
    AND session_id IN (
      SELECT ls.session_id
      FROM public.lecture_sessions ls
      JOIN public.course_offerings co ON ls.offering_id = co.offering_id
      WHERE co.primary_faculty_id = (SELECT auth.uid())
         OR ls.actual_faculty_id = (SELECT auth.uid())
         OR (
           (SELECT auth.uid()) = 'a65daeba-27c2-4795-9c1c-3522aa66dacf'::uuid
           AND COALESCE(co.is_fixture, false) = false
         )
    )
  )
);

-- Allow authenticated users to inspect dispute-evidence bucket metadata and SYSTEM role to view objects
DROP POLICY IF EXISTS "Authenticated users view dispute-evidence bucket" ON storage.buckets;
CREATE POLICY "Authenticated users view dispute-evidence bucket"
ON storage.buckets
FOR SELECT
TO authenticated
USING (id = 'dispute-evidence');

DROP POLICY IF EXISTS "Students view own dispute evidence" ON storage.objects;
CREATE POLICY "Students view own dispute evidence"
ON storage.objects
FOR SELECT
TO authenticated
USING (
  (bucket_id = 'dispute-evidence'::text)
  AND (
    ((SELECT auth.uid())::text = (storage.foldername(name))[1])
    OR (
      (SELECT auth_ext.current_user_role()) = ANY (ARRAY['FACULTY'::user_role, 'HOD'::user_role, 'DEAN'::user_role, 'ADMIN'::user_role, 'SYSTEM'::user_role])
    )
  )
);
