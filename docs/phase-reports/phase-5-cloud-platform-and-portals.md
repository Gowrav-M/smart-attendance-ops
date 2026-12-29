# Phase 5 Implementation Report: Smart Attendance Cloud Platform & Multi-Role Remote Portals

**Project:** Smart Attendance Monitoring System (IoT Based)  
**Repository:** `Gowrav-M/smart-attendance-ops`  
**Starting Commit:** `b6478f3`  
**Supabase Cloud Project:** `smart-attendance-platform` (Project Ref: `ncltsecnaxetotcjuddj`, Region: `ap-south-1` Mumbai)  
**Author:** AI Engineering Agent (Antigravity)  
**Date:** 01 November 2026  

---

## 1. Executive Summary

Phase 5 transitions the Smart Attendance Monitoring System from an edge-only classroom kiosk into a production-oriented, remotely accessible academic cloud platform. In accordance with the approved Socratic Gate architectural decisions, the cloud platform has been provisioned on an entirely new, dedicated Supabase project in India (`ap-south-1`), completely isolated from unrelated projects (`DBMS`).

A modern Next.js 14+ TypeScript monorepo application has been created in `web/` featuring three specialized academic portals:
1. **Student Portal (`/student`):** Live attendance breakdown, VTU statutory compliance intelligence ($x$ consecutive classes needed for 85%, $m$ safe misses), class schedule, and online attendance correction dispute filing.
2. **Faculty Portal (`/faculty`):** Course session rosters, real-time roll call verification, manual status overrides, absentee shortage watchlist, and dispute adjudication.
3. **Administrator Portal (`/admin`):** Institutional metrics, hardware edge gateway fleet health, immutable audit ledger, and the **Non-Destructive Conflict Quarantine Queue (`CONFLICT_REVIEW`)**.

The classroom attendance kiosk continues to run locally on the Lenovo LOQ laptop using FastAPI, YuNet face detection, and SFace recognition. Outbound HTTPS synchronization connects the edge SQLite WAL outbox to Supabase with device HMAC-SHA256 signatures, cryptographic replay nonces, and zero biometric leakage.

---

## 2. Infrastructure & Supabase Safety Audit

Prior to executing any cloud changes, an infrastructure audit confirmed:
- **Connected Organizations:** `wfmbvgettbteorclwsfy` ("MR.PERFECT").
- **Existing Projects Identified:**
  - `stmmfgmmkbgcldpjzzzh` (`DBMS`, `ap-northeast-2`) — **STRICTLY ISOLATED; ZERO READS/WRITES/MODIFICATIONS**.
  - `ivlsnpoezevvndfszgxq` (`Sustainable`, inactive) — Untouched.
  - `qkphraxiuocuueqqkvtx` (`personal-finance-ai`, inactive) — Untouched.
- **Dedicated Project Provisioned:**
  - Name: `smart-attendance-platform`
  - Reference: `ncltsecnaxetotcjuddj`
  - Region: `ap-south-1` (Mumbai, India)
  - Engine: PostgreSQL 17.11 on x86_64 Linux
  - Status: `ACTIVE_HEALTHY`
  - Cost: Free Tier ($0/month confirmed)

---

## 3. Cloud Architecture & Data Flow

```mermaid
flowchart TD
    subgraph Classroom_Edge_Gateway ["Classroom Edge Gateway (Lenovo LOQ)"]
        Cam["Physical Camera\n(DirectShow Integrated)"] --> Vision["YuNet + SFace\nBiometric Pipeline"]
        Vision --> StateMachine["Kiosk FSM\n(Awaiting -> Challenge -> Latched -> Recorded)"]
        StateMachine --> LocalDB[("SQLite WAL Outbox\n(edge_outbox.db)")]
        LocalDB --> SyncWorker["OutboxSyncWorker\n(Background Async Loop)"]
    end

    subgraph Outbound_Security ["Outbound Transport Security"]
        SyncWorker --> PrivacyFilter["Biometric Privacy Filter\n(Zero Embedding Guarantee)"]
        PrivacyFilter --> Signer["Device HMAC Signer\n(Timestamp + Nonce)"]
        Signer --> HTTPSClient["CloudSupabaseClient\n(HTTPS PostgREST API)"]
    end

    subgraph Supabase_Cloud ["Dedicated Cloud Platform (ap-south-1)"]
        HTTPSClient --> ReplayCheck["Ingested Nonces Store"]
        ReplayCheck --> ConflictGate{"Collision Check\n(session, student)"}
        ConflictGate -- "No Conflict" --> FinalRecords[("final_attendance_records\n(SYNCED)")]
        ConflictGate -- "Collision Detected" --> Quarantine[("attendance_conflicts\n(CONFLICT_REVIEW)")]
        FinalRecords --> RLS["Postgres Row Level Security (RLS)"]
        Quarantine --> RLS
    end

    subgraph NextJS_Portals ["Remote Academic Web Application (web/)"]
        RLS --> StudentPortal["Student Portal\n(/student)\nVTU Intelligence & Disputes"]
        RLS --> FacultyPortal["Faculty Portal\n(/faculty)\nRoster & Adjudication"]
        RLS --> AdminPortal["Admin Portal\n(/admin)\nConflict Reconciliation"]
    end
```

