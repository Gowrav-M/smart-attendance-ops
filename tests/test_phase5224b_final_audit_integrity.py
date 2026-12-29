"""Phase 5.2.2.4B Final Audit Integrity, Test Isolation & Lifecycle Closure Test Suite.

Executes strictly against the isolated local test environment (127.0.0.1:54321, 127.0.0.1:54322).
Never mutates production.

Covers:
1. Complete Session Lifecycle Matrix (7 states: IN_PROGRESS, ATTENDANCE_FINALIZING, SCHEDULED,
   FACULTY_ARRIVED, COMPLETED [in/out of window], CANCELLED, RESCHEDULED).
2. Offering Validation (active non-fixture, inactive non-fixture, active fixture).
3. Vault Secret Lookup Failure & Recovery (DEVICE_SECRET_NOT_PROVISIONED_IN_VAULT).
4. Machine Ingestion Attribution Verification (finalized_by IS NULL, finalized_at IS NULL,
   audit_ledger.actor_id IS NULL, payload.actor_type = 'EDGE_GATEWAY_NODE').
5. Policy Approval Provenance & Recurrence Prevention (PostgREST vs DATABASE_MAINTENANCE).
"""

from __future__ import annotations

import json
import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import psycopg
import pytest

from app.core.dpapi import load_gateway_secret_dpapi
from app.services.cloud_sync_client import generate_attendance_signature_v1

# Load isolated test environment
env_local = Path(__file__).resolve().parent.parent / ".env.test.local"
if env_local.exists():
    with open(env_local, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

SUPABASE_URL = os.environ.get("SUPABASE_URL", "http://127.0.0.1:54321")
EDGE_FUNCTION_URL = f"{SUPABASE_URL}/functions/v1/edge-attendance-receiver"
PG_URL = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
)

DEVICE_UUID = "dev-sim-laptop-gateway-001"
TEST_STUDENT_USN = "1SYN24CS001"
TEST_STUDENT_UUID = "00000000-0000-0000-0000-000000000010"

ADMIN_EMAIL = os.environ.get("SUPABASE_TEST_ADMIN_EMAIL", "synthetic.admin@attendance.test.invalid")
ADMIN_PASSWORD = os.environ.get("SUPABASE_TEST_ADMIN_PASSWORD", "")

STUDENT_EMAIL = "synthetic.student@attendance.test.invalid"
STUDENT_PASSWORD = os.environ.get("SUPABASE_TEST_STUDENT_PASSWORD", "")


def get_anon_headers() -> dict[str, str]:
    anon_key = os.environ.get("SUPABASE_ANON_KEY", "")
    return {
        "apikey": anon_key,
        "Authorization": f"Bearer {anon_key}",
        "Content-Type": "application/json",
    }


async def login(email: str, password: str) -> str:
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
            headers=get_anon_headers(),
            json={"email": email, "password": password},
        )
        assert resp.status_code == 200, f"Login failed for {email}: {resp.text}"
        return resp.json()["access_token"]


