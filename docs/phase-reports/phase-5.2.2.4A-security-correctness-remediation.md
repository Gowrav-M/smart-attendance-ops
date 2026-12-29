# Phase 5.2.2.4A — Post-Deployment Security Audit & Correctness Remediation Closure Report

**Execution Timestamp:** 2026-11-03T21:05:00+05:30  
**Project:** Smart Attendance Monitoring System (IoT Based)  
**Dedicated Supabase Project:** `smart-attendance-platform` (`ncltsecnaxetotcjuddj`, AWS Mumbai `ap-south-1`)  
**Base Commit:** `038594a`  
**Target Edge Function:** `edge-attendance-receiver` (Deployed Version 6, `verify_jwt: false`)  
**Database Migration:** `migrations/011_phase5224a_security_correctness_remediation.sql` (Applied and verified)  

---

## 1. Executive Summary

Phase 5.2.2.4A resolves all three correctness blockers and protocol-hardening issues identified during the post-deployment audit of Phase 5.2.2.4 without compromising any pre-existing security guarantees:

1. **Unapproved Late Policy Assumption Eliminated (Option 1A):**
   - The unverified seeded policy `VTU_STANDARD_LATE_POLICY` has been soft-retired (`is_active = false`, `effective_to = NOW()`, with immutable evidence logged in `public.audit_ledger` under action `ATTENDANCE_POLICY_RETIRED_UNAPPROVED`).
   - Dropped the table default `10` from `academic_attendance_policies.grace_period_minutes`.
   - Removed the SQL procedure fallback `v_grace_minutes INTEGER := 10;`.
   - In the absence of an active, approved institutional policy, edge arrivals record fail-safe as `PRESENT`, and an audit warning `LATE_POLICY_NOT_CONFIGURED` is recorded without promoting any student to `LATE`.
   - If overlapping active policies exist, arrivals record fail-safe as `PRESENT` and log `LATE_POLICY_AMBIGUOUS`.
   - Added columns `approved_by` and `approved_at` with check constraint `check_policy_approval_provenance` enforcing that any active policy must have valid creator and approval provenance.

2. **Completed-Session Offline Delivery Hardened (Option 2A):**
   - Completed-session offline delivery is accepted only if `scheduled_start <= captured_at <= scheduled_end` and `drift <= 86400s`.
   - Eligible events are quarantined non-destructively as `CONFLICT_REVIEW`, flagged with `conflict_flag = true`, given `sync_status = 'OFFLINE_COMPLETED_SESSION'`, and routed to `public.attendance_conflicts` for human adjudication.
   - Offline captures timestamped outside the scheduled session window are strictly rejected with `OFFLINE_EVENT_OUTSIDE_SESSION_WINDOW`.
   - Events submitted for `CANCELLED` sessions are rejected with `SESSION_CANCELLED`.
   - Events submitted for `SCHEDULED` (not yet started) sessions are rejected with `SESSION_NOT_STARTED`.
   - Client clock assertions (`clock_trusted: true`, `ntp_synced: true`) cannot bypass server-side drift evaluation; drift > 300s is quarantined as `OFFLINE_UNTRUSTED_CLOCK`.
   - Fail-closed lab batch integrity checks are preserved, logging rejections to `audit_ledger` with zero attendance or conflict rows created.

3. **Strict payload_raw Contract & Exact Byte Pass-Through (Option 3A):**
   - Edge Function requires `typeof body.payload_raw === "string"`. Missing field returns HTTP 400 `PAYLOAD_RAW_REQUIRED`.
   - Ambiguous payloads containing deprecated `payload` or `raw_payload` are rejected with HTTP 400 `AMBIGUOUS_PAYLOAD_REPRESENTATION`.
   - `payload_raw` must deserialize to a valid JSON object; malformed JSON returns HTTP 400 `INVALID_PAYLOAD_JSON`, and non-object JSON (arrays, scalars) returns HTTP 400 `INVALID_PAYLOAD_STRUCTURE`.
   - Unpaired Unicode surrogates are rejected with HTTP 400 `INVALID_PAYLOAD_JSON`.
   - Canonical lowercase UUIDv4 format is strictly enforced on `session_id` (`/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/`); uppercase UUIDs return HTTP 400 `INVALID_SESSION_UUID_CANONICAL_LOWERCASE`.
   - The Edge Function forwards unmodified `payload_raw` directly to PostgreSQL `p_payload_raw`, ensuring byte-for-byte HMAC verification parity.
   - Edge client `app/services/cloud_sync_client.py` updated to send strictly `payload_raw: json.dumps(...)` and lowercased `session_id`.