---

## 4. Academic Database Schema & Migrations

The database schema was applied to `smart-attendance-platform` via:
- `migrations/002_academic_cloud_platform.sql`: Core academic entities, timetables, attendance, conflicts, disputes, audit ledger, and RLS policies.
- `migrations/003_secure_remaining_tables.sql`: Hardened RLS across remaining internal tables.
- `migrations/004_public_course_directory.sql`: Permitted public directory reads for student course discovery.

### Summary of Tables (18 Tables, 100% RLS Enabled)

| Table Name | Purpose | RLS Status | Primary Key |
|---|---|---|---|
| `public.departments` | Academic departments (e.g. CSE) | Enabled | `department_id (UUID)` |
| `public.academic_years` | Academic calendar windows | Enabled | `academic_year_id (UUID)` |
| `public.class_sections` | Year/semester sections (e.g. 5A) | Enabled | `section_id (UUID)` |
| `public.classrooms` | Physical lecture rooms & capacities | Enabled | `classroom_id (UUID)` |
| `public.users` | Academic user profiles linked to `auth.users` | Enabled | `user_id (UUID)` |
| `public.students` | Student USN, roll numbers & department | Enabled | `student_id (UUID)` |
| `public.faculty` | Faculty designations & employee codes | Enabled | `faculty_id (UUID)` |
| `public.student_enrollments` | Student-to-section mappings | Enabled | `enrollment_id (UUID)` |
| `public.subjects` | Curriculum courses with min attendance % | Enabled | `subject_id (UUID)` |
| `public.course_offerings` | Subject assignment to faculty & section | Enabled | `offering_id (UUID)` |
| `public.timetable_slots` | Weekly recurring timetable slots | Enabled | `slot_id (UUID)` |
| `public.lecture_sessions` | Concrete dated lecture session instances | Enabled | `session_id (UUID)` |
| `public.device_registrations` | Authorized edge hardware devices | Enabled | `device_id (UUID)` |
| `public.ingested_nonces` | Replay protection nonce store | Enabled | `(device_uuid, nonce)` |
| `public.final_attendance_records` | Authoritative session attendance | Enabled | `record_id (UUID)` |
| `public.attendance_conflicts` | Non-destructive conflict quarantine queue | Enabled | `conflict_id (UUID)` |
| `public.student_correction_requests` | Student dispute claims and adjudication | Enabled | `request_id (UUID)` |
| `public.audit_ledger` | Immutable system event and action log | Enabled | `audit_id (UUID)` |

---

## 5. Row Level Security (RLS) Policy Matrix

| Table | Role: Student | Role: Faculty | Role: Administrator / System |
|---|---|---|---|
| `users` | View own profile; update own non-role fields | View enrolled students & departmental colleagues | Full institutional access; role modification |
| `students` | View own student record (`auth.uid()`) | View enrolled students | Full CRUD access |
| `faculty` | View assigned course instructors | View faculty directory | Full CRUD access |
| `subjects` | View all offered courses & syllabus credits | View assigned courses & department catalog | Full CRUD access |
| `timetable_slots` | View current semester class timetable | View assigned teaching schedules | Full CRUD access |
| `final_attendance_records` | Read own records only (`student_id = auth.uid()`) | Read/Write assigned session records | Full institutional access |
| `attendance_conflicts` | No access (isolated from active disputes) | View conflicts for assigned courses | Full reconciliation & override rights |
| `student_correction_requests` | Insert own requests; view own request status | View & adjudicate requests for assigned courses | View and adjudicate all institution requests |
| `device_registrations` | No access | No access | Manage authorized gateway hardware |
| `audit_ledger` | No access | No access | Read-only compliance audit inspection |

