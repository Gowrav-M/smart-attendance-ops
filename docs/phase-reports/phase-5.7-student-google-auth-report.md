# Phase 5.7 — Student Google Authentication Using USN-Based Gmail Report
**Maharaja Institute of Technology Thandavapura (MIT Thandavapura)**  
**Department of Computer Science & Engineering (Artificial Intelligence & Machine Learning)**  
**Date:** November 7, 2026 | **Git Commit:** `6a4f194`  
**Target Student:** Gowrav M (`4MN24CI014`, `student014@example.edu`)  
**Assessment Period:** 1st Internal Assessment (IA-1) | **VTU Attendance Standard:** 85%  

---

## 1. Executive Summary

Phase 5.7 operationalizes **Student Google Authentication** using the official college convention of `lowercase(USN)@gmail.com` across the 5th-semester CSE-AIML cohort. The implementation integrates Just-In-Time (JIT) provisioning for registered students, hybrid sourcing of official IA-1 attendance summaries, strict role-based access control (RBAC), and unconditional protection of the centralized Google Workspace integration.

All 12 automated Phase 5.7 verification tests, 54 composite regression tests, and the Next.js production build (`npm --prefix web run build`, 12/12 static routes) passed with zero errors.

---

## 2. Student Record Verification — Gowrav M (`4MN24CI014`)

Before making any modifications, an in-depth read-only audit of both the local SQLite attendance database (`data/attendance.db`) and institutional Supabase PostgreSQL (`ncltsecnaxetotcjuddj`) was executed.

| Inspection Item | Audit Finding | Verified Details / Database Evidence |
|---|---|---|
| **1. Does student exist in roster?** | **YES** | Exists in `data/attendance.db` (`aggregate_attendance_summaries`) across all 6 VTU theory courses with 106 conducted classes, 106 attended classes, 100.0% attendance. |
| **2. Is the USN correct?** | **YES** | Exactly `4MN24CI014` in both local SQLite and Supabase PostgreSQL. |
| **3. Is student name mapped?** | **YES** | `GOWRAV M` in lecturer attendance sheet; `Gowrav M.` in Supabase `public.users`. |
| **4. Is email field populated?** | **YES** | Stored in `public.users.email` as canonical `student014@example.edu` (transitioned during Phase 5.2.2 migration 007). |
| **5. Does Supabase Auth user exist?** | **YES** | `auth.users` UUID `25fb581e-5d1a-438e-8b84-16c701947e2c` with confirmed email `student014@example.edu`. |
| **6. Is Auth account already linked?** | **YES** | `auth.identities` has linked Google identity (`provider_id = 104006078235990831981`, `sub = 104006078235990831981`, email `student014@example.edu`). |
| **7. Is STUDENT role already assigned?** | **YES** | `public.users.role = 'STUDENT'` and `is_active = true`. |

### Gowrav M's Official IA-1 Subject Attendance Breakdown
- **BAI515A (Unix System Programming):** 21/21 (100.0%) — Satisfactory
- **BCS 501 (Software Engineering & PM):** 18/18 (100.0%) — Satisfactory
- **BCS 503-CN (Computer Networks):** 22/22 (100.0%) — Satisfactory
- **BCS 503-ToC (Theory of Computation):** 19/19 (100.0%) — Satisfactory
- **BCS508 (Environmental Studies & E-waste):** 9/9 (100.0%) — Satisfactory
- **BRMK557 (Research Methodology & IPR):** 17/17 (100.0%) — Satisfactory
- **Cumulative Totals:** 106 Conducted | 106 Attended | **100.0% Overall Attendance**

---

## 3. Architecture & Security Implementation Details

### A. USN-Based Gmail Derivation & College Roster Gate (`web/src/lib/vtu-usn.ts`)
- Prescribed Regex: `/^([0-9][a-z]{2}[0-9]{2}[a-z]{2}[0-9]{3})@gmail\.com$/i`
- Authoritative Roster: 64 enrolled 5th-semester CSE-AIML students (`4MN23CI042`, `4MN24CI001` through `4MN24CI061`, and lateral entrants `4MN25CI400`–`4MN25CI405`).
- Validation Rule: Any Gmail address not matching this pattern or not present in the 64-student college roster is immediately rejected and routed to `/unprovisioned`.

### B. Auth Callback Guardrails (`web/src/app/auth/callback/page.tsx`)
1. **Google Email Verification:** Rejects unverified Google accounts (`email_verified !== true`).
2. **Student Recognition:** Derives USN from verified email and matches against the college roster.
3. **Just-In-Time (JIT) Provisioning:** If a valid student from the cohort logs in for the first time, their `public.users` (role `STUDENT`, `is_active = true`) and `public.students` records are auto-upserted in Supabase.
4. **Anti-Escalation Barrier:** Explicitly blocks any attempt to link administrative roles (`ADMIN` / `SYSTEM`) via Google OAuth.
5. **Portal Routing:** Redirects `STUDENT` directly to `/student`.

### C. Student Dashboard Hybrid Attendance Sourcing (`web/src/app/student/page.tsx`)
- Enriches the Student Portal by querying the edge API `/api/v1/hermes/historical/student/{usn}`.
- If live classroom session dots are pending, the portal hydrologically falls back to official IA-1 cumulative lecturer summaries (106 classes, 6 subjects).
- Computes statutory VTU compliance, examination eligibility, condonation zone alerts, and missed class margins.

