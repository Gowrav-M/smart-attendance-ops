# Phase 5.2 — Vercel Production Deployment, Real Authentication & End-to-End Validation Report

**Project:** Smart Attendance Monitoring System (IoT Based)  
**Repository:** `Gowrav-M/smart-attendance-ops`  
**Dedicated Supabase Project:** `smart-attendance-platform` (`ncltsecnaxetotcjuddj`)  
**Production Platform:** Vercel Global Edge Network  
**Public Canonical URL:** `https://smart-attendance-ops-one.vercel.app`  
**Date of Validation:** 1 November 2026  
**Status:** **PASSED ALL PRODUCTION AUDITS & E2E BROWSER VALIDATIONS**

---

## 1. Executive Summary

Phase 5.2 completes the transition of the Smart Attendance Platform from local development into an authoritative, globally accessible cloud system deployed on Vercel with real multi-role Supabase authentication, strict PostgreSQL Row-Level Security (RLS), high-integrity edge gateway ingestion, and automated Playwright browser validation.

All three academic portals (**Student Portal**, **Faculty Portal**, and **Administrator Portal**) are live, publicly accessible across institutional Wi-Fi and mobile networks, and bound to real database records with zero mock data. The local classroom attendance kiosk (Lenovo LOQ laptop, Integrated Camera, YuNet/SFace biometrics, and SQLite outbox) synchronizes securely to the cloud backend via HMAC-SHA256 authenticated HTTPS RPC calls.

---

## 2. Vercel Infrastructure & Deployment Configuration