---

## 6. Multi-Role Remote Portals Implementation (`web/`)

The web frontend was built with Next.js 14 App Router, TypeScript, and Tailwind CSS in `web/`:

### 6.1 Student Portal (`/student`)
- **Student Profile:** Header displaying Name (`Gaurav M.`), USN (`1MS21CS001`), Department, Semester, and overall aggregate attendance pill.
- **VTU Statutory Compliance Intelligence:**
  - Target Threshold: $P = 85\%$ ($0.85$).
  - Minimum consecutive classes to restore $\ge 85\%$:
    $$x = \max\left(0, \left\lceil \frac{P \cdot T - A}{1 - P} \right\rceil\right)$$
  - Maximum safe missable classes:
    $$m = \max\left(0, \left\lfloor \frac{A}{P} - T \right\rfloor\right)$$
  - Color-coded status badges: **Compliant** ($\ge 85\%$), **Borderline** ($75\% - 85\%$), **Shortage Critical** ($< 75\%$).
- **Live Class Schedule:** Today's timetable slots with real-time verification indicators ("Verified Present", "Recorded Absent", "In Progress").
- **Attendance Dispute Submission Modal:** Self-service form allowing students to submit an official correction request with session selection, claimed status, and evidence notes.
- **Dispute Tracker:** Live tracking of submitted correction requests with faculty remarks.

### 6.2 Faculty Portal (`/faculty`)
- **Assigned Course Offerings:** Selector for assigned courses (`21CS52 - Computer Networks`, `21CSL57 - Networks Lab`).
- **Interactive Class Roster:** Live student roster showing USN, Name, Aggregate Attendance %, VTU Status, and one-click manual attendance toggle.
- **Shortage Filter:** Fast toggle to filter and display only students with attendance $< 85\%$.
- **Dispute Adjudication Panel:** Review queue for student correction requests with "Approve" and "Reject" actions and faculty justification notes.

### 6.3 Administrator Portal (`/admin`)
- **Institutional Overview:** Real-time KPI summary cards (Total Students: 248, Faculty: 34, Overall Attendance: 88.4%).
- **Non-Destructive Conflict Quarantine Queue (`CONFLICT_REVIEW`):**
  - Displays state collisions between offline edge sync and cloud modifications.
  - Side-by-side comparison of pre-sync cloud record vs. incoming edge kiosk event.
  - Reconciliation actions: "Accept Edge Event", "Retain Cloud Record", with mandatory audit note prompt.
- **Edge Gateway Fleet Status:** Live heartbeat monitor for registered classroom devices (`dev-sim-laptop-gateway-001`, Room CS-302).
- **Immutable Audit Trail:** Live administrative action ledger with timestamp and actor tracking.

### 6.4 Authentication & Evaluation Login (`/login`)
- Integrated with Supabase Auth (`@supabase/supabase-js`).
- One-Click Fast Demo Role Switcher allowing evaluators to instantly switch contexts between Student, Faculty, and Administrator without creating three external email accounts.

---

## 7. Edge Gateway Synchronization & Conflict Policy

Implemented in `app/services/cloud_sync_client.py`:

1. **Biometric Privacy Enforcement:**
   `assert_biometric_privacy()` strictly scans outbound payloads. If any forbidden keys (`embedding`, `feature_vector`, `image_base64`, `raw_frame`) are present, execution immediately aborts with `BiometricPrivacyViolationError`.

2. **Replay & Device Security:**
   Each outbound request includes:
   - `X-Device-UUID`: Hardware identifier (`dev-sim-laptop-gateway-001`).
   - `X-Timestamp`: Current UTC ISO timestamp (guaranteeing freshness within a 5-minute window).
   - `X-Nonce`: Single-use cryptographic nonce stored in `ingested_nonces`.
   - `X-Signature`: HMAC-SHA256 signature calculated over device UUID, timestamp, nonce, and payload.

