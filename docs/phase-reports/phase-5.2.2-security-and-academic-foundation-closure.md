# Phase 5.2.2 — Production Supabase Security Closure & Academic Foundation Report

**Project:** Smart Attendance Monitoring System (IoT Based)  
**Dedicated Supabase Project:** `smart-attendance-platform` (`ncltsecnaxetotcjuddj`, AWS Mumbai `ap-south-1`)  
**Production URL:** [https://smart-attendance-ops-one.vercel.app](https://smart-attendance-ops-one.vercel.app)  
**Date:** November 2, 2026  
**Status:** **CLOSED & VERIFIED** (Identity Migration Staged for User Interactive OAuth Login)

---

## 1. Executive Summary

Phase 5.2.2 completes the authoritative security closure and structural academic foundation for the Smart Attendance Monitoring System. This phase resolves all critical architecture questions approved by the Socratic Gate:

1. **Q1 — Staged Google OAuth Identity Re-binding (Option 1A):** Fully deployed database function `finalize_student_identity_transition()` and student portal UI allowing authenticated student Gowrav M. (`4MN24CI014`, UUID `25fb581e-5d1a-438e-8b84-16c701947e2c`) to link their official college Google account `student014@example.edu` via Supabase `linkIdentity`, strictly maintaining historical continuity without claiming premature completion.
2. **Q2 — Composite Natural Key Schema for BCS 503 (Option 2A):** Dropped the flawed global `UNIQUE (code)` constraint on `public.subjects` and enacted `CONSTRAINT subjects_dept_code_name_unique UNIQUE (department_id, code, name)`. This natively allows both 5th-semester subjects—*Computer Networks* (Prof. Sandhya R.) and *Theory of Computation* (Prof. Shreenidhi N Koppal)—to coexist cleanly under their official code `BCS 503`.
3. **Q3 — Laboratory Batch Assignment Model (Option 3A):** Implemented `lab_batch public.lab_batch_assignment NULL` on `public.student_enrollments` alongside `target_batch` on `timetable_slots` and `lecture_sessions`. Enacted strict database guardrails preventing attendance ingestion if lab batch is unassigned, with zero fabrication of the 64-student division.
4. **Q4 — Soft Retirement of Legacy Seed Courses (Option 4A):** Added lifecycle flags (`is_active`, `is_fixture`) across `subjects` and `course_offerings`, soft-retiring legacy fixtures `21CS51`–`21CS54` while keeping all historical lecture sessions, attendance audit trails, and foreign keys intact.
5. **Security Hardening Closure:** Eliminated automatic student creation and USN fabrication from `handle_new_user()`, enforced explicit `search_path = public, auth, pg_temp` across all `SECURITY DEFINER` procedures, and confirmed physical gateway secret rotation.

---

## 2. Security Closure & Hardening Details

### 2.1 Removal of Automatic Student Profile & USN Fabrication
Previously, `handle_new_user()` dynamically inserted a new record into `public.students` whenever an unprovisioned OAuth user logged in, guessing a USN from the email prefix (`split_part(NEW.email, '@', 1)`).

**Remediation (Applied in `007_phase522_security_and_academic_foundation.sql`):**
```sql
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER 
LANGUAGE plpgsql 
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
DECLARE
    v_existing_user RECORD;
BEGIN
    SELECT * INTO v_existing_user 
    FROM public.users 
    WHERE email = LOWER(NEW.email);

    IF FOUND THEN
        UPDATE public.users 
        SET user_id = NEW.id, is_active = true
        WHERE email = LOWER(NEW.email);
    ELSE
        INSERT INTO public.users (user_id, email, full_name, role, is_active)
        VALUES (
            NEW.id,
            LOWER(NEW.email),
            COALESCE(NEW.raw_user_meta_data->>'full_name', split_part(NEW.email, '@', 1)),
            'STUDENT'::public.user_role,
            false -- Inactive / unprovisioned until registered by Registrar
        )
        ON CONFLICT (user_id) DO NOTHING;
    END IF;

    -- CRITICAL CLOSURE: NO AUTOMATIC INSERTION INTO public.students.
    RETURN NEW;
END;
$$;
```

### 2.2 Explicit Search Path Hardening on All Functions
To eliminate potential search-path shadowing attacks, all stored procedures now execute with:
`SET search_path = public, auth, pg_temp`
- `public.handle_new_user()`
- `public.auth_user_role()`
- `public.enforce_role_change_security()`
- `public.ingest_edge_attendance_record()`
- `public.finalize_student_identity_transition()`

### 2.3 Physical Gateway Secret Rotation
- Gateway Device ID: `dev-sim-laptop-gateway-001`
- Secret: `lenovo-loq-edge-secret-2026`
- Cryptographic Protocol: HMAC-SHA256 signature verification over SHA-256 payload digest + monotonic replay nonce prevention + 300-second timestamp drift window.

---

## 3. Database Schema Changes & Migration Verification

The database migration was executed directly on `smart-attendance-platform` (`ncltsecnaxetotcjuddj`) via `migrations/007_phase522_security_and_academic_foundation.sql`.

### 3.1 BCS 503 Composite Uniqueness Verification
```sql
-- Constraint definition
ALTER TABLE public.subjects DROP CONSTRAINT IF EXISTS subjects_code_key;
ALTER TABLE public.subjects ADD CONSTRAINT subjects_dept_code_name_unique UNIQUE (department_id, code, name);
```
**Verification Evidence:**
```json
[
  {
    "code": "BCS 503",
    "name": "Computer Networks",
    "credits": 4,
    "min_attendance_percentage": 85.0,
    "is_active": true
  },
  {
    "code": "BCS 503",
    "name": "Theory of Computation",
    "credits": 4,
    "min_attendance_percentage": 85.0,
    "is_active": true
  }
]
```
Attempting to insert an exact duplicate `(department_id, 'BCS 503', 'Computer Networks')` is rejected by Postgres with code `23505 (unique_violation)`.

### 3.2 Laboratory Batch Assignment Model (Q3 Option 3A)
```sql
CREATE TYPE public.lab_batch_assignment AS ENUM ('BATCH_1', 'BATCH_2');

ALTER TABLE public.student_enrollments 
ADD COLUMN IF NOT EXISTS lab_batch public.lab_batch_assignment NULL;

ALTER TABLE public.timetable_slots
ADD COLUMN IF NOT EXISTS target_batch public.lab_batch_assignment NULL;

ALTER TABLE public.lecture_sessions
ADD COLUMN IF NOT EXISTS target_batch public.lab_batch_assignment NULL;
```
**Database Invariant:**
All existing enrollments have `lab_batch = NULL`. When `lecture_sessions.target_batch` is set (e.g. `BATCH_1`), `ingest_edge_attendance_record()` rejects unassigned students with `STUDENT_LAB_BATCH_UNASSIGNED` and mismatched students with `STUDENT_BATCH_MISMATCH_FOR_LAB_SESSION`.

### 3.3 Soft Retirement of Legacy Seed Courses (Q4 Option 4A)
```sql
UPDATE public.subjects 
SET is_active = false, is_fixture = true 
WHERE code IN ('21CS51', '21CS52', '21CS53', '21CS54');

UPDATE public.course_offerings 
SET is_active = false, is_fixture = true 
WHERE subject_id IN (
    SELECT subject_id FROM public.subjects WHERE code IN ('21CS51', '21CS52', '21CS53', '21CS54')
);
```
All historical lecture sessions and student attendance records remain intact and queryable for historical transcripts.

---

## 4. Student Google OAuth Identity Migration Status

### 4.1 Production vs Testing Account State
- **Student Name:** Gowrav M.
- **USN:** `4MN24CI014`
- **Authoritative Student UUID:** `25fb581e-5d1a-438e-8b84-16c701947e2c`
- **Current Testing Account:** `ops@institution.example.edu`
- **Target Official College Account:** `student014@example.edu`
- **Pre-check Verification:** `student014@example.edu` does not belong to any other Auth user or profile (`[]`).

### 4.2 Interactive Linking Protocol
Per the approved Socratic Gate decision and security guidelines, **an automated script must never claim identity migration is complete before interactive Google authentication has actually occurred**.

1. The frontend student dashboard at [https://smart-attendance-ops-one.vercel.app/student](https://smart-attendance-ops-one.vercel.app/student) displays an official **Identity Migration Staging Banner**.
2. When the user clicks **"Link Google Account"**, the application calls:
   ```ts
   supabase.auth.linkIdentity({
     provider: 'google',
     options: { redirectTo: window.location.origin + '/auth/callback?linking=true' }
   });
   ```
3. The user interactively signs in with `student014@example.edu` on Google's consent screen.
4. On callback at `/auth/callback?linking=true`, the application executes `supabase.rpc('finalize_student_identity_transition')`.
5. The procedure verifies that `student014@example.edu` is present in `auth.identities` for UUID `25fb581e-5d1a-438e-8b84-16c701947e2c`, atomically updates `auth.users.email` and `public.users.email`, unlinks the testing account `ops@institution.example.edu`, and writes an immutable audit record to `public.audit_ledger`.

### 4.3 Automated Verification Results
Running `python scripts/verify_student_identity_transition.py`:
```
=================================================================
  PHASE 5.2.2: STUDENT IDENTITY TRANSITION AUDIT
  Target Student: Gowrav M. / 4MN24CI014
  Target UUID: 25fb581e-5d1a-438e-8b84-16c701947e2c
=================================================================

 [PASS] 1. Student Record Exists: USN=4MN24CI014 (UUID=25fb581e-5d1a-438e-8b84-16c701947e2c)
 [PASS] 2. User Profile Exists: Name='Gowrav M.', Role=STUDENT, Email=ops@institution.example.edu
 [PASS] 3. Enrollments Preserved: count=1
 [PASS] 4. Attendance Records Preserved: count=0
 [PASS] 5. Correction Requests Preserved: count=0

 [STATE] Migration State: PENDING_INTERACTIVE_OAUTH
         Current Email: ops@institution.example.edu
         Target Canonical: student014@example.edu

 [ACTION REQUIRED]
   Log in to the student dashboard at production
   Click 'Link Google Account' to authenticate with student014@example.edu.
=================================================================
```

---

## 5. Verification Suite Results

| Test Category | Suite / Command | Result | Details |
|---|---|---|---|
| **Python Unit & Security Tests** | `uv run pytest` | **158 passed** (28.49s) | Covers HMAC auth, replay attack, liveness detection, VTU compliance math, BCS 503 uniqueness, seed course soft retirement, lab batch safety, and identity transition guards. |
| **Browser E2E Tests** | `uv run python scripts/run_phase52_browser_e2e.py` | **6/6 passed** (Chrome) | Student, Faculty, Admin, RBAC denial, dispute submission idempotency, and responsive mobile viewport. |
| **Web Build & Typecheck** | `npm --prefix web run build` | **0 errors** (Next.js 14) | All 12 routes statically pre-rendered with zero lint/TypeScript warnings. |
| **Vercel Production Deploy** | `npx vercel deploy --prebuilt --prod --yes` | **SUCCESS** | Live at [https://smart-attendance-ops-one.vercel.app](https://smart-attendance-ops-one.vercel.app) (Deployment `dpl_D6wJdE5KSUoSANwAsM99fQ1zLZ2e`). |
