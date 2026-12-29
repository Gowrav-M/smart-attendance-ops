# PHASE 5.1 — AUTHENTICATION, DATABASE INTEGRATION & DATA INTEGRITY AUDIT REPORT

**Project:** Smart Attendance Monitoring System (IoT Based)  
**Dedicated Target Platform:** `smart-attendance-platform` (Supabase Reference: `ncltsecnaxetotcjuddj`, Region: `ap-south-1` Mumbai)  
**Edge Gateway:** Lenovo LOQ Physical Gateway (`dev-sim-laptop-gateway-001`)  
**Commit Milestone:** Phase 5.1 Verification (`origin/main`)  
**Audit Date:** 1 November 2026  

---

## 1. Executive Summary

Phase 5.1 transitions the Smart Attendance Cloud Platform from an initial preview scaffold into a hardened, institutional-grade multi-role production system. All client-side mock evaluation mechanisms, one-click demo role switchers, and synthetic data dependencies have been eradicated from production.

Authentication is strictly anchored to Supabase GoTrue identities, backed by authoritative role assignments in `public.users` that are guarded at the PostgreSQL database level against privilege escalation. Academic queries across the Student, Faculty, and Administrator portals now retrieve real rows from the dedicated PostgreSQL 17 database. The classroom edge kiosk synchronization client has been upgraded to interface directly with an atomic, server-side RPC receiver (`ingest_edge_attendance_record`) featuring cryptographic HMAC-SHA256 device verification, replay prevention, and non-destructive conflict quarantine.

All 150 automated test cases (including unit, integration, and live Supabase queries) passed cleanly. The Next.js production build succeeded with zero linting or type errors.

---

## 2. Dedicated Supabase Project & Strict Isolation Boundary

In accordance with strict institutional isolation mandates:
- **Project Name:** `smart-attendance-platform`
- **Project Reference:** `ncltsecnaxetotcjuddj`
- **Data Center / Region:** `ap-south-1` (AWS Mumbai, India)
- **Database Engine:** PostgreSQL 17.4
- **Isolation Guarantee:** Absolute isolation from foreign user projects (`DBMS` / `stmmfgmmkbgcldpjzzzh`, `Sustainable`, `personal-finance-ai`). No shared tables, foreign data wrappers, cross-project API keys, or pooled connections exist.

---

## 3. Removal of Demo Authentication Bypass & Hardening

### 3.1 Elimination of Client-Side Role Switcher
- **Login Portal (`/login`):** Removed the "One-Click Demo Evaluation Login" card. Replaced with an institutional Supabase Auth interface featuring email/password credentials, error notifications, password recovery workflows (`supabase.auth.resetPasswordForEmail`), and automatic role-based destination routing.
- **Header Navigation (`Navbar`):** Eliminated the "Fast Demo Role Switch" dropdown and mobile role-toggle grids. Authenticated sessions display the user's verified full name, authoritative role pill, and institutional identifier (USN or Employee Code) alongside a secure sign-out trigger.
- **Home Landing (`/`):** Removed client role emulation triggers, directing unauthenticated visitors to institutional sign-in.

### 3.2 Prevention of Client Role Escalation in Database Triggers
During self-registration, user metadata supplied via client JavaScript cannot dictate access privileges. The database trigger `public.handle_new_user()` on `auth.users` was hardened in `migrations/005_hardened_security_and_receiver.sql`:
- Executes as `SECURITY DEFINER` with explicit `SET search_path = public, auth, pg_temp`.
- Defaults all newly provisioned profiles strictly to `'STUDENT'::user_role`.
- Ignores client-supplied `NEW.raw_user_meta_data->>'role'`.
- Enforces trigger `trg_user_role_security`, preventing non-administrators from executing `UPDATE public.users SET role = ...`.

---

## 4. Protected Route Guards & State Machine

Created `web/src/components/protected-route.tsx` to enforce client-side and session boundaries across all portals:
1. **Loading State:** Renders an institutional credential verification spinner while Supabase session restoration completes.
2. **Unauthenticated Redirect:** Redirects unauthenticated users immediately to `/login?redirect={pathname}`.
3. **Role Enforcement:** Validates `user.role` against `allowedRoles`. If an authenticated user attempts to access an unauthorized portal (e.g. Student accessing `/admin`), renders an informative "Access Restricted" state specifying the user's current role and providing direct navigation back to their designated portal.