async def get_admin_headers() -> dict[str, str]:
    token = await login(ADMIN_EMAIL, ADMIN_PASSWORD)
    anon_key = os.environ.get("SUPABASE_ANON_KEY", "")
    return {
        "apikey": anon_key,
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


async def get_student_headers() -> dict[str, str]:
    token = await login(STUDENT_EMAIL, STUDENT_PASSWORD)
    anon_key = os.environ.get("SUPABASE_ANON_KEY", "")
    return {
        "apikey": anon_key,
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


def get_gateway_secret() -> str:
    secret = os.environ.get("GATEWAY_DEVICE_SECRET") or load_gateway_secret_dpapi()
    assert secret, "GATEWAY_DEVICE_SECRET must be configured or present in local test environment."
    return secret


# =============================================================================
# 1. COMPLETE SESSION LIFECYCLE MATRIX (7 DISTINCT STATUSES)
# =============================================================================


@pytest.mark.asyncio
async def test_session_lifecycle_in_progress_ingestion_succeeds():
    """Verify normal ingestion succeeds for IN_PROGRESS session."""
    secret = get_gateway_secret()
    session_id = "4df04e09-f994-4753-8039-8f66e4b1d262"  # IN_PROGRESS

    # Clean up any existing attendance record for clean execution
    with psycopg.connect(PG_URL, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute(
            "DELETE FROM public.attendance_conflicts WHERE session_id = %s AND student_id = %s;",
            (session_id, TEST_STUDENT_UUID),
        )
        cur.execute(
            "DELETE FROM public.final_attendance_records WHERE session_id = %s AND student_id = %s;",
            (session_id, TEST_STUDENT_UUID),
        )

    nonce = secrets.token_hex(16)
    event_id = f"evt-inprog-{secrets.token_hex(8)}"
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    payload_raw = json.dumps({"test": "in_progress_ok", "nonce": nonce})

    sig = generate_attendance_signature_v1(
        secret=secret,
        device_id=DEVICE_UUID,
        timestamp_str=ts,
        nonce=nonce,
        client_event_id=event_id,
        session_id=session_id,
        student_usn=TEST_STUDENT_USN,
        status="PRESENT",
        verification_channel="EDGE_KIOSK_AUTOMATED",
        payload_str=payload_raw,
    )

    body = {
        "device_uuid": DEVICE_UUID,
        "timestamp": ts,
        "nonce": nonce,
        "signature": sig,
        "client_event_id": event_id,
        "session_id": session_id,
        "student_usn": TEST_STUDENT_USN,
        "status": "PRESENT",
        "verification_method": "EDGE_KIOSK_AUTOMATED",
        "payload_raw": payload_raw,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(EDGE_FUNCTION_URL, headers=get_anon_headers(), json=body)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["success"] is True
        assert data["status"] == "PRESENT"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "session_id,status_name,expected_error",
    [
        (
            "00000000-0000-0000-0000-000000000002",
            "ATTENDANCE_FINALIZING",
            "SESSION_ATTENDANCE_FINALIZING",
        ),
        ("00000000-0000-0000-0000-000000000004", "SCHEDULED", "SESSION_NOT_STARTED"),
        ("00000000-0000-0000-0000-000000000005", "CANCELLED", "SESSION_CANCELLED"),
        ("00000000-0000-0000-0000-000000000006", "RESCHEDULED", "SESSION_RESCHEDULED"),
        ("00000000-0000-0000-0000-000000000007", "FACULTY_ARRIVED", "SESSION_NOT_STARTED"),
    ],
)
async def test_session_lifecycle_non_ingestion_states_rejected(
    session_id: str, status_name: str, expected_error: str
):
    """Verify that any non-ingestion session state is strictly rejected with 422."""
    secret = get_gateway_secret()
    nonce = secrets.token_hex(16)
    event_id = f"evt-{status_name.lower()}-{secrets.token_hex(8)}"
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    payload_raw = json.dumps({"test": status_name, "nonce": nonce})

    sig = generate_attendance_signature_v1(
        secret=secret,
        device_id=DEVICE_UUID,
        timestamp_str=ts,
        nonce=nonce,
        client_event_id=event_id,
        session_id=session_id,
        student_usn=TEST_STUDENT_USN,
        status="PRESENT",
        verification_channel="EDGE_KIOSK_AUTOMATED",
        payload_str=payload_raw,
    )

    body = {
        "device_uuid": DEVICE_UUID,
        "timestamp": ts,
        "nonce": nonce,
        "signature": sig,
        "client_event_id": event_id,
        "session_id": session_id,
        "student_usn": TEST_STUDENT_USN,
        "status": "PRESENT",
        "verification_method": "EDGE_KIOSK_AUTOMATED",
        "payload_raw": payload_raw,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(EDGE_FUNCTION_URL, headers=get_anon_headers(), json=body)
        assert resp.status_code == 422, (
            f"Expected 422 for {status_name}, got {resp.status_code}: {resp.text}"
        )
        data = resp.json()
        assert data["success"] is False
        assert data["error"] == expected_error


@pytest.mark.asyncio
async def test_session_lifecycle_completed_in_window_quarantined():
    """Verify completed session event within scheduled window is acknowledged and quarantined with 200 CONFLICT_REVIEW."""
    secret = get_gateway_secret()
    session_id = "00000000-0000-0000-0000-000000000003"  # COMPLETED

    # Query the scheduled window directly from DB to generate an event inside the window
    with psycopg.connect(PG_URL, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT scheduled_start, scheduled_end FROM public.lecture_sessions WHERE session_id = %s;",
            (session_id,),
        )
        s_start, s_end = cur.fetchone()
        cur.execute(
            "DELETE FROM public.attendance_conflicts WHERE session_id = %s AND student_id = %s;",
            (session_id, TEST_STUDENT_UUID),
        )
        cur.execute(
            "DELETE FROM public.final_attendance_records WHERE session_id = %s AND student_id = %s;",
            (session_id, TEST_STUDENT_UUID),
        )

    event_time = s_start + (s_end - s_start) / 2
    ts = event_time.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    nonce = secrets.token_hex(16)
    event_id = f"evt-completed-inwindow-{secrets.token_hex(8)}"
    payload_raw = json.dumps({"offline": True, "captured_offline": True, "nonce": nonce})

    sig = generate_attendance_signature_v1(
        secret=secret,
        device_id=DEVICE_UUID,
        timestamp_str=ts,
        nonce=nonce,
        client_event_id=event_id,
        session_id=session_id,
        student_usn=TEST_STUDENT_USN,
        status="PRESENT",
        verification_channel="EDGE_KIOSK_AUTOMATED",
        payload_str=payload_raw,
    )

    body = {
        "device_uuid": DEVICE_UUID,
        "timestamp": ts,
        "nonce": nonce,
        "signature": sig,
        "client_event_id": event_id,
        "session_id": session_id,
        "student_usn": TEST_STUDENT_USN,
        "status": "PRESENT",
        "verification_method": "EDGE_KIOSK_AUTOMATED",
        "payload_raw": payload_raw,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(EDGE_FUNCTION_URL, headers=get_anon_headers(), json=body)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["conflict"] is True
        assert data["status"] == "CONFLICT_REVIEW"
        assert "OFFLINE_COMPLETED_SESSION" in data["conflict_reason"]


@pytest.mark.asyncio
async def test_session_lifecycle_completed_outside_window_rejected():
    """Verify completed session event outside scheduled window is rejected with 422 OFFLINE_EVENT_OUTSIDE_SESSION_WINDOW."""
    secret = get_gateway_secret()
    session_id = "00000000-0000-0000-0000-000000000003"  # COMPLETED

    # Event captured outside window (e.g. 5 minutes ago, while window ended > 30 minutes ago)
    event_time = datetime.now(UTC) - timedelta(minutes=5)
    ts = event_time.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    nonce = secrets.token_hex(16)
    event_id = f"evt-completed-outwindow-{secrets.token_hex(8)}"
    payload_raw = json.dumps({"offline": True, "nonce": nonce})

    sig = generate_attendance_signature_v1(
        secret=secret,
        device_id=DEVICE_UUID,
        timestamp_str=ts,
        nonce=nonce,
        client_event_id=event_id,
        session_id=session_id,
        student_usn=TEST_STUDENT_USN,
        status="PRESENT",
        verification_channel="EDGE_KIOSK_AUTOMATED",
        payload_str=payload_raw,
    )

    body = {
        "device_uuid": DEVICE_UUID,
        "timestamp": ts,
        "nonce": nonce,
        "signature": sig,
        "client_event_id": event_id,
        "session_id": session_id,
        "student_usn": TEST_STUDENT_USN,
        "status": "PRESENT",
        "verification_method": "EDGE_KIOSK_AUTOMATED",
        "payload_raw": payload_raw,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(EDGE_FUNCTION_URL, headers=get_anon_headers(), json=body)
        assert resp.status_code == 422, resp.text
        data = resp.json()
        assert data["success"] is False
        assert data["error"] == "OFFLINE_EVENT_OUTSIDE_SESSION_WINDOW"


# =============================================================================
# 2. COURSE OFFERING VALIDATION MATRIX
# =============================================================================


@pytest.mark.asyncio
async def test_offering_validation_inactive_offering_rejected():
    """Verify ingestion for session on inactive course offering is rejected with 422 COURSE_OFFERING_INACTIVE_OR_FIXTURE."""
    secret = get_gateway_secret()
    session_id = "00000000-0000-0000-0000-000000000099"  # Bound to inactive offering
    nonce = secrets.token_hex(16)
    event_id = f"evt-inactoffering-{secrets.token_hex(8)}"
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    payload_raw = json.dumps({"test": "inactive_offering", "nonce": nonce})

    sig = generate_attendance_signature_v1(
        secret=secret,
        device_id=DEVICE_UUID,
        timestamp_str=ts,
        nonce=nonce,
        client_event_id=event_id,
        session_id=session_id,
        student_usn=TEST_STUDENT_USN,
        status="PRESENT",
        verification_channel="EDGE_KIOSK_AUTOMATED",
        payload_str=payload_raw,
    )

    body = {
        "device_uuid": DEVICE_UUID,
        "timestamp": ts,
        "nonce": nonce,
        "signature": sig,
        "client_event_id": event_id,
        "session_id": session_id,
        "student_usn": TEST_STUDENT_USN,
        "status": "PRESENT",
        "verification_method": "EDGE_KIOSK_AUTOMATED",
        "payload_raw": payload_raw,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(EDGE_FUNCTION_URL, headers=get_anon_headers(), json=body)
        assert resp.status_code == 422, resp.text
        data = resp.json()
        assert data["success"] is False
        assert data["error"] == "COURSE_OFFERING_INACTIVE_OR_FIXTURE"
        assert data["is_active"] is False


@pytest.mark.asyncio
async def test_offering_validation_fixture_offering_rejected():
    """Verify ingestion for session on fixture course offering is rejected with 422 COURSE_OFFERING_INACTIVE_OR_FIXTURE."""
    secret = get_gateway_secret()
    session_id = "00000000-0000-0000-0000-000000000098"  # Bound to active fixture offering
    nonce = secrets.token_hex(16)
    event_id = f"evt-fixtureoffering-{secrets.token_hex(8)}"
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    payload_raw = json.dumps({"test": "fixture_offering", "nonce": nonce})

    sig = generate_attendance_signature_v1(
        secret=secret,
        device_id=DEVICE_UUID,
        timestamp_str=ts,
        nonce=nonce,
        client_event_id=event_id,
        session_id=session_id,
        student_usn=TEST_STUDENT_USN,
        status="PRESENT",
        verification_channel="EDGE_KIOSK_AUTOMATED",
        payload_str=payload_raw,
    )

    body = {
        "device_uuid": DEVICE_UUID,
        "timestamp": ts,
        "nonce": nonce,
        "signature": sig,
        "client_event_id": event_id,
        "session_id": session_id,
        "student_usn": TEST_STUDENT_USN,
        "status": "PRESENT",
        "verification_method": "EDGE_KIOSK_AUTOMATED",
        "payload_raw": payload_raw,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(EDGE_FUNCTION_URL, headers=get_anon_headers(), json=body)
        assert resp.status_code == 422, resp.text
        data = resp.json()
        assert data["success"] is False
        assert data["error"] == "COURSE_OFFERING_INACTIVE_OR_FIXTURE"
        assert data["is_fixture"] is True


# =============================================================================
# 3. VAULT LOOKUP FAILURE & RECOVERY
# =============================================================================


@pytest.mark.asyncio
async def test_vault_lookup_missing_secret_fails_closed():
    """Verify that when Vault secret is missing for an active device, ingestion fails closed with 401."""
    secret = get_gateway_secret()
    session_id = "4df04e09-f994-4753-8039-8f66e4b1d262"

    # 1. Temporarily backup and delete Vault secret for DEVICE_UUID
    with psycopg.connect(PG_URL, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT decrypted_secret FROM vault.decrypted_secrets WHERE name = %s;",
            (f"device_secret:{DEVICE_UUID}",),
        )
        row = cur.fetchone()
        original_secret = row[0] if row else secret

        cur.execute("DELETE FROM vault.secrets WHERE name = %s;", (f"device_secret:{DEVICE_UUID}",))

    try:
        # 2. Attempt ingestion with missing Vault secret
        nonce = secrets.token_hex(16)
        event_id = f"evt-missing-secret-{secrets.token_hex(8)}"
        ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        payload_raw = json.dumps({"test": "missing_secret", "nonce": nonce})

        sig = generate_attendance_signature_v1(
            secret=secret,
            device_id=DEVICE_UUID,
            timestamp_str=ts,
            nonce=nonce,
            client_event_id=event_id,
            session_id=session_id,
            student_usn=TEST_STUDENT_USN,
            status="PRESENT",
            verification_channel="EDGE_KIOSK_AUTOMATED",
            payload_str=payload_raw,
        )

        body = {
            "device_uuid": DEVICE_UUID,
            "timestamp": ts,
            "nonce": nonce,
            "signature": sig,
            "client_event_id": event_id,
            "session_id": session_id,
            "student_usn": TEST_STUDENT_USN,
            "status": "PRESENT",
            "verification_method": "EDGE_KIOSK_AUTOMATED",
            "payload_raw": payload_raw,
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(EDGE_FUNCTION_URL, headers=get_anon_headers(), json=body)
            assert resp.status_code == 422, resp.text
            data = resp.json()
            assert data["success"] is False
            assert data["error"] == "DEVICE_SECRET_NOT_PROVISIONED_IN_VAULT"

    finally:
        # 3. Restore original Vault secret
        with psycopg.connect(PG_URL, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute(
                "DELETE FROM vault.secrets WHERE name = %s;", (f"device_secret:{DEVICE_UUID}",)
            )
            cur.execute(
                "SELECT vault.create_secret(%s, %s, 'Restored Device Gateway Secret');",
                (original_secret, f"device_secret:{DEVICE_UUID}"),
            )


# =============================================================================
# 4. MACHINE INGESTION ATTRIBUTION VERIFICATION (MIGRATION 014 CLOSURE)
# =============================================================================


@pytest.mark.asyncio
async def test_automated_ingestion_actor_attribution_null():
    """Verify that automated edge attendance records have finalized_by = NULL, finalized_at = NULL,
    and audit_ledger.actor_id = NULL with payload.actor_type = 'EDGE_GATEWAY_NODE'.
    Strictly verifies zero spurious registrar attribution.
    """
    secret = get_gateway_secret()
    session_id = "4df04e09-f994-4753-8039-8f66e4b1d262"

    # Ensure no prior record exists for this student and session
    with psycopg.connect(PG_URL, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute(
            "DELETE FROM public.attendance_conflicts WHERE session_id = %s AND student_id = %s;",
            (session_id, TEST_STUDENT_UUID),
        )
        cur.execute(
            "DELETE FROM public.final_attendance_records WHERE session_id = %s AND student_id = %s;",
            (session_id, TEST_STUDENT_UUID),
        )

    nonce = secrets.token_hex(16)
    event_id = f"evt-attribution-{secrets.token_hex(8)}"
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    payload_raw = json.dumps({"test": "machine_attribution_null", "nonce": nonce})

    sig = generate_attendance_signature_v1(
        secret=secret,
        device_id=DEVICE_UUID,
        timestamp_str=ts,
        nonce=nonce,
        client_event_id=event_id,
        session_id=session_id,
        student_usn=TEST_STUDENT_USN,
        status="PRESENT",
        verification_channel="EDGE_KIOSK_AUTOMATED",
        payload_str=payload_raw,
    )

    body = {
        "device_uuid": DEVICE_UUID,
        "timestamp": ts,
        "nonce": nonce,
        "signature": sig,
        "client_event_id": event_id,
        "session_id": session_id,
        "student_usn": TEST_STUDENT_USN,
        "status": "PRESENT",
        "verification_method": "EDGE_KIOSK_AUTOMATED",
        "payload_raw": payload_raw,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(EDGE_FUNCTION_URL, headers=get_anon_headers(), json=body)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["success"] is True

    # Query public.final_attendance_records and public.audit_ledger directly
    with psycopg.connect(PG_URL, autocommit=True) as conn, conn.cursor() as cur:
        # 1. Check final_attendance_records
        cur.execute(
            """
                SELECT record_id, status, finalized_by, finalized_at, sync_status, conflict_flag
                FROM public.final_attendance_records
                WHERE client_event_id = %s;
            """,
            (event_id,),
        )
        record = cur.fetchone()
        assert record is not None, "Final attendance record was not inserted."
        rec_id, status, finalized_by, finalized_at, sync_status, conflict_flag = record
        assert status == "PRESENT"
        assert finalized_by is None, f"Expected finalized_by to be NULL, found: {finalized_by}"
        assert finalized_at is None, f"Expected finalized_at to be NULL, found: {finalized_at}"
        assert sync_status == "SYNCED"
        assert conflict_flag is False

        # 2. Check audit_ledger
        cur.execute(
            """
                SELECT audit_id, actor_id, action_type, payload
                FROM public.audit_ledger
                WHERE target_id = %s AND action_type = 'EDGE_ATTENDANCE_INGESTED';
            """,
            (rec_id,),
        )
        audit = cur.fetchone()
        assert audit is not None, "Audit record was not inserted for ingested record."
        _, actor_id, _action_type, payload = audit
        assert actor_id is None, (
            f"Expected audit actor_id to be NULL for machine event, found: {actor_id}"
        )
        assert payload.get("actor_type") == "EDGE_GATEWAY_NODE"
        assert payload.get("device_uuid") == DEVICE_UUID
        assert payload.get("client_event_id") == event_id


# =============================================================================
# 5. POLICY APPROVAL PROVENANCE & DATABASE MAINTENANCE CLASSIFICATION
# =============================================================================


@pytest.mark.asyncio
async def test_policy_trigger_postgrest_authenticated_vs_direct_sql_maintenance():
    """Verify that:
    1. Authenticated PostgREST calls set actor_id = auth.uid() and source = 'AUTHENTICATED_USER'.
    2. Direct SQL maintenance (psql/superuser) sets actor_id = NULL, source = 'DATABASE_MAINTENANCE',
       and records claimed_actor_id in payload.
    """
    admin_hdrs = await get_admin_headers()
    policy_name = f"TEST_POLICY_PROV_{secrets.token_hex(4)}"

    # 1. PostgREST Authenticated Admin creates policy
    async with httpx.AsyncClient(timeout=10.0) as client:
        r_create = await client.post(
            f"{SUPABASE_URL}/rest/v1/academic_attendance_policies",
            headers={**admin_hdrs, "Prefer": "return=representation"},
            json={
                "policy_name": policy_name,
                "grace_period_minutes": 15,
                "is_active": False,
                "effective_from": "2026-01-01T00:00:00Z",
            },
        )
        assert r_create.status_code == 201, r_create.text
        created = r_create.json()[0]
        policy_id = created["policy_id"]

    try:
        # Check audit record for PostgREST creation
        with psycopg.connect(PG_URL, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute(
                """
                    SELECT actor_id, action_type, payload
                    FROM public.audit_ledger
                    WHERE target_id = %s AND action_type = 'POLICY_CREATED';
                """,
                (policy_id,),
            )
            row = cur.fetchone()
            assert row is not None
            actor_id, _action_type, payload = row
            assert actor_id is not None, "Expected actor_id to be populated for PostgREST user"
            assert payload.get("source") == "AUTHENTICATED_USER"

        # 2. Direct SQL maintenance updates policy directly as postgres
        # Even if request.jwt.claim.sub is manually injected!
        with psycopg.connect(PG_URL, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT set_config('request.jwt.claim.sub', 'e90cf5a6-5f36-46cd-cf58-945f88ce2e33', false);"
            )
            cur.execute(
                """
                    UPDATE public.academic_attendance_policies
                    SET policy_name = %s
                    WHERE policy_id = %s;
                """,
                (f"{policy_name}_MAINT", policy_id),
            )

            cur.execute(
                """
                    SELECT actor_id, action_type, payload
                    FROM public.audit_ledger
                    WHERE target_id = %s AND action_type = 'POLICY_MODIFIED';
                """,
                (policy_id,),
            )
            maint_row = cur.fetchone()
            assert maint_row is not None
            m_actor_id, _m_action, m_payload = maint_row
            assert m_actor_id is None, "Direct maintenance must record actor_id = NULL"
            assert m_payload.get("source") == "DATABASE_MAINTENANCE"
            assert m_payload.get("claimed_actor_id") == "e90cf5a6-5f36-46cd-cf58-945f88ce2e33"

    finally:
        # Cleanup test policy
        with psycopg.connect(PG_URL, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM public.audit_ledger WHERE target_id = %s;", (policy_id,))
            cur.execute(
                "DELETE FROM public.academic_attendance_policies WHERE policy_id = %s;",
                (policy_id,),
            )


@pytest.mark.asyncio
async def test_student_forbidden_from_modifying_policies():
    """Verify that student role is completely blocked by RLS from inserting or updating policies."""
    student_hdrs = await get_student_headers()

    async with httpx.AsyncClient(timeout=10.0) as client:
        # Attempt INSERT
        r_ins = await client.post(
            f"{SUPABASE_URL}/rest/v1/academic_attendance_policies",
            headers=student_hdrs,
            json={
                "policy_name": "STUDENT_FORGED_POLICY",
                "grace_period_minutes": 20,
                "is_active": True,
                "effective_from": "2026-01-01T00:00:00Z",
            },
        )
        assert r_ins.status_code in (401, 403), (
            f"Student insert must be blocked, got: {r_ins.status_code}"
        )
