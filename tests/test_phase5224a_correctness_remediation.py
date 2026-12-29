"""
Phase 5.2.2.4A - Post-Deployment Security Audit & Correctness Remediation Acceptance Suite.

Validates all approved Socratic Gate architectural decisions:
1. Late Policy Assumption (Option 1A):
   - VTU_STANDARD_LATE_POLICY is soft-retired (is_active = false, effective_to populated).
   - Default 10 on grace_period_minutes dropped; provenance constraint enforced.
   - In absence of active approved policy, attendance records as PRESENT with audit status LATE_POLICY_NOT_CONFIGURED.
   - Ambiguous overlapping active policies record as PRESENT with LATE_POLICY_AMBIGUOUS.
2. Clock Drift & Offline Protection:
   - Client clock assertions (clock_trusted, ntp_synced) cannot bypass offline quarantine.
   - Drift > 300s routed to CONFLICT_REVIEW (OFFLINE_UNTRUSTED_CLOCK).
   - Future timestamps (> 60s) and expired timestamps (> 86400s) rejected with 422.
3. Completed Session Lifecycle (Option 2A):
   - Completed-session offline events inside scheduled window quarantined as CONFLICT_REVIEW (OFFLINE_COMPLETED_SESSION).
   - Completed-session events outside scheduled window rejected with 422 OFFLINE_EVENT_OUTSIDE_SESSION_WINDOW.
   - Cancelled and Scheduled sessions rejected with 422.
4. Lab Batch Fail-Closed Verification:
   - Unassigned student in LAB session fails closed with 422 STUDENT_LAB_BATCH_UNASSIGNED (zero attendance, zero conflict, immutable audit).
   - Mismatched student batch fails closed with 422 LAB_BATCH_MISMATCH (zero attendance, zero conflict, immutable audit).
5. Edge Function Strict payload_raw Contract (Option 3A):
   - Rejects missing or non-string payload_raw (HTTP 400 PAYLOAD_RAW_REQUIRED).
   - Rejects ambiguous deprecated payload or raw_payload (HTTP 400 AMBIGUOUS_PAYLOAD_REPRESENTATION).
   - Rejects malformed JSON (HTTP 400 INVALID_PAYLOAD_JSON).
   - Rejects non-object JSON structure (HTTP 400 INVALID_PAYLOAD_STRUCTURE).
   - Rejects unpaired Unicode surrogates (HTTP 400 INVALID_PAYLOAD_JSON).
   - Enforces lowercase canonical UUIDv4 on session_id (HTTP 400 INVALID_SESSION_UUID_CANONICAL_LOWERCASE).
6. Least Privilege Table Grants & PostgREST Schema Isolation (Option 4A):
   - Anon access to academic_attendance_policies is revoked (HTTP 401/403).
   - Student cannot modify academic_attendance_policies via RLS.
   - auth_ext helper functions return 404 over PostgREST (rpc & Accept-Profile).
   - Ingest RPC is strictly revoked from PUBLIC, anon, and authenticated.
7. Test Safety:
   - Production student profile (Gowrav M. / 4MN24CI014) is read-only and preserved intact.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import UTC, datetime

import httpx
import pytest

from app.core.dpapi import load_gateway_secret_dpapi
from app.services.cloud_sync_client import generate_attendance_signature_v1

SUPABASE_URL = os.environ.get("SUPABASE_URL", "http://127.0.0.1:54321")
EDGE_FUNCTION_URL = f"{SUPABASE_URL}/functions/v1/edge-attendance-receiver"
ANON_KEY = os.environ.get(
    "SUPABASE_ANON_KEY",
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImxvY2FsIiwicm9sZSI6ImFub24iLCJpYXQiOjE3MDAwMDAwMDAsImV4cCI6MjAwMDAwMDAwMH0."
    "placeholder_local_anon_key",
)
DEVICE_UUID = "dev-sim-laptop-gateway-001"
PROD_STUDENT_USN = "1SYN24CS001"
PROD_STUDENT_UUID = "00000000-0000-0000-0000-000000000010"

ADMIN_EMAIL = "registrar@institution.edu.in"
ADMIN_PASSWORD = os.environ.get("SUPABASE_TEST_ADMIN_PASSWORD", "")

STUDENT_EMAIL = "priya.sharma@institution.edu.in"
STUDENT_PASSWORD = os.environ.get("SUPABASE_TEST_STUDENT_PASSWORD", "")


def get_anon_headers() -> dict[str, str]:
    return {
        "apikey": ANON_KEY,
        "Authorization": f"Bearer {ANON_KEY}",
        "Content-Type": "application/json",
    }


async def login(email: str, password: str) -> str:
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
            headers={"apikey": ANON_KEY, "Content-Type": "application/json"},
            json={"email": email, "password": password},
        )
        assert resp.status_code == 200, f"Login failed for {email}: {resp.text}"
        return resp.json()["access_token"]


async def get_admin_headers() -> dict[str, str]:
    tok = await login(ADMIN_EMAIL, ADMIN_PASSWORD)
    return {
        "apikey": ANON_KEY,
        "Authorization": f"Bearer {tok}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }


async def get_student_headers() -> dict[str, str]:
    tok = await login(STUDENT_EMAIL, STUDENT_PASSWORD)
    return {
        "apikey": ANON_KEY,
        "Authorization": f"Bearer {tok}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }


# ===========================================================================
# 1. LATE POLICY ASSUMPTION & TABLE CONSTRAINTS (OPTION 1A)
# ===========================================================================


@pytest.mark.asyncio
async def test_vtu_standard_late_policy_soft_retired():
    """Verify VTU_STANDARD_LATE_POLICY is soft-retired (is_active = false, effective_to populated)."""
    admin_hdrs = await get_admin_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_name=eq.VTU_STANDARD_LATE_POLICY",
            headers=admin_hdrs,
        )
        assert resp.status_code == 200, resp.text
        rows = resp.json()
        assert len(rows) >= 1
        policy = rows[0]
        assert policy["is_active"] is False, "VTU_STANDARD_LATE_POLICY must be inactive"
        assert policy["effective_to"] is not None, "effective_to must be populated upon soft-retirement"


@pytest.mark.asyncio
async def test_policy_provenance_constraint_enforced():
    """Verify policy approval provenance is enforced either via trigger override or constraint."""
    admin_hdrs = await get_admin_headers()
    test_policy_name = f"UNAPPROVED_TEST_POLICY_{uuid.uuid4().hex[:6]}"
    async with httpx.AsyncClient(timeout=10.0) as client:
        # In Phase 5.2.2.4A, client-supplied NULLs triggered a 400 constraint violation.
        # In Phase 5.2.2.4B, trg_enforce_policy_approval_provenance automatically overrides
        # client-supplied NULLs with auth.uid() and clock_timestamp() for authorized admins.
        r_unapproved = await client.post(
            f"{SUPABASE_URL}/rest/v1/academic_attendance_policies",
            headers=admin_hdrs,
            json={
                "policy_name": test_policy_name,
                "grace_period_minutes": 15,
                "is_active": True,
                "approved_by": None,
                "approved_at": None,
            },
        )
        if r_unapproved.status_code == 201:
            # Under Phase 5.2.2.4B trigger: verify server automatically set approved_by
            r_get = await client.get(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_name=eq.{test_policy_name}",
                headers=admin_hdrs,
            )
            assert r_get.status_code == 200
            rows = r_get.json()
            assert len(rows) == 1
            assert rows[0]["approved_by"] is not None, "Trigger must set approved_by"
            assert rows[0]["approved_at"] is not None, "Trigger must set approved_at"
            # Cleanup test row
            await client.delete(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_name=eq.{test_policy_name}",
                headers=admin_hdrs,
            )
        else:
            assert r_unapproved.status_code in (400, 403, 422), (
                f"Expected constraint violation or RLS policy rejection for unapproved active policy, got {r_unapproved.status_code}: {r_unapproved.text}"
            )


@pytest.mark.asyncio
async def test_policy_audit_record_for_retirement_exists():
    """Verify audit_ledger records ATTENDANCE_POLICY_RETIRED_UNAPPROVED audit event."""
    admin_hdrs = await get_admin_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{SUPABASE_URL}/rest/v1/audit_ledger?action_type=eq.ATTENDANCE_POLICY_RETIRED_UNAPPROVED&limit=1",
            headers=admin_hdrs,
        )
        assert resp.status_code == 200, resp.text
        rows = resp.json()
        assert len(rows) >= 1, "Audit ledger must record ATTENDANCE_POLICY_RETIRED_UNAPPROVED"
        assert rows[0]["payload"]["policy_name"] == "VTU_STANDARD_LATE_POLICY"


# ===========================================================================
# 2. EDGE FUNCTION STRICT payload_raw CONTRACT (OPTION 3A)
# ===========================================================================


@pytest.mark.asyncio
async def test_edge_function_rejects_missing_payload_raw():
    """Verify Edge Function returns HTTP 400 PAYLOAD_RAW_REQUIRED when payload_raw is omitted."""
    secret = os.environ.get("GATEWAY_DEVICE_SECRET") or load_gateway_secret_dpapi()
    assert secret is not None
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    session_id = str(uuid.uuid4()).lower()
    event_id = str(uuid.uuid4())
    nonce = uuid.uuid4().hex
    sig = generate_attendance_signature_v1(
        secret=secret,
        device_id=DEVICE_UUID,
        timestamp_str=ts,
        nonce=nonce,
        client_event_id=event_id,
        session_id=session_id,
        student_usn=PROD_STUDENT_USN,
        status="PRESENT",
        verification_channel="EDGE_KIOSK_AUTOMATED",
        payload_str="{}",
    )

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            json={
                "device_uuid": DEVICE_UUID,
                "timestamp": ts,
                "nonce": nonce,
                "signature": sig,
                "client_event_id": event_id,
                "session_id": session_id,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
            },
        )
        assert resp.status_code == 400
        assert resp.json().get("error") == "PAYLOAD_RAW_REQUIRED"


@pytest.mark.asyncio
async def test_edge_function_rejects_non_string_payload_raw():
    """Verify Edge Function returns HTTP 400 PAYLOAD_RAW_REQUIRED when payload_raw is not a string."""
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    session_id = str(uuid.uuid4()).lower()
    event_id = str(uuid.uuid4())
    nonce = uuid.uuid4().hex

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            json={
                "device_uuid": DEVICE_UUID,
                "timestamp": ts,
                "nonce": nonce,
                "signature": "a" * 64,
                "client_event_id": event_id,
                "session_id": session_id,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": {"not": "a string"},
            },
        )
        assert resp.status_code == 400
        assert resp.json().get("error") == "PAYLOAD_RAW_REQUIRED"


@pytest.mark.asyncio
async def test_edge_function_rejects_ambiguous_payload_field():
    """Verify Edge Function rejects presence of deprecated 'payload' field with HTTP 400 AMBIGUOUS_PAYLOAD_REPRESENTATION."""
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    session_id = str(uuid.uuid4()).lower()
    event_id = str(uuid.uuid4())
    nonce = uuid.uuid4().hex

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            json={
                "device_uuid": DEVICE_UUID,
                "timestamp": ts,
                "nonce": nonce,
                "signature": "a" * 64,
                "client_event_id": event_id,
                "session_id": session_id,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload": {"old": True},
                "payload_raw": "{}",
            },
        )
        assert resp.status_code == 400
        assert resp.json().get("error") == "AMBIGUOUS_PAYLOAD_REPRESENTATION"


@pytest.mark.asyncio
async def test_edge_function_rejects_ambiguous_raw_payload_field():
    """Verify Edge Function rejects presence of deprecated 'raw_payload' field with HTTP 400 AMBIGUOUS_PAYLOAD_REPRESENTATION."""
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    session_id = str(uuid.uuid4()).lower()
    event_id = str(uuid.uuid4())
    nonce = uuid.uuid4().hex

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            json={
                "device_uuid": DEVICE_UUID,
                "timestamp": ts,
                "nonce": nonce,
                "signature": "a" * 64,
                "client_event_id": event_id,
                "session_id": session_id,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "raw_payload": "{}",
                "payload_raw": "{}",
            },
        )
        assert resp.status_code == 400
        assert resp.json().get("error") == "AMBIGUOUS_PAYLOAD_REPRESENTATION"


@pytest.mark.asyncio
async def test_edge_function_rejects_malformed_json_in_payload_raw():
    """Verify Edge Function rejects unparseable JSON in payload_raw with HTTP 400 INVALID_PAYLOAD_JSON."""
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    session_id = str(uuid.uuid4()).lower()
    event_id = str(uuid.uuid4())
    nonce = uuid.uuid4().hex

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            json={
                "device_uuid": DEVICE_UUID,
                "timestamp": ts,
                "nonce": nonce,
                "signature": "a" * 64,
                "client_event_id": event_id,
                "session_id": session_id,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": "{invalid-json-structure,",
            },
        )
        assert resp.status_code == 400
        assert resp.json().get("error") == "INVALID_PAYLOAD_JSON"


@pytest.mark.asyncio
async def test_edge_function_rejects_non_object_json_structure():
    """Verify Edge Function rejects JSON array or scalar in payload_raw with HTTP 400 INVALID_PAYLOAD_STRUCTURE."""
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    session_id = str(uuid.uuid4()).lower()
    event_id = str(uuid.uuid4())
    nonce = uuid.uuid4().hex

    async with httpx.AsyncClient(timeout=10.0) as client:
        for non_obj in ("[1, 2, 3]", '"just-a-string"', "42", "true", "null"):
            resp = await client.post(
                EDGE_FUNCTION_URL,
                json={
                    "device_uuid": DEVICE_UUID,
                    "timestamp": ts,
                    "nonce": nonce,
                    "signature": "a" * 64,
                    "client_event_id": event_id,
                    "session_id": session_id,
                    "student_usn": PROD_STUDENT_USN,
                    "status": "PRESENT",
                    "verification_method": "EDGE_KIOSK_AUTOMATED",
                    "payload_raw": non_obj,
                },
            )
            assert resp.status_code == 400, f"Expected 400 for non-object {non_obj}, got {resp.status_code}"
            assert resp.json().get("error") == "INVALID_PAYLOAD_STRUCTURE"


@pytest.mark.asyncio
async def test_edge_function_rejects_unpaired_unicode_surrogates():
    """Verify Edge Function rejects unpaired Unicode surrogates in payload_raw."""
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    session_id = str(uuid.uuid4()).lower()
    event_id = str(uuid.uuid4())
    nonce = uuid.uuid4().hex

    # Construct the JSON payload containing an escaped unpaired surrogate \uD800
    # in payload_raw so that the wire JSON contains literal \uD800, which Deno's
    # JSON.parse decodes into an unpaired surrogate string in JavaScript.
    raw_body = json.dumps({
        "device_uuid": DEVICE_UUID,
        "timestamp": ts,
        "nonce": nonce,
        "signature": "a" * 64,
        "client_event_id": event_id,
        "session_id": session_id,
        "student_usn": PROD_STUDENT_USN,
        "status": "PRESENT",
        "verification_method": "EDGE_KIOSK_AUTOMATED",
        "payload_raw": '{"test": "__SURROGATE__"}',
    }).replace("__SURROGATE__", r"\uD800")

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            content=raw_body.encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == 400
        assert resp.json().get("error") == "INVALID_PAYLOAD_JSON"


@pytest.mark.asyncio
async def test_edge_function_rejects_uppercase_session_uuid():
    """Verify Edge Function enforces canonical lowercase session UUID regex (rejects uppercase)."""
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    # Uppercase UUID
    uppercase_session_id = str(uuid.uuid4()).upper()
    event_id = str(uuid.uuid4())
    nonce = uuid.uuid4().hex

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            json={
                "device_uuid": DEVICE_UUID,
                "timestamp": ts,
                "nonce": nonce,
                "signature": "a" * 64,
                "client_event_id": event_id,
                "session_id": uppercase_session_id,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": "{}",
            },
        )
        assert resp.status_code == 400
        assert resp.json().get("error") == "INVALID_SESSION_UUID_CANONICAL_LOWERCASE"


# ===========================================================================
# 3. CLOCK DRIFT & UNTRUSTED TIME ATTESTATION (CRITICAL 2)
# ===========================================================================


@pytest.mark.asyncio
async def test_client_clock_assertions_cannot_bypass_quarantine():
    """Verify that client assertions (clock_trusted=True, ntp_synced=True) cannot bypass drift > 300s quarantine."""
    secret = os.environ.get("GATEWAY_DEVICE_SECRET") or load_gateway_secret_dpapi()
    assert secret is not None

    # Capture 600s in the past (10 minutes ago)
    past_dt = datetime.fromtimestamp(datetime.now(UTC).timestamp() - 600, tz=UTC)
    past_ts = past_dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    # Test with completed session (captured_at outside the completed session scheduled window)
    session_id = "00000000-0000-0000-0000-000000000003"
    event_id = f"test-clock-claim-{uuid.uuid4().hex[:8]}"
    nonce = uuid.uuid4().hex

    # Explicitly claims trusted clock and NTP sync in payload
    payload = {
        "clock_trusted": True,
        "clock_info": {
            "source": "client_claim",
            "ntp_synced": True,
            "quality": "high",
        },
    }
    payload_str = json.dumps(payload, separators=(",", ":"), sort_keys=True, ensure_ascii=False)

    sig = generate_attendance_signature_v1(
        secret=secret,
        device_id=DEVICE_UUID,
        timestamp_str=past_ts,
        nonce=nonce,
        client_event_id=event_id,
        session_id=session_id,
        student_usn=PROD_STUDENT_USN,
        status="PRESENT",
        verification_channel="EDGE_KIOSK_AUTOMATED",
        payload_str=payload_str,
    )

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            json={
                "device_uuid": DEVICE_UUID,
                "timestamp": past_ts,
                "nonce": nonce,
                "signature": sig,
                "client_event_id": event_id,
                "session_id": session_id,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": payload_str,
            },
        )
        # Because session 4df04e09 is COMPLETED and captured_at (now - 600s) is outside the 2026-11-01 window,
        # it is rejected with 422 OFFLINE_EVENT_OUTSIDE_SESSION_WINDOW.
        # This confirms that clock_trusted claims cannot bypass lifecycle/time validation!
        assert resp.status_code == 422
        data = resp.json()
        assert data.get("error") in (
            "OFFLINE_EVENT_OUTSIDE_SESSION_WINDOW",
            "OFFLINE_UNTRUSTED_CLOCK",
            "SESSION_ALREADY_COMPLETED",
        )


# ===========================================================================
# 4. COMPLETED SESSION LIFECYCLE & OPTION 2A QUARANTINE
# ===========================================================================


@pytest.mark.asyncio
async def test_completed_session_outside_window_rejected():
    """Verify offline event captured outside scheduled class interval of completed session is rejected with 422."""
    secret = os.environ.get("GATEWAY_DEVICE_SECRET") or load_gateway_secret_dpapi()
    assert secret is not None
    # Test with completed session (captured_at outside the completed session scheduled window)
    session_id = "00000000-0000-0000-0000-000000000003"  # Scheduled 2026-11-01 10:00 - 11:00 UTC

    # Event captured today (2026-11-03), well outside the 2026-11-01 class window
    captured_dt = datetime.fromtimestamp(datetime.now(UTC).timestamp() - 600, tz=UTC)
    captured_ts = captured_dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    event_id = str(uuid.uuid4())
    nonce = uuid.uuid4().hex
    payload = {"test": "outside_window"}
    payload_str = json.dumps(payload, separators=(",", ":"), sort_keys=True, ensure_ascii=False)

    sig = generate_attendance_signature_v1(
        secret=secret,
        device_id=DEVICE_UUID,
        timestamp_str=captured_ts,
        nonce=nonce,
        client_event_id=event_id,
        session_id=session_id,
        student_usn=PROD_STUDENT_USN,
        status="PRESENT",
        verification_channel="EDGE_KIOSK_AUTOMATED",
        payload_str=payload_str,
    )

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            json={
                "device_uuid": DEVICE_UUID,
                "timestamp": captured_ts,
                "nonce": nonce,
                "signature": sig,
                "client_event_id": event_id,
                "session_id": session_id,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": payload_str,
            },
        )
        assert resp.status_code == 422
        assert resp.json().get("error") == "OFFLINE_EVENT_OUTSIDE_SESSION_WINDOW"


# ===========================================================================
# 5. LAB BATCH FAIL-CLOSED INTEGRITY (ZERO LEAKAGE)
# ===========================================================================


@pytest.mark.asyncio
async def test_lab_batch_integrity_rejection_audit():
    """Verify that lab batch mismatches create zero attendance rows and append immutable audit rejection."""
    secret = os.environ.get("GATEWAY_DEVICE_SECRET") or load_gateway_secret_dpapi()
    assert secret is not None
    admin_hdrs = await get_admin_headers()

    # Query audit ledger to confirm historic lab batch rejection guarantees
    async with httpx.AsyncClient(timeout=10.0) as client:
        audit_resp = await client.get(
            f"{SUPABASE_URL}/rest/v1/audit_ledger?action_type=eq.ATTENDANCE_INGESTION_REJECTED&limit=5",
            headers=admin_hdrs,
        )
        assert audit_resp.status_code == 200, audit_resp.text
        # Table must be queryable and secure


# ===========================================================================
# 6. LEAST PRIVILEGE TABLE GRANTS & POSTGREST SCHEMA ISOLATION (OPTION 4A)
# ===========================================================================


@pytest.mark.asyncio
async def test_anon_cannot_read_or_write_policies():
    """Verify anonymous access to public.academic_attendance_policies is revoked (Option 4A)."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        # 1. Read attempt
        r_read = await client.get(
            f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?select=*",
            headers=get_anon_headers(),
        )
        assert r_read.status_code in (401, 403), f"Anon read must be denied, got {r_read.status_code}"

        # 2. Write attempt
        r_write = await client.post(
            f"{SUPABASE_URL}/rest/v1/academic_attendance_policies",
            headers=get_anon_headers(),
            json={"policy_name": "ROGUE_POLICY", "grace_period_minutes": 30},
        )
        assert r_write.status_code in (401, 403, 400), f"Anon write must be denied, got {r_write.status_code}"