4. **Least-Privilege Policy Grants & Schema Isolation (Option 4A Adjusted):**
   - Privileges on `public.academic_attendance_policies` revoked from PUBLIC and anon.
   - Least-privilege CRUD granted to `authenticated`.
   - RLS policies restrict SELECT, INSERT, UPDATE, and DELETE to `ADMIN` and `SYSTEM` roles via `auth_ext.current_user_role()`.
   - Verified that PostgREST rejects anonymous and student access with HTTP 401/403.

5. **Migration Metadata Reconciliation:**
   - Reconciled migration 010 name in `supabase_migrations.schema_migrations` to `010_phase5224_complete_hmac_and_edge_channel_alignment`.
   - Applied migration `011_phase5224a_security_correctness_remediation.sql` and verified live in PostgreSQL.

---

## 2. Live Supabase Verification

### 2.1 Policy Table State
```sql
SELECT policy_name, is_active, grace_period_minutes, effective_to, approved_by, approved_at 
FROM public.academic_attendance_policies;
```
- `VTU_STANDARD_LATE_POLICY`: `is_active = false`, `effective_to` populated with retirement timestamp.
- Column `grace_period_minutes` has no default.
- Active unapproved policies cannot be inserted (violates constraint `check_policy_approval_provenance` or RLS `check_policy_admin_insert`).

### 2.2 Audit Ledger Evidence
```sql
SELECT action_type, target_entity, payload 
FROM public.audit_ledger 
WHERE action_type = 'ATTENDANCE_POLICY_RETIRED_UNAPPROVED';
```
- `action_type`: `ATTENDANCE_POLICY_RETIRED_UNAPPROVED`
- `target_entity`: `academic_attendance_policies`
- `payload`: `{"policy_name": "VTU_STANDARD_LATE_POLICY", "grace_period_minutes": 10, "reason": "The seeded ten-minute rule had no verified institutional approval. Soft-retired per Phase 5.2.2.4A security remediation."}`

### 2.3 Edge Function Deployment
- Function name: `edge-attendance-receiver`
- Deployed version: Version 6
- JWT Verification: `verify_jwt: false` (Gateway uses Vault-backed HMAC-SHA256 device authentication)

---

## 3. Comprehensive Verification & Acceptance Suite

### 3.1 Dedicated Phase 5.2.2.4A Test Suite (`test_phase5224a_correctness_remediation.py`)
```text
============================= test session starts =============================
platform win32 -- Python 3.11.14, pytest-9.2.0, pluggy-1.7.0
rootdir: D:\mini-project
collected 19 items

tests/test_phase5224a_correctness_remediation.py::test_vtu_standard_late_policy_soft_retired PASSED [  5%]
tests/test_phase5224a_correctness_remediation.py::test_policy_provenance_constraint_enforced PASSED [ 10%]
tests/test_phase5224a_correctness_remediation.py::test_policy_audit_record_for_retirement_exists PASSED [ 15%]
tests/test_phase5224a_correctness_remediation.py::test_edge_function_rejects_missing_payload_raw PASSED [ 21%]
tests/test_phase5224a_correctness_remediation.py::test_edge_function_rejects_non_string_payload_raw PASSED [ 26%]
tests/test_phase5224a_correctness_remediation.py::test_edge_function_rejects_ambiguous_payload_field PASSED [ 31%]
tests/test_phase5224a_correctness_remediation.py::test_edge_function_rejects_ambiguous_raw_payload_field PASSED [ 36%]
tests/test_phase5224a_correctness_remediation.py::test_edge_function_rejects_malformed_json_in_payload_raw PASSED [ 42%]
tests/test_phase5224a_correctness_remediation.py::test_edge_function_rejects_non_object_json_structure PASSED [ 47%]
tests/test_phase5224a_correctness_remediation.py::test_edge_function_rejects_unpaired_unicode_surrogates PASSED [ 52%]
tests/test_phase5224a_correctness_remediation.py::test_edge_function_rejects_uppercase_session_uuid PASSED [ 57%]
tests/test_phase5224a_correctness_remediation.py::test_client_clock_assertions_cannot_bypass_quarantine PASSED [ 63%]
tests/test_phase5224a_correctness_remediation.py::test_completed_session_outside_window_rejected PASSED [ 68%]
tests/test_phase5224a_correctness_remediation.py::test_lab_batch_integrity_rejection_audit PASSED [ 73%]
tests/test_phase5224a_correctness_remediation.py::test_anon_cannot_read_or_write_policies PASSED [ 78%]
tests/test_phase5224a_correctness_remediation.py::test_student_cannot_modify_policies_rls PASSED [ 84%]
tests/test_phase5224a_correctness_remediation.py::test_auth_ext_helpers_not_exposed_over_postgrest PASSED [ 89%]
tests/test_phase5224a_correctness_remediation.py::test_ingest_rpc_revoked_from_public_and_anon PASSED [ 94%]
tests/test_phase5224a_correctness_remediation.py::test_production_student_identity_unmodified PASSED [100%]

============================= 19 passed in 18.79s =============================
```