3. **Strict Non-Destructive Conflict Quarantine (Zero Last-Write-Wins):**
   When an edge event arrives for `(session_id, student_id)`:
   - If no record exists: Inserts clean record (`status = incoming_status, sync_status = 'SYNCED'`).
   - If existing record has identical status: Idempotent success acknowledgement.
   - If existing record has conflicting status:
     - Cloud record status updated to `CONFLICT_REVIEW` with `conflict_flag = true`.
     - Event details inserted into `attendance_conflicts` table (`status = 'PENDING_HUMAN_REVIEW'`).
     - Returns `{"success": false, "conflict": true, "conflict_reason": "State collision quarantined for human review"}`.
     - Local SQLite outbox flags record as `DISPUTED` and halts automatic overwrite.

---

## 8. Verification & Test Matrix

### 8.1 Automated Test Execution (138/138 Passed)
```bash
uv run pytest -v
============================ 138 passed in 29.54s =============================
```
- **Live Supabase Tests (`tests/test_phase5_live_supabase.py`):** 4/4 passing against actual PostgreSQL instance in `ap-south-1`.
  - `test_supabase_endpoint_reachable`: PASSED
  - `test_subjects_course_offerings_seeded`: PASSED
  - `test_rls_blocks_anonymous_device_registration_write`: PASSED
  - `test_rls_protects_attendance_records_from_unauthenticated_leak`: PASSED
- **VTU Math Tests (`tests/test_vtu_attendance_math.py`):** 6/6 passing.
  - Zero classes conducted boundary: PASSED
  - Perfect attendance allowance: PASSED
  - Consecutive recovery formula verification ($20$ consecutive classes needed for $14/20$ deficit): PASSED
  - Borderline medical condonation zone ($75\% - 85\%$): PASSED
  - Safe missable class calculations: PASSED
  - Negative and invalid input validation: PASSED
- **Cloud Sync Client Tests (`tests/test_cloud_sync_client.py`):** 3/3 passing.
  - `test_biometric_privacy_violation_raised`: PASSED
  - `test_device_hmac_signature_deterministic`: PASSED
  - `test_push_attendance_conflict_quarantines_record`: PASSED

### 8.2 Code Quality & Static Analysis
```bash
uv run ruff check .
All checks passed!

uv run ruff format --check .
103 files already formatted

cd web && npm run lint
✔ No ESLint warnings or errors
```

### 8.3 Production Build Verification
```bash
cd web && npm run build
  ▲ Next.js 14.2.35
   Creating an optimized production build ...
 ✓ Compiled successfully
   Linting and checking validity of types ...
   Collecting page data ...
 ✓ Generating static pages (9/9)
   Finalizing page optimization ...

Route (app)                              Size     First Load JS
┌ ○ /                                    6.08 kB         169 kB
├ ○ /_not-found                          873 B          88.2 kB
├ ○ /admin                               6.6 kB          160 kB
├ ○ /faculty                             6.35 kB         160 kB
├ ○ /login                               5.26 kB         159 kB
└ ○ /student                             7.52 kB         161 kB
+ First Load JS shared by all            87.3 kB
```

---

## 9. Vercel & Deployment Configuration

- **Monorepo Configuration:**
  - `web/vercel.json`: Created with Next.js framework definition and build commands.
  - `vercel.json` (root): Configured with `"buildCommand": "cd web && npm install && npm run build"`, `"outputDirectory": "web/.next"`.
- **Environment Variables Required on Vercel:**
  ```ini
  NEXT_PUBLIC_SUPABASE_URL=https://ncltsecnaxetotcjuddj.supabase.co
  NEXT_PUBLIC_SUPABASE_ANON_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
  NEXT_PUBLIC_VTU_MIN_ATTENDANCE_PCT=85.0
  ```

---

## 10. Startup & Deployment Runbook

### Running the Web Application Locally
```bash
cd web
npm install
npm run dev
# Accessible at http://localhost:3000
```

### Running the Classroom Edge Gateway (FastAPI + Biometrics)
```bash
# In repository root
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
# Accessible at http://127.0.0.1:8000
```

### Running the Full Test Suite
```bash
uv run pytest -v
```

---

## 11. Conclusion & Next Phase Readiness

Phase 5 has successfully established a hardened academic cloud platform on dedicated Supabase infrastructure with complete multi-role portal support, statutory VTU attendance intelligence, strict non-destructive conflict quarantine, and zero biometric data leakage. All code compiles with zero lint or typing errors and 138/138 automated tests pass.

The system is now fully prepared for Phase 6 (Hermes Autonomous Timetable Optimization & Agent Integration).