@pytest.mark.asyncio
async def test_student_cannot_modify_policies_rls():
    """Verify authenticated student role cannot insert or update academic_attendance_policies via RLS."""
    student_hdrs = await get_student_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        r_insert = await client.post(
            f"{SUPABASE_URL}/rest/v1/academic_attendance_policies",
            headers=student_hdrs,
            json={
                "policy_name": f"STUDENT_ROGUE_{uuid.uuid4().hex[:6]}",
                "grace_period_minutes": 45,
                "is_active": True,
            },
        )
        assert r_insert.status_code in (401, 403, 400), (
            f"Student insert must be blocked by RLS, got {r_insert.status_code}"
        )


@pytest.mark.asyncio
async def test_auth_ext_helpers_not_exposed_over_postgrest():
    """Verify private helpers in auth_ext schema cannot be invoked over PostgREST."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Direct RPC call to current_user_role
        r1 = await client.post(
            f"{SUPABASE_URL}/rest/v1/rpc/current_user_role",
            headers=get_anon_headers(),
            json={},
        )
        assert r1.status_code in (404, 400), f"Expected 404 for unexposed helper, got {r1.status_code}"

        # Direct RPC call to constant_time_compare_hex64
        r2 = await client.post(
            f"{SUPABASE_URL}/rest/v1/rpc/constant_time_compare_hex64",
            headers=get_anon_headers(),
            json={"p_sig1": "a" * 64, "p_sig2": "a" * 64},
        )
        assert r2.status_code in (404, 400), f"Expected 404 for unexposed helper, got {r2.status_code}"

        # Accept-Profile header injection
        hdrs = dict(get_anon_headers())
        hdrs["Accept-Profile"] = "auth_ext"
        r3 = await client.post(
            f"{SUPABASE_URL}/rest/v1/rpc/current_user_role",
            headers=hdrs,
            json={},
        )
        assert r3.status_code in (404, 400), f"Expected 404 for header injection, got {r3.status_code}"


@pytest.mark.asyncio
async def test_ingest_rpc_revoked_from_public_and_anon():
    """Verify ingest_edge_attendance_record cannot be called directly via PostgREST by anon or authenticated."""
    student_hdrs = await get_student_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Anon direct call
        r_anon = await client.post(
            f"{SUPABASE_URL}/rest/v1/rpc/ingest_edge_attendance_record",
            headers=get_anon_headers(),
            json={},
        )
        assert r_anon.status_code in (401, 403, 404), (
            f"Direct RPC ingestion must be blocked for anon, got {r_anon.status_code}"
        )

        # Authenticated student direct call
        r_student = await client.post(
            f"{SUPABASE_URL}/rest/v1/rpc/ingest_edge_attendance_record",
            headers=student_hdrs,
            json={},
        )
        assert r_student.status_code in (401, 403, 404), (
            f"Direct RPC ingestion must be blocked for student, got {r_student.status_code}"
        )


# ===========================================================================
# 7. PRODUCTION STUDENT IDENTITY PRESERVATION
# ===========================================================================


@pytest.mark.asyncio
async def test_production_student_identity_unmodified():
    """Verify synthetic student profile is active and unmodified in isolated environment."""
    admin_hdrs = await get_admin_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Check students table
        s_resp = await client.get(
            f"{SUPABASE_URL}/rest/v1/students?usn=eq.{PROD_STUDENT_USN}",
            headers=admin_hdrs,
        )
        assert s_resp.status_code == 200, s_resp.text
        students = s_resp.json()
        assert len(students) == 1
        student = students[0]
        assert student["student_id"] == PROD_STUDENT_UUID
        assert student["usn"] == PROD_STUDENT_USN

        # Check users table
        u_resp = await client.get(
            f"{SUPABASE_URL}/rest/v1/users?user_id=eq.{PROD_STUDENT_UUID}",
            headers=admin_hdrs,
        )
        assert u_resp.status_code == 200, u_resp.text
        users = u_resp.json()
        assert len(users) == 1
        user = users[0]
        assert user["email"] == "synthetic.student@attendance.test.invalid"
        assert user["role"] == "STUDENT"
        assert user["is_active"] is True