### 3.2 Full Regression Suite Across Phases
```text
tests/test_cloud_sync_client.py:                                    5 passed  (100%)
tests/test_phase5222_security_closure.py:                           8 passed, 1 skipped (100% applicable)
tests/test_phase5223_critical_fixes.py:                             13 passed (100%)
tests/test_phase5224_complete_hmac_integrity.py:                    9 passed  (100%)
tests/test_phase5224a_correctness_remediation.py:                   19 passed (100%)

Total: 54 passed, 1 skipped out of 55 tests in 32.74s
```

### 3.3 Static Analysis & Lint Quality Gates
- **Python Ruff (`uv run ruff check app/ tests/`):** `All checks passed!` (0 errors, 0 warnings).
- **Web Next.js ESLint (`npm --prefix web run lint`):** `✔ No ESLint warnings or errors`.

---

## 4. Protected Student Identity Baseline
- **Student Name:** Gowrav M.
- **USN:** `4MN24CI014`
- **UUID:** `25fb581e-5d1a-438e-8b84-16c701947e2c`
- **Canonical Email:** `student014@example.edu`
- **Provider:** Google OAuth (`google`)
- **Status:** Active, unaltered, verified read-only across all test runs.

---

## 5. Security & Architectural Guarantees Achieved

| Boundary / Threat | Prior State | Phase 5.2.2.4A State |
|-------------------|-------------|----------------------|
| **Late Policy Rule** | Hardcoded 10m fallback & unapproved VTU assumption | Soft-retired; safe `PRESENT` fallback with `LATE_POLICY_NOT_CONFIGURED` audit; provenance constraint enforced. |
| **Offline Ingestion Window** | Completed sessions unconditionally rejected or unconstrained | Only events within `[scheduled_start, scheduled_end]` quarantined as `CONFLICT_REVIEW`; outside window or wrong status rejected. |
| **Clock Tampering** | Relied on client-reported flags | Client assertions ignored; server-measured drift > 300s strictly quarantined. |
| **Payload Integrity** | Ambiguous `payload` vs `payload_raw` | Strict `payload_raw` string required; surrogates & non-objects rejected; exact byte pass-through. |
| **UUID Canonicalization** | Uppercase UUIDs accepted by PostgREST | Strict regex `/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/` enforced at edge. |
| **Policy Access Control** | Authenticated had default table privileges | Privileges revoked from PUBLIC/anon; CRUD granted to authenticated; RLS restricts to ADMIN/SYSTEM. |
| **Migration 010 Tracking** | Migration name empty/NULL in Supabase table | Reconciled to `010_phase5224_complete_hmac_and_edge_channel_alignment`. |

Phase 5.2.2.4A security correctness remediation is **complete, deployed, and 100% verified**.