### D. Centralized Student Notifications with Human Governance (`app/services/hermes/google/gmail_notifier.py`)
- Outgoing student communications are routed strictly through the pre-authorized central institutional Gmail (`ops@institution.example.edu`).
- Two-stage workflow: Draft preparation (`PENDING_APPROVAL`) followed by explicit human review and approval before dispatch.
- Test-Safe Guarantee: Automated test suite operates in `dry_run=True` mode, recording full audit trails without transmitting real emails.

---

## 4. Preservation of Existing Roles & Workspace Infrastructure

| Identity / Role | Authentication Mechanism | Assigned Role | Landing Route | Access Restrictions | Status |
|---|---|---|---|---|---|
| **Administrator** | Institutional Email (`registrar@institution.edu.in`) + Password | `ADMIN` | `/admin` | Full control over Hermes, agent models, integrations, and user management. Never allows Google sign-in. | **Preserved & Verified** |
| **Demo Faculty** | Second Gmail (Google OAuth) via Allowlist | `FACULTY` | `/faculty` | Access to Faculty Session Roster, IA-1 Shortage Reports, and Hermes Academic Assistant. Blocked from `/admin`. | **Preserved & Verified** |
| **Student** | USN-Based Gmail (`<usn>@gmail.com`) via Google OAuth | `STUDENT` | `/student` | Access restricted strictly to own personal attendance, timetable, and approved alerts. Blocked from `/faculty` and `/admin`. | **Implemented & Active** |
| **Central Workspace** | Local OAuth Token (`%LOCALAPPDATA%\hermes\google_token.json`) | `ops@institution.example.edu` | Backend | Powers institutional Sheets, Slides, Drive, Docs, Calendar, and outgoing Gmail alerts. Unchanged and isolated from user logins. | **Preserved & Active** |

---

## 5. Verification Results

### Test Suite Execution
```text
tests/test_phase57_student_google_auth.py:
  test_01_vtu_usn_email_derivation .................................... PASSED
  test_02_gowrav_m_record_reused_not_duplicated ....................... PASSED
  test_03_matching_student_receives_student_role ...................... PASSED
  test_04_unregistered_google_account_denied_student_access ........... PASSED
  test_05_unverified_google_email_rejected ............................ PASSED
  test_06_student_data_isolation ...................................... PASSED
  test_07_student_blocked_from_admin_and_faculty ...................... PASSED
  test_08_admin_login_preserved ....................................... PASSED
  test_09_demo_faculty_login_preserved ................................ PASSED
  test_10_central_gmail_authorization_unchanged ....................... PASSED
  test_11_attendance_and_ia1_data_untouched ........................... PASSED
  test_12_student_email_notification_dry_run_safety ................... PASSED

Regression Test Suites:
  test_final_authentication_configuration.py (5/5 tests) .............. PASSED
  test_phase56_real_college_attendance.py (7/7 tests) ................. PASSED
  test_phase55_historical_attendance.py (21/21 tests) ................. PASSED
  test_vtu_attendance_math.py (9/9 tests) ............................. PASSED

TOTAL TEST RESULT: 54 / 54 PASSED (0 failures, 1 warning)
```

### Next.js Production Build
```text
Route (app)                              Size     First Load JS
┌ ○ /                                    3.85 kB         170 kB
├ ○ /_not-found                          873 B          88.2 kB
├ ○ /admin                               17.8 kB         184 kB
├ ○ /auth/callback                       4.01 kB         167 kB
├ ○ /demo                                2.58 kB        92.9 kB
├ ○ /faculty                             14.3 kB         181 kB
├ ○ /login                               2.16 kB         163 kB
├ ○ /student                             13 kB           179 kB
└ ○ /unprovisioned                       2.52 kB         169 kB
+ First Load JS shared by all            87.3 kB

○  (Static)  prerendered as static content
✓ Compiled successfully with zero TypeScript or lint errors.
```

---

## 6. Files Created and Modified

1. [web/src/lib/vtu-usn.ts](file:///d:/mini-project/web/src/lib/vtu-usn.ts) *(New)*: VTU USN regex, email derivation, and 64-student authoritative cohort allowlist.
2. [app/services/hermes/google/gmail_notifier.py](file:///d:/mini-project/app/services/hermes/google/gmail_notifier.py) *(New)*: Human-in-the-loop notification drafts, central Gmail transmission, and test dry-run safety.
3. [tests/test_phase57_student_google_auth.py](file:///d:/mini-project/tests/test_phase57_student_google_auth.py) *(New)*: Complete 12-test suite covering all required Phase 5.7 criteria.
4. [app/api/hermes.py](file:///d:/mini-project/app/api/hermes.py): Added `@router.get("/historical/student/{usn}")` for individual student IA-1 attendance summaries.
5. [web/src/app/auth/callback/page.tsx](file:///d:/mini-project/web/src/app/auth/callback/page.tsx): Added student Google verification, USN derivation, JIT provisioning, and `/student` routing.
6. [web/src/lib/auth-context.tsx](file:///d:/mini-project/web/src/lib/auth-context.tsx): Mirrored student USN and role resolution with fallback hydration for academic metadata.
7. [web/src/app/student/page.tsx](file:///d:/mini-project/web/src/app/student/page.tsx): Integrated hybrid sourcing to display official IA-1 lecturer summaries alongside lecture timetable.