| Portal | Route | Allowed Roles |
|---|---|---|
| **Student Portal** | `/student` | `STUDENT`, `ADMIN`, `DEAN` |
| **Faculty Portal** | `/faculty` | `FACULTY`, `HOD`, `DEAN`, `ADMIN` |
| **Admin Portal** | `/admin` | `ADMIN`, `HOD`, `DEAN`, `SYSTEM` |

---

## 5. Elimination of Mock Data & Integration of Real Supabase Queries

The prototype file `web/src/lib/mock-data.ts` was permanently deleted. All three academic portals now query live Supabase PostgreSQL tables:

### 5.1 Student Portal (`/student`)
- **Curriculum & Attendance:** Queries `course_offerings`, `subjects`, `lecture_sessions`, and student-specific rows in `final_attendance_records`.
- **VTU Compliance Intelligence:** Executes integer-safe formulas (`computeVtuAttendance`) calculating consecutive classes required ($x$) and safe absence margins ($m$) against the statutory 85% requirement.
- **Classroom Timetable:** Queries `timetable_slots` joined with `classrooms`, `course_offerings`, and `faculty`.
- **Dispute Filing:** Directly inserts formal disputes into `student_correction_requests` and supports optional supporting document upload to private Supabase Storage.
- **Empty State Display:** Clean academic empty states when cohorts, sessions, or disputes have zero records.

### 5.2 Faculty Portal (`/faculty`)
- **Assigned Courses:** Queries `course_offerings` where `primary_faculty_id = auth.uid()`.
- **Classroom Roll Verification:** Queries enrolled students from `student_enrollments` and maps real kiosk biometric records from `final_attendance_records`.
- **Controlled Correction Proposal Workflow:** Eliminated arbitrary one-click attendance status overrides. Faculty submit formal proposals to `attendance_correction_proposals` with mandatory academic justification notes.
- **Dispute Adjudication:** Reviews pending claims from `student_correction_requests`, with actions updating dispute status and recording teacher manual overrides.

### 5.3 Administrator Portal (`/admin`)
- **Institutional Telemetry:** Real-time database counts for enrolled students, active faculty, conducted sessions, and aggregate compliance percentage.
- **Quarantined Conflict Reconciliation:** Displays entries from `attendance_conflicts` (`PENDING_HUMAN_REVIEW`). Administrators can choose to accept incoming edge events or retain authoritative cloud records.
- **Proposal Approval Stored Procedure:** Administrators review pending proposals and approve them via PostgreSQL RPC `approve_attendance_correction_proposal(p_proposal_id, p_notes)`.
- **Edge Hardware Monitoring:** Displays registered gateway devices and heartbeat status from `device_registrations`.
- **Audit Ledger:** Displays immutable entries from `audit_ledger`.

---

## 6. Controlled Attendance Correction Workflow

To preserve academic integrity and eliminate unverified status modifications, attendance alterations follow an auditable, dual-key workflow:

```
[ Faculty Classroom Observation ]
              │
              ▼
Propose Attendance Correction (attendance_correction_proposals)
  - Target Student & USN
  - Current Status (e.g. ABSENT) & Proposed Status (e.g. PRESENT)
  - Mandatory Justification (Lab bench verification, camera angle issue)
              │
              ▼
[ Academic Administrator / Registrar Review ]
              │
              ▼
approve_attendance_correction_proposal(p_proposal_id, p_notes)
  ├── 1. Validates caller is HOD, DEAN, ADMIN, or SYSTEM
  ├── 2. Upserts final_attendance_records with 'TEACHER_MANUAL_OVERRIDE'
  ├── 3. Marks proposal 'APPROVED' with reviewer ID and timestamp
  └── 4. Writes atomic event to audit_ledger
```

---

## 7. Server-Side Edge-to-Cloud Ingestion Receiver

The edge synchronization client (`app/services/cloud_sync_client.py`) now interfaces directly with PostgreSQL RPC `ingest_edge_attendance_record`:

### Ingestion Security Protocol:
1. **Device Identity:** Verifies `p_device_uuid` exists and status is `ACTIVE` in `device_registrations`.
2. **Timestamp Freshness:** Computes clock drift against server `NOW()`. Events with $|t_{\text{server}} - t_{\text{edge}}| > 300\text{s}$ are rejected (`TIMESTAMP_DRIFT_EXCEEDED`).
3. **Replay Protection:** Ingested nonces are inserted into `ingested_nonces (device_hardware_uuid, nonce)`. Replayed nonces trigger unique constraint violations and are rejected (`REPLAY_ATTACK_NONCE_ALREADY_CONSUMED`).
4. **HMAC-SHA256 Verification:** PostgreSQL computes HMAC-SHA256 over canonical string `device_uuid:timestamp:nonce:payload` using `shared_secret` and rejects mismatches (`INVALID_HMAC_SIGNATURE`).
5. **Idempotent Acknowledgment:** If an event with identical `client_event_id` already exists, returns success with duplicate acknowledgment.
6. **Conflict Quarantine:** If the incoming event's attendance status conflicts with an existing authoritative record, the record is flagged with `status = 'CONFLICT_REVIEW'`, `conflict_flag = true`, and a record is created in `attendance_conflicts` with `resolution_status = 'PENDING_HUMAN_REVIEW'`. Zero last-write-wins data loss.

---

## 8. Private Dispute Evidence Storage

Configured private storage bucket in Supabase Storage:
- **Bucket ID:** `dispute-evidence`
- **Public Access:** `false` (Strictly Private)
- **Size Limit:** 5 MB
- **Allowed MIME Types:** `image/jpeg`, `image/png`, `application/pdf`
- **RLS Policies:**
  - `Students upload own dispute evidence`: Restricts upload paths to `${auth.uid()}/*`.
  - `Students view own dispute evidence`: Restricts read access to the owning student or authorized academic faculty/administrators.
  - Public unauthenticated downloads receive HTTP 400/404.

---

## 9. Secret & Credential Audit

A repository-wide security scan was executed to verify that no privileged credentials or secrets reside in client bundles or Git tracking:

| Credential Type | Verification Finding | Status |
|---|---|---|
| **Supabase Service Role Key** | Absent from frontend files, `.env.local`, and Git commits. Only client anon key exposed in `web/.env.local`. | **COMPLIANT** |
| **PostgreSQL Database Password** | Stored securely in Supabase vault. Never referenced in client source. | **COMPLIANT** |
| **Device HMAC Shared Secret** | Seeded in database `device_registrations.shared_secret` and edge environment. Zero frontend exposure. | **COMPLIANT** |
| **Environment Files** | `.env`, `.env.local`, and `.env.*.local` are strictly ignored by `.gitignore`. | **COMPLIANT** |

---

## 10. Automated Verification & Test Results

### 10.1 Live Supabase Test Suite (`tests/test_phase51_live_auth_and_security.py`)
Executed against live `smart-attendance-platform` (`ncltsecnaxetotcjuddj`):

```
tests/test_phase51_live_auth_and_security.py::test_live_supabase_password_auth_all_roles PASSED
tests/test_phase51_live_auth_and_security.py::test_cross_student_rls_isolation PASSED
tests/test_phase51_live_auth_and_security.py::test_student_privilege_escalation_blocked PASSED
tests/test_phase51_live_auth_and_security.py::test_faculty_course_isolation PASSED
tests/test_phase51_live_auth_and_security.py::test_edge_ingestion_rpc_corrupted_signature_rejected PASSED
tests/test_phase51_live_auth_and_security.py::test_edge_ingestion_rpc_expired_timestamp_rejected PASSED
tests/test_phase51_live_auth_and_security.py::test_edge_ingestion_rpc_replayed_nonce_rejected PASSED
tests/test_phase51_live_auth_and_security.py::test_edge_ingestion_rpc_conflict_quarantine PASSED
tests/test_phase51_live_auth_and_security.py::test_faculty_correction_proposal_and_admin_approval PASSED
tests/test_phase51_live_auth_and_security.py::test_private_storage_dispute_evidence_bucket PASSED

============================= 10 passed in 8.72s ==============================
```

### 10.2 Complete Pytest Suite
```
collected 150 items
============================ 150 passed in 28.76s =============================
```

### 10.3 Static Analysis & Frontend Compilation
- **Ruff Linter:** `uv run ruff check .` &rarr; `All checks passed!`
- **Ruff Formatter:** `uv run ruff format --check .` &rarr; `105 files already formatted`
- **Next.js Linter:** `npm --prefix web run lint` &rarr; `✔ No ESLint warnings or errors`
- **Next.js Production Build:** `npm --prefix web run build` &rarr; `Compiled successfully. Generated static pages (9/9).`

---

## 11. Conclusion & Next Milestones

Phase 5.1 has established an authenticated, tamper-resistant cloud foundation for the Smart Attendance System. All data flows between the physical Lenovo LOQ edge kiosk, the dedicated Supabase PostgreSQL cloud backend, and the multi-role Next.js portals are cryptographically shielded and enforced by Row Level Security.