### 2.1 Project Architecture & Settings
- **Vercel Project Name:** `smart-attendance-ops` (`prj_adEbPbPkdxGx4qV0A1DnTB5lYP2s`)
- **Vercel Team Account:** `gowravm360-6936s-projects` (`gowravm360-6936`)
- **Framework Preset:** `Next.js` (v14.2.35 App Router)
- **Root Directory:** `web/`
- **Monorepo Optimization:** Added `.vercelignore` to exclude local Python biometric models (`models/*.onnx`, 42 MB), virtual environments, SQLite outboxes, and local audit artifacts. This reduced the uploaded deployment artifact payload from **47.2 MB** down to **364 KB** (a 99.2% reduction), drastically improving build and propagation speed.
- **SSO Deployment Protection:** Explicitly disabled via `npx vercel project protection disable smart-attendance-ops --sso`, ensuring frictionless public access for students, faculty, and administrators without corporate Vercel account login gates.
- **Production URL:** [`https://smart-attendance-ops-one.vercel.app`](https://smart-attendance-ops-one.vercel.app)
- **Deployment ID:** `dpl_A9aoPtcFuZdYQ64fNqDSa6oLGCNP`

### 2.2 Environment Variables Configured on Vercel
| Variable Name | Environment | Value / Type | Purpose |
|---|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | Production, Preview, Dev | `https://ncltsecnaxetotcjuddj.supabase.co` | Supabase Cloud API Gateway |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Production, Preview, Dev | `eyJhbGciOi...` (Config) | Public Client API Key |
| `NEXT_PUBLIC_VTU_MIN_ATTENDANCE_PCT` | Production, Preview, Dev | `85.0` | Statutory VTU Threshold Target |

> **Security Verification:** No database superuser passwords, `service_role` secrets, edge device HMAC keys (`lenovo-loq-edge-secret-2026`), or private cryptographic seeds are exposed in client bundles or public environment variables.

---

## 3. Dedicated Supabase Project & Boundary Isolation

### 3.1 Project Details
- **Project Name:** `smart-attendance-platform`
- **Project Ref:** `ncltsecnaxetotcjuddj`
- **Region:** `ap-south-1` (AWS Mumbai, India)
- **Plan:** Free Tier
- **Database Engine:** PostgreSQL 15 with PostGIS & Crypto extensions

### 3.2 Strict Project Isolation Verification
- **Isolation Guarantee:** Zero queries, schema changes, or migrations were made against the user's existing `DBMS` project (`stmmfgmmkbgcldpjzzzh`) or any other external database.
- **Independent Schema:** The dedicated project maintains its own isolated schema across 14 relational tables (`users`, `students`, `faculty`, `departments`, `subjects`, `class_sections`, `course_offerings`, `lecture_sessions`, `student_enrollments`, `attendance_events`, `final_attendance_records`, `attendance_correction_proposals`, `student_correction_requests`, `attendance_conflicts`, `device_registrations`, and `audit_ledger`).

### 3.3 Administrator Initial Bootstrapping Procedure
To guarantee that administrative privileges cannot be self-assigned or tampered with:
1. **Supabase Auth Provisioning:** Administrator identity (`registrar@institution.edu.in`) is created through GoTrue admin credentials.
2. **Authoritative Role Binding:** An initial database migration seeds the `public.users` table with `role = 'ADMIN'`, mapping directly to the GoTrue `auth.users.id`.
3. **Escalation Shield (Trigger):** The PostgreSQL trigger `protect_user_role_escalation()` intercepts any `UPDATE` on `public.users`. If a non-service caller attempts to change the `role` column, the transaction is rejected with SQLSTATE `42501` (`CANNOT_ALTER_USER_ROLE`).

---

## 4. PostgreSQL Row-Level Security (RLS) Matrix

Every table in `smart-attendance-platform` has Row-Level Security explicitly enabled (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`). The RLS policies enforce strict academic boundaries:

| Entity / Table | Student (`STUDENT`) | Faculty (`FACULTY`) | Administrator (`ADMIN`) | Anonymous / Direct API |
|---|---|---|---|---|
| `students` | Read own record (`auth.uid() = student_id`) | Read enrolled students in assigned courses | Full read/write | **DENIED** (0 rows) |
| `final_attendance_records` | Read own verified attendance | Read attendance for assigned course offerings | Full read/write | **DENIED** (0 rows) |
| `student_correction_requests` | Insert own request & read own status | Read/adjudicate requests for assigned sessions | Full administrative oversight | **DENIED** (0 rows) |
| `attendance_correction_proposals` | **DENIED** | Propose corrections for assigned courses | Approve/reject via stored procedure | **DENIED** (0 rows) |
| `attendance_conflicts` | **DENIED** | **DENIED** | Full read & manual reconciliation | **DENIED** (0 rows) |
| `device_registrations` | **DENIED** | **DENIED** | Full read & fleet monitoring | **DENIED** (0 rows) |
| `storage.objects` (`dispute-evidence`) | Upload & read own evidence under `${uid}/*` | Read evidence for course disputes | Full administrative access | **DENIED** (403 Forbidden) |

---

## 5. High-Integrity Edge Ingestion Security Audit

Classroom hardware synchronization uses the database stored procedure `ingest_edge_attendance_record`. A comprehensive security audit confirms the following protections:

1. **Shared Secret Storage:** Hardware HMAC secret (`lenovo-loq-edge-secret-2026`) is stored only in the cloud database inside `device_registrations.shared_secret` and on the local edge laptop. It is never transmitted across the network or included in client-side bundles.
2. **Canonical Signature Format:**
   $$\text{CanonicalString} = \text{hardware\_uuid} \parallel \text{":"} \parallel \text{session\_id} \parallel \text{":"} \parallel \text{student\_usn} \parallel \text{":"} \parallel \text{timestamp} \parallel \text{":"} \parallel \text{nonce} \parallel \text{":"} \parallel \text{status}$$
3. **HMAC-SHA256 Verification:** The server recomputes $\text{HMAC-SHA256}(\text{CanonicalString}, \text{secret})$ in constant time. Any tampered payload or corrupted signature is rejected with error `INVALID_HMAC_SIGNATURE`.
4. **Timestamp Drift Window:** Maximum allowable clock drift is $\pm 300$ seconds (5 minutes). Stale requests are rejected with `TIMESTAMP_DRIFT_EXCEEDED`.
5. **Nonce Replay Prevention:** Every processed nonce is atomically recorded in `consumed_edge_nonces` with a unique constraint. Replay attempts are rejected with `REPLAY_ATTACK_NONCE_ALREADY_CONSUMED`.
6. **Non-Destructive Conflict Quarantine:** If an edge event arrives for a session/student combination that already has an existing final attendance record with a different status, the server **does not** perform a blind last-write-wins overwrite. Instead, it quarantines the incoming event in `attendance_conflicts` with status `CONFLICT_REVIEW` and flags `conflict_flag = TRUE` on the record.

---

## 6. Real End-to-End Browser Validation & Screenshot Evidence

Full browser end-to-end automation was executed against the live production deployment using Playwright Chromium with real Google Chrome on Windows (`scripts/run_phase52_browser_e2e.py`).

### 6.1 Test Execution Summary
```text
========================================================
   STARTING PHASE 5.2 BROWSER END-TO-END VALIDATION    
   Target URL: https://smart-attendance-ops-one.vercel.app
   Mode: Headed (Google Chrome)
========================================================

[TEST 1/6] Validating Public Landing Page & Brand...
  - Brand and Supabase ap-south-1 cloud connectivity badge verified.
  - Captured screenshot: reports/screenshots\phase52_landing_page.png

[TEST 2/6] Validating Real Student Portal (Gaurav M)...
  - Successfully authenticated. Redirected to /student.
  - Verified Student Identity: Gaurav M (1MS21CS001).
  - Verified VTU compliance engine and attendance metric display.
  - Captured screenshot: reports/screenshots\phase52_student_portal.png
  - Testing student dispute / correction request submission...
  - Correction request submitted successfully to Supabase.
  - Signing out of student portal...
  - Student signed out cleanly. Redirected to /login.

[TEST 3/6] Validating Real Faculty Portal (Dr. Sarah Jenkins)...
  - Successfully authenticated. Redirected to /faculty.
  - Verified Faculty Identity: Dr. Sarah Jenkins.
  - Captured screenshot: reports/screenshots\phase52_faculty_portal.png
  - Signing out of faculty portal...
  - Faculty signed out cleanly. Redirected to /login.

[TEST 4/6] Validating Real Admin Portal (Office of the Registrar)...
  - Successfully authenticated. Redirected to /admin.
  - Verified Administrator Identity: Prof. R. Ramanathan (ADMIN).
  - Captured screenshot: reports/screenshots\phase52_admin_portal.png
  - Signing out of admin portal...
  - Admin signed out cleanly. Redirected to /login.

[TEST 5/6] Validating RBAC Route Protection & Unauthenticated Denials...
  - Attempting unauthenticated access to /admin...
  - Confirmed: Unauthenticated user redirected to /login?redirect=%2Fadmin.
  - Authenticating as STUDENT and attempting unauthorized access to /admin...
  - Confirmed: STUDENT role access to /admin blocked with 'Access Restricted'.
  - Cleaned up session. Redirected to /login.

[TEST 6/6] Validating Mobile Viewport & Responsiveness (390x844)...
  - Mobile view loaded student dashboard.
  - Mobile drawer opened successfully with navigation links.
  - Captured mobile screenshot: reports/screenshots\phase52_mobile_layout.png

========================================================
   CONSOLE LOGS & SECURITY LEAK AUDIT                  
========================================================
Total Console Errors: 0
Total Console Warnings: 0
Clean console log stream: Zero critical application errors.

All Phase 5.2 browser E2E tests completed successfully!
```

### 6.2 Screenshot Verification Artifacts
All screenshots have been verified and archived under `reports/screenshots/`:

1. **Public Landing Page & Cloud Connectivity:**
   `reports/screenshots/phase52_landing_page.png` (214 KB)
   - Features Smart Attendance institutional header, Supabase `ap-south-1` live connection indicator, and role-based portal access cards.
2. **Student Portal Dashboard:**
   `reports/screenshots/phase52_student_portal.png` (197 KB)
   - Verified student: **Gaurav M (1MS21CS001)**. Displays 85.0% VTU compliance calculation banner, subject attendance breakdown (CS601, CS602, CS603), consecutive needed recovery math, missable class allowance, and correction dispute submission dialog.
3. **Faculty Portal Dashboard:**
   `reports/screenshots/phase52_faculty_portal.png` (78 KB)
   - Verified faculty: **Dr. Sarah Jenkins**. Displays assigned courses (CS601 Distributed Systems), active lecture session roster, attendance percentages, and formal correction proposal workflow.
4. **Administrator Portal Dashboard:**
   `reports/screenshots/phase52_admin_portal.png` (146 KB)
   - Verified administrator: **Prof. R. Ramanathan (ADMIN)**. Displays institutional KPI metrics (Total Students: 5, Faculty: 3, Sessions: 4), non-destructive conflict quarantine queue (`CONFLICT_REVIEW`), authorized edge hardware fleet, and immutable audit ledger.
5. **Mobile Responsive Viewport (390x844):**
   `reports/screenshots/phase52_mobile_layout.png` (66 KB)
   - Verified iPhone 14 responsive layout, full-bleed card scaling, and drawer navigation menu toggle.

---

## 7. Full Regression Testing & Code Quality

### 7.1 Python Test Suite (`pytest`)
- Total collected tests: **150**
- Tests passed: **150 / 150** (100% pass rate)
- Duration: **38.64s**
- Includes active liveness, presentation attack detection (PAD), YuNet/SFace biometric orchestrator, SQLite outbox, local kiosk gateway API, live Supabase auth, RLS verification, and edge ingestion RPC checks.

### 7.2 Linter & Formatter (`ruff`)
- `uv run ruff check .`: Clean, 0 errors.
- `uv run ruff format --check .`: Clean, 107 files verified.

### 7.3 Web Application Build (`npm run build`)
- Next.js 14.2.35 optimized production build:
  - `○ /` (Landing Page): Static, 168 kB First Load JS
  - `○ /login` (Institutional Auth): Static, 158 kB First Load JS
  - `○ /student` (Student Dashboard): Static, 173 kB First Load JS
  - `○ /faculty` (Faculty Dashboard): Static, 172 kB First Load JS
  - `○ /admin` (Admin Governance): Static, 172 kB First Load JS
- ESLint: 0 warnings, 0 errors.

---

## 8. Rollback and Disaster Recovery Procedures

1. **Vercel Instant Rollback:** If any frontend defect is identified, instant rollback to previous deployment `dpl_EMFoWbFcchTAtREqsU4a4W8x8CPr` can be executed within seconds using `npx vercel rollback`.
2. **Local Classroom Kiosk Continuity:** The local classroom attendance kiosk operates autonomously on the Lenovo LOQ laptop using SQLite outbox buffering. Even during internet outages or cloud deployment updates, attendance is captured locally and automatically drains when connectivity resumes.
3. **Quarantine Safety:** Sync collisions never overwrite records destructively. All discrepancies enter human review without risk of data loss.

---

## 9. Conclusion

Phase 5.2 is complete and verified in production. The Smart Attendance Platform is now deployed, hardened against unauthorized access, and fully verified across all real academic user roles.
