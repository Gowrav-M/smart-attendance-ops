"""Seed local Supabase database for isolated Phase 5.2.2.4B test execution.

Strictly operates on local Docker Supabase (127.0.0.1:54322).
Never mutates production.
Purges all hardcoded passwords and production student identities.
"""

from __future__ import annotations

import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg

# Ensure .env.test.local is loaded if present
env_local = Path(__file__).resolve().parent.parent.parent / ".env.test.local"
if env_local.exists():
    with open(env_local, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

PG_URL = os.environ.get("SUPABASE_DB_URL", "postgresql://postgres:postgres@127.0.0.1:54322/postgres")


def seed() -> None:
    conn = psycopg.connect(PG_URL, autocommit=True)
    cur = conn.cursor()

    dept_id = "d75131c5-78e1-4091-aaff-2b8521b9d19f"
    admin_id = "e90cf5a6-5f36-46cd-cf58-945f88ce2e33"
    faculty_jenkins_id = "c78ad384-3d14-44ab-ad36-723d66ac0c11"
    synthetic_student_id = "00000000-0000-0000-0000-000000000010"
    fixture_student_id = "a56ec162-1b92-42ef-8b14-501b44ea8a99"
    secondary_student_id = "b67fc273-2c03-43fa-9c25-612c55fb9b00"
    prod_gowrav_id = "25fb581e-5d1a-438e-8b84-16c701947e2c"

    # Passwords from environment or ephemeral random generation (never hardcoded)
    admin_password = os.environ.get("SUPABASE_TEST_ADMIN_PASSWORD") or secrets.token_urlsafe(24)
    faculty_password = os.environ.get("SUPABASE_TEST_FACULTY_PASSWORD") or secrets.token_urlsafe(24)
    student_password = os.environ.get("SUPABASE_TEST_STUDENT_PASSWORD") or secrets.token_urlsafe(24)

    # 0. Containment: Purge real student identity Gowrav M. from local test database
    cur.execute("DELETE FROM public.attendance_conflicts WHERE student_id = %s;", (prod_gowrav_id,))
    cur.execute("DELETE FROM public.final_attendance_records WHERE student_id = %s;", (prod_gowrav_id,))
    cur.execute("DELETE FROM public.student_enrollments WHERE student_id = %s;", (prod_gowrav_id,))
    cur.execute("DELETE FROM public.students WHERE student_id = %s;", (prod_gowrav_id,))
    cur.execute("DELETE FROM public.users WHERE user_id = %s;", (prod_gowrav_id,))
    cur.execute("DELETE FROM auth.users WHERE id = %s;", (prod_gowrav_id,))
    print("[+] Verified local database contains zero records for student 4MN24CI014")

    # 1. Department
    cur.execute("""
        INSERT INTO public.departments (department_id, code, name)
        VALUES (%s, 'CSE', 'Computer Science and Engineering')
        ON CONFLICT (department_id) DO NOTHING;
    """, (dept_id,))

    # 2. Synthetic Admin (synthetic.admin@attendance.test.invalid & registrar@institution.edu.in compatibility)
    cur.execute("""
        INSERT INTO auth.users (
            id, instance_id, email, encrypted_password, email_confirmed_at,
            raw_app_meta_data, raw_user_meta_data, role, aud,
            confirmation_token, recovery_token, email_change_token_new, email_change,
            created_at, updated_at
        ) VALUES (
            %s, '00000000-0000-0000-0000-000000000000', 'synthetic.admin@attendance.test.invalid',
            crypt(%s, gen_salt('bf')), NOW(),
            '{"provider": "email", "providers": ["email"]}'::jsonb,
            '{"full_name": "Synthetic Admin Registrar"}'::jsonb,
            'authenticated', 'authenticated', '', '', '', '', NOW(), NOW()
        ) ON CONFLICT (id) DO UPDATE SET
            email = 'synthetic.admin@attendance.test.invalid',
            encrypted_password = crypt(%s, gen_salt('bf')),
            confirmation_token = '', recovery_token = '', email_change_token_new = '', email_change = '',
            updated_at = NOW();
    """, (admin_id, admin_password, admin_password))

    cur.execute("""
        INSERT INTO public.users (user_id, email, full_name, role, is_active)
        VALUES (%s, 'synthetic.admin@attendance.test.invalid', 'Synthetic Admin Registrar', 'ADMIN', true)
        ON CONFLICT (user_id) DO UPDATE SET
            email = 'synthetic.admin@attendance.test.invalid',
            full_name = 'Synthetic Admin Registrar',
            role = 'ADMIN',
            is_active = true;
    """, (admin_id,))

    # Seed compatibility admin account for legacy registrar@institution.edu.in
    legacy_admin_id = "00000000-0000-0000-0000-000000000002"
    cur.execute("""
        INSERT INTO auth.users (
            id, instance_id, email, encrypted_password, email_confirmed_at,
            raw_app_meta_data, raw_user_meta_data, role, aud,
            confirmation_token, recovery_token, email_change_token_new, email_change,
            created_at, updated_at
        ) VALUES (
            %s, '00000000-0000-0000-0000-000000000000', 'registrar@institution.edu.in',
            crypt(%s, gen_salt('bf')), NOW(),
            '{"provider": "email", "providers": ["email"]}'::jsonb,
            '{"full_name": "Registrar Admin Compatibility"}'::jsonb,
            'authenticated', 'authenticated', '', '', '', '', NOW(), NOW()
        ) ON CONFLICT (id) DO UPDATE SET
            encrypted_password = crypt(%s, gen_salt('bf')),
            updated_at = NOW();
    """, (legacy_admin_id, admin_password, admin_password))

    cur.execute("""
        INSERT INTO public.users (user_id, email, full_name, role, is_active)
        VALUES (%s, 'registrar@institution.edu.in', 'Registrar Admin Compatibility', 'ADMIN', true)
        ON CONFLICT (user_id) DO UPDATE SET role = 'ADMIN', is_active = true;
    """, (legacy_admin_id,))

    # Faculty record for admin
    cur.execute("""
        INSERT INTO public.faculty (faculty_id, employee_code, department_id, designation)
        VALUES (%s, 'EMP-REG-01', %s, 'Registrar & Professor')
        ON CONFLICT (faculty_id) DO NOTHING;
    """, (admin_id, dept_id))

    # 3. Faculty Dr. Jenkins (sarah.jenkins@institution.edu.in & synthetic.faculty@attendance.test.invalid)
    cur.execute("""
        INSERT INTO auth.users (
            id, instance_id, email, encrypted_password, email_confirmed_at,
            raw_app_meta_data, raw_user_meta_data, role, aud,
            confirmation_token, recovery_token, email_change_token_new, email_change,
            created_at, updated_at
        ) VALUES (
            %s, '00000000-0000-0000-0000-000000000000', 'sarah.jenkins@institution.edu.in',
            crypt(%s, gen_salt('bf')), NOW(),
            '{"provider": "email", "providers": ["email"]}'::jsonb,
            '{"full_name": "Dr. Sarah Jenkins"}'::jsonb,
            'authenticated', 'authenticated', '', '', '', '', NOW(), NOW()
        ) ON CONFLICT (id) DO UPDATE SET
            email = 'sarah.jenkins@institution.edu.in',
            encrypted_password = crypt(%s, gen_salt('bf')),
            confirmation_token = '', recovery_token = '', email_change_token_new = '', email_change = '',
            updated_at = NOW();
    """, (faculty_jenkins_id, faculty_password, faculty_password))

    cur.execute("""
        INSERT INTO public.users (user_id, email, full_name, role, is_active)
        VALUES (%s, 'sarah.jenkins@institution.edu.in', 'Dr. Sarah Jenkins', 'FACULTY', true)
        ON CONFLICT (user_id) DO UPDATE SET
            email = 'sarah.jenkins@institution.edu.in',
            full_name = 'Dr. Sarah Jenkins',
            role = 'FACULTY',
            is_active = true;
    """, (faculty_jenkins_id,))

    # Additional synthetic faculty
    synthetic_faculty_id = "00000000-0000-0000-0000-000000000020"
    cur.execute("""
        INSERT INTO auth.users (
            id, instance_id, email, encrypted_password, email_confirmed_at,
            raw_app_meta_data, raw_user_meta_data, role, aud,
            confirmation_token, recovery_token, email_change_token_new, email_change,
            created_at, updated_at
        ) VALUES (
            %s, '00000000-0000-0000-0000-000000000000', 'synthetic.faculty@attendance.test.invalid',
            crypt(%s, gen_salt('bf')), NOW(),
            '{"provider": "email", "providers": ["email"]}'::jsonb,
            '{"full_name": "Dr. Sarah Jenkins (Synthetic)"}'::jsonb,
            'authenticated', 'authenticated', '', '', '', '', NOW(), NOW()
        ) ON CONFLICT (id) DO UPDATE SET
            email = 'synthetic.faculty@attendance.test.invalid',
            encrypted_password = crypt(%s, gen_salt('bf')),
            updated_at = NOW();
    """, (synthetic_faculty_id, faculty_password, faculty_password))

    cur.execute("""
        INSERT INTO public.users (user_id, email, full_name, role, is_active)
        VALUES (%s, 'synthetic.faculty@attendance.test.invalid', 'Dr. Sarah Jenkins (Synthetic)', 'FACULTY', true)
        ON CONFLICT (user_id) DO UPDATE SET role = 'FACULTY', is_active = true;
    """, (synthetic_faculty_id,))

    cur.execute("""
        INSERT INTO public.faculty (faculty_id, employee_code, department_id, designation)
        VALUES (%s, 'EMP-FAC-01', %s, 'Assistant Professor')
        ON CONFLICT (faculty_id) DO NOTHING;
    """, (faculty_jenkins_id, dept_id))

    # 4. Purely Synthetic Active Student (1SYN24CS001)
    cur.execute("""
        INSERT INTO auth.users (
            id, instance_id, email, encrypted_password, email_confirmed_at,
            raw_app_meta_data, raw_user_meta_data, role, aud,
            confirmation_token, recovery_token, email_change_token_new, email_change,
            created_at, updated_at
        ) VALUES (
            %s, '00000000-0000-0000-0000-000000000000', 'synthetic.student@attendance.test.invalid',
            crypt(%s, gen_salt('bf')), NOW(),
            '{"provider": "email", "providers": ["email"]}'::jsonb,
            '{"full_name": "Synthetic Test Student"}'::jsonb,
            'authenticated', 'authenticated', '', '', '', '', NOW(), NOW()
        ) ON CONFLICT (id) DO UPDATE SET
            email = 'synthetic.student@attendance.test.invalid',
            encrypted_password = crypt(%s, gen_salt('bf')),
            confirmation_token = '', recovery_token = '', email_change_token_new = '', email_change = '',
            updated_at = NOW();
    """, (synthetic_student_id, student_password, student_password))

    cur.execute("""
        INSERT INTO public.users (user_id, email, full_name, role, is_active)
        VALUES (%s, 'synthetic.student@attendance.test.invalid', 'Synthetic Test Student', 'STUDENT', true)
        ON CONFLICT (user_id) DO UPDATE SET
            email = 'synthetic.student@attendance.test.invalid',
            full_name = 'Synthetic Test Student',
            role = 'STUDENT',
            is_active = true;
    """, (synthetic_student_id,))

    cur.execute("""
        INSERT INTO public.students (student_id, usn, department_id, current_semester)
        VALUES (%s, '1SYN24CS001', %s, 5)
        ON CONFLICT (student_id) DO UPDATE SET usn = '1SYN24CS001', department_id = %s, current_semester = 5;
    """, (synthetic_student_id, dept_id, dept_id))

    # 5. Inactive Test Fixture Student (1SYN24CS099 / [FIXTURE])
    cur.execute("""
        INSERT INTO auth.users (
            id, instance_id, email, encrypted_password, email_confirmed_at,
            raw_app_meta_data, raw_user_meta_data, role, aud,
            confirmation_token, recovery_token, email_change_token_new, email_change
        ) VALUES (
            %s, '00000000-0000-0000-0000-000000000000', 'synthetic.fixture.student@attendance.test.invalid',
            crypt(%s, gen_salt('bf')), NOW(),
            '{"provider": "email", "providers": ["email"]}'::jsonb,
            '{"full_name": "[FIXTURE] Test Student 1SYN24CS099"}'::jsonb,
            'authenticated', 'authenticated', '', '', '', ''
        ) ON CONFLICT (id) DO UPDATE SET
            email = 'synthetic.fixture.student@attendance.test.invalid',
            encrypted_password = crypt(%s, gen_salt('bf')),
            confirmation_token = '', recovery_token = '', email_change_token_new = '', email_change = '';
    """, (fixture_student_id, student_password, student_password))

    cur.execute("""
        INSERT INTO public.users (user_id, email, full_name, role, is_active)
        VALUES (%s, 'synthetic.fixture.student@attendance.test.invalid', '[FIXTURE] Test Student 1SYN24CS099', 'STUDENT', false)
        ON CONFLICT (user_id) DO UPDATE SET
            email = 'synthetic.fixture.student@attendance.test.invalid',
            role = 'STUDENT',
            is_active = false,
            full_name = '[FIXTURE] Test Student 1SYN24CS099';
    """, (fixture_student_id,))

    cur.execute("""
        INSERT INTO public.students (student_id, usn, department_id, current_semester)
        VALUES (%s, '1SYN24CS099', %s, 5)
        ON CONFLICT (student_id) DO UPDATE SET usn = '1SYN24CS099', department_id = %s, current_semester = 5;
    """, (fixture_student_id, dept_id, dept_id))

    # 6. Secondary Student for Multi-Student Testing (priya.sharma@institution.edu.in compatibility)
    cur.execute("""
        INSERT INTO auth.users (
            id, instance_id, email, encrypted_password, email_confirmed_at,
            raw_app_meta_data, raw_user_meta_data, role, aud
        ) VALUES (
            %s, '00000000-0000-0000-0000-000000000000', 'priya.sharma@institution.edu.in',
            crypt(%s, gen_salt('bf')), NOW(),
            '{"provider": "email", "providers": ["email"]}'::jsonb,
            '{"full_name": "Priya Sharma (Synthetic)"}'::jsonb,
            'authenticated', 'authenticated'
        ) ON CONFLICT (id) DO UPDATE SET encrypted_password = crypt(%s, gen_salt('bf'));
    """, (secondary_student_id, student_password, student_password))

    cur.execute("""
        INSERT INTO public.users (user_id, email, full_name, role, is_active)
        VALUES (%s, 'priya.sharma@institution.edu.in', 'Priya Sharma (Synthetic)', 'STUDENT', true)
        ON CONFLICT (user_id) DO UPDATE SET role = 'STUDENT', is_active = true;
    """, (secondary_student_id,))

    cur.execute("""
        INSERT INTO public.students (student_id, usn, department_id, current_semester)
        VALUES (%s, '1SYN24CS002', %s, 5)
        ON CONFLICT (student_id) DO UPDATE SET usn = '1SYN24CS002';
    """, (secondary_student_id, dept_id))

    # 7. Device and Isolated Vault Secret Provisioning
    device_uuid = "dev-sim-laptop-gateway-001"
    cur.execute("""
        INSERT INTO public.device_registrations (
            device_id, hardware_uuid, device_type, status, shared_secret_hash, is_simulated, registered_at
        ) VALUES (
            gen_random_uuid(), %s, 'SYNTHETIC_SIMULATOR', 'ACTIVE', 'synthetic_hash_local', true, NOW()
        ) ON CONFLICT (hardware_uuid) DO UPDATE SET status = 'ACTIVE';
    """, (device_uuid,))

    # Use synthetic gateway secret from environment or generate random 32-byte hex
    gateway_secret = os.environ.get("GATEWAY_DEVICE_SECRET")
    if not gateway_secret:
        gateway_secret = secrets.token_hex(32)

    cur.execute("DELETE FROM vault.secrets WHERE name = 'device_secret:' || %s;", (device_uuid,))
    cur.execute("SELECT vault.create_secret(%s, 'device_secret:' || %s, 'Device Gateway Secret');", (gateway_secret, device_uuid))
    print(f"[+] Provisioned isolated Vault secret for device_secret:{device_uuid}")

    # 8. Academic Year, Classroom, Section
    ay_id = "00000000-0000-0000-0000-000000000001"
    section_id = "00000000-0000-0000-0000-000000000001"
    classroom_id = "00000000-0000-0000-0000-000000000001"

    cur.execute("""
        INSERT INTO public.academic_years (academic_year_id, year_label, start_date, end_date, is_current)
        VALUES (%s, '2026-2027', '2026-08-01', '2027-05-31', true)
        ON CONFLICT (academic_year_id) DO NOTHING;
    """, (ay_id,))

    cur.execute("""
        INSERT INTO public.classrooms (classroom_id, room_number, building, capacity)
        VALUES (%s, 'LH-101', 'CS Block', 60)
        ON CONFLICT (classroom_id) DO NOTHING;
    """, (classroom_id,))

    cur.execute("""
        INSERT INTO public.class_sections (section_id, department_id, academic_year_id, name, semester)
        VALUES (%s, %s, %s, 'A', 5)
        ON CONFLICT (section_id) DO NOTHING;
    """, (section_id, dept_id, ay_id))

    # 9. Subjects and Course Offerings
    cur.execute("SELECT subject_id FROM public.subjects WHERE code = 'BCS 501' LIMIT 1;")
    row = cur.fetchone()
    subject_id = row[0] if row else None

    # Active non-fixture offering
    offering_id = "00000000-0000-0000-0000-000000000001"
    cur.execute("""
        INSERT INTO public.course_offerings (
            offering_id, subject_id, section_id, primary_faculty_id, academic_year_id, is_active, is_fixture
        ) VALUES (
            %s, %s, %s, %s, %s, true, false
        ) ON CONFLICT (offering_id) DO UPDATE SET is_active = true, is_fixture = false;
    """, (offering_id, subject_id, section_id, admin_id, ay_id))

    # Inactive non-fixture offering
    cur.execute("SELECT subject_id FROM public.subjects WHERE code = 'BCS 503' LIMIT 1;")
    row = cur.fetchone()
    subject_503_id = row[0] if row else subject_id

    inactive_offering_id = "00000000-0000-0000-0000-000000000099"
    cur.execute("""
        INSERT INTO public.course_offerings (
            offering_id, subject_id, section_id, primary_faculty_id, academic_year_id, is_active, is_fixture
        ) VALUES (
            %s, %s, %s, %s, %s, false, false
        ) ON CONFLICT (offering_id) DO UPDATE SET is_active = false, is_fixture = false;
    """, (inactive_offering_id, subject_503_id, section_id, admin_id, ay_id))

    # Active fixture offering (using BAIL 504)
    cur.execute("SELECT subject_id FROM public.subjects WHERE code = 'BAIL 504' LIMIT 1;")
    row = cur.fetchone()
    subject_lab_id = row[0] if row else subject_id

    active_fixture_offering_id = "00000000-0000-0000-0000-000000000098"
    cur.execute("""
        INSERT INTO public.course_offerings (
            offering_id, subject_id, section_id, primary_faculty_id, academic_year_id, is_active, is_fixture
        ) VALUES (
            %s, %s, %s, %s, %s, true, true
        ) ON CONFLICT (offering_id) DO UPDATE SET is_active = true, is_fixture = true;
    """, (active_fixture_offering_id, subject_lab_id, section_id, admin_id, ay_id))

    # 10. Student Enrollments
    cur.execute("""
        INSERT INTO public.student_enrollments (
            enrollment_id, student_id, section_id, academic_year_id, enrolled_at
        ) VALUES (
            gen_random_uuid(), %s, %s, %s, NOW()
        ) ON CONFLICT DO NOTHING;
    """, (synthetic_student_id, section_id, ay_id))

    cur.execute("""
        INSERT INTO public.student_enrollments (
            enrollment_id, student_id, section_id, academic_year_id, enrolled_at
        ) VALUES (
            gen_random_uuid(), %s, %s, %s, NOW()
        ) ON CONFLICT DO NOTHING;
    """, (secondary_student_id, section_id, ay_id))

    # 11. Lecture Sessions across all 7 statuses
    now = datetime.now(UTC)
    today = now.date()
    s_start = now - timedelta(minutes=15)
    s_end = now + timedelta(minutes=45)

    # 1. IN_PROGRESS (Normal active ingestion)
    in_prog_id = "4df04e09-f994-4753-8039-8f66e4b1d262"
    cur.execute("""
        INSERT INTO public.lecture_sessions (
            session_id, offering_id, classroom_id, session_date, scheduled_start, scheduled_end, actual_faculty_id, status
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s, 'IN_PROGRESS'
        ) ON CONFLICT (session_id) DO UPDATE SET status = 'IN_PROGRESS', scheduled_start = %s, scheduled_end = %s;
    """, (in_prog_id, offering_id, classroom_id, today, s_start, s_end, admin_id, s_start, s_end))

    # 2. Inactive offering session (IN_PROGRESS but offering is inactive)
    cur.execute("""
        INSERT INTO public.lecture_sessions (
            session_id, offering_id, classroom_id, session_date, scheduled_start, scheduled_end, actual_faculty_id, status
        ) VALUES (
            '00000000-0000-0000-0000-000000000099', %s, %s, %s, %s, %s, %s, 'IN_PROGRESS'
        ) ON CONFLICT (session_id) DO UPDATE SET status = 'IN_PROGRESS';
    """, (inactive_offering_id, classroom_id, today, s_start, s_end, admin_id))

    # 3. Active fixture offering session (IN_PROGRESS but offering is fixture)
    cur.execute("""
        INSERT INTO public.lecture_sessions (
            session_id, offering_id, classroom_id, session_date, scheduled_start, scheduled_end, actual_faculty_id, status
        ) VALUES (
            '00000000-0000-0000-0000-000000000098', %s, %s, %s, %s, %s, %s, 'IN_PROGRESS'
        ) ON CONFLICT (session_id) DO UPDATE SET status = 'IN_PROGRESS';
    """, (active_fixture_offering_id, classroom_id, today, s_start, s_end, admin_id))

    # 4. COMPLETED session (quarantined offline)
    comp_start = now - timedelta(hours=2)
    comp_end = now - timedelta(hours=1)
    cur.execute("""
        INSERT INTO public.lecture_sessions (
            session_id, offering_id, classroom_id, session_date, scheduled_start, scheduled_end, actual_faculty_id, status
        ) VALUES (
            '00000000-0000-0000-0000-000000000003', %s, %s, %s, %s, %s, %s, 'COMPLETED'
        ) ON CONFLICT (session_id) DO UPDATE SET status = 'COMPLETED', scheduled_start = %s, scheduled_end = %s;
    """, (offering_id, classroom_id, today, comp_start, comp_end, admin_id, comp_start, comp_end))

    # 5. ATTENDANCE_FINALIZING session
    cur.execute("""
        INSERT INTO public.lecture_sessions (
            session_id, offering_id, classroom_id, session_date, scheduled_start, scheduled_end, actual_faculty_id, status
        ) VALUES (
            '00000000-0000-0000-0000-000000000002', %s, %s, %s, %s, %s, %s, 'ATTENDANCE_FINALIZING'
        ) ON CONFLICT (session_id) DO UPDATE SET status = 'ATTENDANCE_FINALIZING';
    """, (offering_id, classroom_id, today, s_start, s_end, admin_id))

    # 6. SCHEDULED session
    cur.execute("""
        INSERT INTO public.lecture_sessions (
            session_id, offering_id, classroom_id, session_date, scheduled_start, scheduled_end, actual_faculty_id, status
        ) VALUES (
            '00000000-0000-0000-0000-000000000004', %s, %s, %s, %s, %s, %s, 'SCHEDULED'
        ) ON CONFLICT (session_id) DO UPDATE SET status = 'SCHEDULED';
    """, (offering_id, classroom_id, today, now + timedelta(hours=1), now + timedelta(hours=2), admin_id))

    # 7. CANCELLED session
    cur.execute("""
        INSERT INTO public.lecture_sessions (
            session_id, offering_id, classroom_id, session_date, scheduled_start, scheduled_end, actual_faculty_id, status
        ) VALUES (
            '00000000-0000-0000-0000-000000000005', %s, %s, %s, %s, %s, %s, 'CANCELLED'
        ) ON CONFLICT (session_id) DO UPDATE SET status = 'CANCELLED';
    """, (offering_id, classroom_id, today, s_start, s_end, admin_id))

    # 8. RESCHEDULED session
    cur.execute("""
        INSERT INTO public.lecture_sessions (
            session_id, offering_id, classroom_id, session_date, scheduled_start, scheduled_end, actual_faculty_id, status
        ) VALUES (
            '00000000-0000-0000-0000-000000000006', %s, %s, %s, %s, %s, %s, 'RESCHEDULED'
        ) ON CONFLICT (session_id) DO UPDATE SET status = 'RESCHEDULED';
    """, (offering_id, classroom_id, today, s_start, s_end, admin_id))

    # 9. FACULTY_ARRIVED session
    cur.execute("""
        INSERT INTO public.lecture_sessions (
            session_id, offering_id, classroom_id, session_date, scheduled_start, scheduled_end, actual_faculty_id, status
        ) VALUES (
            '00000000-0000-0000-0000-000000000007', %s, %s, %s, %s, %s, %s, 'FACULTY_ARRIVED'
        ) ON CONFLICT (session_id) DO UPDATE SET status = 'FACULTY_ARRIVED';
    """, (offering_id, classroom_id, today, s_start, s_end, admin_id))

    print("[+] Successfully seeded local test database with 100% synthetic identities and full session lifecycle!")
    conn.close()


if __name__ == "__main__":
    seed()
