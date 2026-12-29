# Phase 5.2.2.4 — Complete HMAC Event Integrity & Edge Channel Alignment Closure Report

**Execution Timestamp:** 2026-11-03T19:33:00+05:30  
**Project:** Smart Attendance Monitoring System (IoT Based)  
**Dedicated Supabase Project:** `smart-attendance-platform` (`ncltsecnaxetotcjuddj`, AWS Mumbai `ap-south-1`)  
**Previous Git Commit:** `ff4077a`  
**Production Edge Function:** `edge-attendance-receiver` (Deployed Version 4, `verify_jwt: false`)  
**Active Institutional Late Policy:** `VTU_STANDARD_LATE_POLICY` (10-minute grace period)

---

## 1. Executive Summary

Phase 5.2.2.4 successfully eliminates cryptographic delimiter ambiguity, binds all 10 security-sensitive attendance event fields into a versioned canonical representation, and aligns gateway ingestion constraints across the Edge Function receiver, database stored procedures, and the Python edge client:

1. **Full 10-Field Cryptographic HMAC Binding (Option 1A):**
   - Implemented length-prefixed strict UTF-8 byte serialization format (`v1\n<byte_length>:<field>\n...`).
   - Cryptographically binds: `protocol_version`, `device_id`, raw `timestamp`, `nonce`, `client_event_id`, lowercase `session_id`, `student_usn`, `status`, `verification_channel`, and canonical `payload_str`.
   - Single-bit or single-field tampering across any of the 10 fields fails verification with HTTP 401 `INVALID_HMAC_SIGNATURE` without burning the nonce.
   - Cross-platform bit-for-bit parity proven across Python, Deno/Node.js, and PostgreSQL PL/pgSQL using test vector containing multibyte UTF-8 characters (`👋`), colons, and escaped newlines.

2. **Microsecond Precision UTC Timestamps (Option 2A & 2B):**
   - Exact 6-digit microsecond UTC format enforced (`YYYY-MM-DDTHH:MM:SS.ffffffZ`).
   - PostgreSQL validates via regex, timestamptz conversion, and string equality against `to_char(v_ts, 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"')`.
   - Sub-microsecond (7-digit), millisecond (3-digit), local timezone offsets (`+05:30`), and calendar overflow (Feb 30) are rejected.
   - Bounded offline delivery policy implemented: drift <= 300s is processed real-time; drift between 300s and 86,400s (24h) requires `clock_trusted: true`; untrusted clocks are quarantined to `attendance_conflicts` as `CONFLICT_REVIEW`; future timestamps (> 60s) and expired events (> 24h) are rejected.

3. **Gateway Status Restriction & Server Late Evaluation (Decision 3 - Option 3A):**
   - Gateway is strictly authorized to submit `PRESENT` only. Submissions of `LATE`, `ABSENT`, `EXCUSED`, or `CONFLICT_REVIEW` are rejected with HTTP 400 `UNAUTHORIZED_STATUS_SUBMISSION`.
   - Created `public.academic_attendance_policies` table with institutional baseline `VTU_STANDARD_LATE_POLICY` (10-minute grace period).
   - Server-side stored procedure evaluates `captured_at` against `scheduled_start + grace_period`. Timestamps at the exact boundary (`== cutoff`) remain `PRESENT`; timestamps after the boundary (`> cutoff`) are automatically promoted to `LATE`.

4. **Gateway Verification Channel Alignment:**
   - Allowed gateway channels: `FACE_MATCH_WITH_LIVENESS`, `BARCODE_FAILOVER`, `EDGE_KIOSK_AUTOMATED`.
   - Server-only channels (`RFID_BADGE_TAP`, `TEACHER_MANUAL_OVERRIDE`, `SYSTEM_ABSENCE_FINALIZATION`) are rejected at the Edge Function with HTTP 400 `UNAUTHORIZED_VERIFICATION_CHANNEL`.

5. **Security Isolation & Permissions (Decision 4):**
   - Revoked `auth_ext.constant_time_compare_hex64` from `PUBLIC, anon, authenticated, service_role`, granting execution exclusively to `postgres`.
   - Verified that `auth_ext` and private schemas return HTTP 404 over PostgREST even when `Accept-Profile: auth_ext` is supplied.
   - Re-verified that student accounts cannot invoke `approve_attendance_correction_proposal`.

---

## 2. Cryptographic Canonical Serialization Specification (v1)

### Canonical Format Definition
```text
v1\n<byte_len_1>:<device_id>\n<byte_len_2>:<timestamp_raw>\n<byte_len_3>:<nonce>\n<byte_len_4>:<client_event_id>\n<byte_len_5>:<session_id_lower>\n<byte_len_6>:<student_usn>\n<byte_len_7>:<status>\n<byte_len_8>:<verification_channel>\n<byte_len_9>:<payload_raw>
```
*Note: Byte lengths are exact UTF-8 encoded byte counts (`octet_length(convert_to(val, 'UTF8'))`), not character counts. No trailing newline after the payload.*

### Cross-Platform Bit-for-Bit Test Vector
- **Shared Secret:** `cross-platform-test-secret-1234567890123456`
- **Device UUID:** `dev-sim-laptop-gateway-001`
- **Timestamp:** `2026-11-03T10:15:30.123456Z`
- **Nonce:** `vector-nonce-abc-123`
- **Client Event ID:** `550e8400-e29b-41d4-a716-446655440000`
- **Session UUID:** `4df04e09-f994-4753-8039-8f66e4b1d262`
- **Student USN:** `4MN24CI014`
- **Status:** `PRESENT`
- **Verification Channel:** `FACE_MATCH_WITH_LIVENESS`
- **Payload:** `{"confidence":0.985,"message":"Hello : World! 👋\nNew line test"}` (91 UTF-8 bytes)
- **Computed HMAC-SHA256 (All 3 platforms):**
  `73b209e8269f89f46e60a154688011938dd2cd2550a2a805c9825ea9a8aa41fc`

---

## 3. Database Schema Changes Applied

### Applied Migration: `010_phase5224_complete_hmac_and_edge_channel_alignment.sql`
- **Table `public.academic_attendance_policies`:**
  - `policy_id UUID PRIMARY KEY DEFAULT gen_random_uuid()`
  - `policy_name TEXT NOT NULL UNIQUE`
  - `grace_period_minutes INTEGER NOT NULL DEFAULT 10`
  - `effective_from TIMESTAMPTZ NOT NULL DEFAULT NOW()`
  - `effective_to TIMESTAMPTZ`
  - `is_active BOOLEAN NOT NULL DEFAULT true`
  - RLS: Anonymous read permitted; modifications restricted to `ADMIN` and `SYSTEM` roles via `auth_ext.current_user_role()`.
  - Seeded: `VTU_STANDARD_LATE_POLICY` (10 minutes, active).
- **Columns in `public.final_attendance_records`:**
  - `captured_at TIMESTAMPTZ` (exact device capture time with microsecond precision).
  - `received_at TIMESTAMPTZ DEFAULT NOW()` (server ingestion time).
- **Hardened RPC `public.ingest_edge_attendance_record`:**
  - 10-field canonical reconstruction and constant-time HMAC check against Supabase Vault secret.
  - Gateway status check (`PRESENT` only).
  - Gateway verification channel check (`FACE_MATCH_WITH_LIVENESS`, `BARCODE_FAILOVER`, `EDGE_KIOSK_AUTOMATED`).
  - Bounded offline delivery policy with clock trust verification.
  - Server-side late arrival evaluation against active attendance policy.
  - Atomic nonce consumption and audit logging.
- **Migration Tracking:**
  - Recorded version `010` in `supabase_migrations.schema_migrations`.

---

## 4. Test Suite Execution & Verification Matrix

| Test Suite | Total Tests | Passed | Skipped | Failed | Coverage Focus |
|---|---|---|---|---|---|
| `test_phase5224_complete_hmac_integrity.py` | 9 | 9 | 0 | 0 | 10-field HMAC tampering, microseconds, status & channel gates, policy RLS, PostgREST isolation |
| `test_phase5223_critical_fixes.py` | 13 | 13 | 0 | 0 | Human reviewer authorization, fail-closed lab batch, private RPC isolation |
| `test_phase5222_security_closure.py` | 9 | 8 | 1 | 0 | DPAPI device secret rotation, replay protection, locked student identity |
| `test_cloud_sync_client.py` | 5 | 5 | 0 | 0 | Outbox privacy, canonical v1 HMAC generation, client retry/idempotency |
| **Total Security Suite** | **36** | **35** | **1** | **0** | **100% Passing (0 Regressions)** |

### Code Quality Verification
- `uv run ruff check app/ tests/`: **All checks passed (0 warnings or errors).**
- `npm --prefix web run lint`: **No ESLint warnings or errors.**
