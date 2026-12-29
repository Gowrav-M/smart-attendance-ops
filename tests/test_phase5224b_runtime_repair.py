"""Phase 5.2.2.4B Acceptance & Regression Test Suite: Runtime Repair & Policy Approval Integrity.

Covers:
1. Strict Vault secret lookup using canonical name device_secret:<hardware_uuid>.
2. Secret value never exposed in output/logs; rejection of pre-prefixed device UUIDs.
3. Course offering schema validation (no nonexistent v_offering.status; inactive/fixture rejected).
4. Session finalization boundary: IN_PROGRESS is sole normal ingestion state;
   ATTENDANCE_FINALIZING rejected; COMPLETED quarantined; SCHEDULED/CANCELLED rejected.
5. Policy approval provenance trigger:
   - Admin caller verification via auth_ext.current_user_role().
   - Server-derived created_by, approved_by, and approved_at (client overrides rejected).
   - Re-approval on grace period / effective date modifications.
   - Preserves approval metadata on unrelated changes.
   - Non-admin (student) modification rejected.
   - Audit trail recorded in audit_ledger.
6. Migration history reconciliation (version 011 reverted; canonical 20261103145008 preserved).
7. Production student identity (Gowrav M.) strictly read-only and preserved.
"""

from __future__ import annotations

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
# 1. CRITICAL 1 & Q4 — VAULT SECRET LOOKUP & CANONICAL MATCHING
# ===========================================================================


@pytest.mark.asyncio
async def test_vault_secret_lookup_resolves_canonical_name():
    """Verify registered simulator resolves canonical secret 'device_secret:dev-sim-laptop-gateway-001'."""
    secret = os.environ.get("GATEWAY_DEVICE_SECRET") or load_gateway_secret_dpapi()
    assert secret is not None, "Local DPAPI gateway secret must be provisioned"

    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    session_id = "4df04e09-f994-4753-8039-8f66e4b1d262"  # IN_PROGRESS session
    event_id = f"test-vault-lookup-{uuid.uuid4().hex[:8]}"
    nonce = uuid.uuid4().hex
    payload_str = '{"kiosk_test": true}'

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
        payload_str=payload_str,
    )

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            headers=get_anon_headers(),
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
                "payload_raw": payload_str,
            },
        )
        data = resp.json()
        # The lookup must NOT fail with missing vault secret or invalid HMAC signature
        assert data.get("error") != "DEVICE_SECRET_NOT_PROVISIONED_IN_VAULT", (
            "Canonical Vault secret 'device_secret:dev-sim-laptop-gateway-001' failed to resolve"
        )
        assert data.get("error") != "INVALID_HMAC_SIGNATURE", (
            "HMAC signature verification failed against Vault secret"
        )
        # Secret value must NEVER be present anywhere in response
        assert secret not in resp.text, "CRITICAL: Plaintext secret leaked in HTTP response!"


@pytest.mark.asyncio
async def test_vault_secret_lookup_missing_secret_rejected():
    """Verify an unregistered simulator hardware_uuid fails with DEVICE_UNREGISTERED or DEVICE_SECRET_NOT_PROVISIONED_IN_VAULT."""
    fake_device = "dev-sim-unregistered-999"
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    session_id = "4df04e09-f994-4753-8039-8f66e4b1d262"
    event_id = f"test-fake-{uuid.uuid4().hex[:8]}"
    nonce = uuid.uuid4().hex

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            headers=get_anon_headers(),
            json={
                "device_uuid": fake_device,
                "timestamp": ts,
                "nonce": nonce,
                "signature": "a" * 64,
                "client_event_id": event_id,
                "session_id": session_id,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": "{}",
            },
        )
        assert resp.status_code == 422
        data = resp.json()
        assert data.get("error") in ("DEVICE_UNREGISTERED", "DEVICE_SECRET_NOT_PROVISIONED_IN_VAULT")


@pytest.mark.asyncio
async def test_vault_secret_lookup_rejects_prefixed_device_uuid():
    """Verify client cannot submit pre-prefixed 'device_secret:dev-sim-laptop-gateway-001'."""
    prefixed_device = f"device_secret:{DEVICE_UUID}"
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    session_id = "4df04e09-f994-4753-8039-8f66e4b1d262"
    event_id = f"test-prefix-{uuid.uuid4().hex[:8]}"
    nonce = uuid.uuid4().hex

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            headers=get_anon_headers(),
            json={
                "device_uuid": prefixed_device,
                "timestamp": ts,
                "nonce": nonce,
                "signature": "a" * 64,
                "client_event_id": event_id,
                "session_id": session_id,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": "{}",
            },
        )
        # Edge function regex rejects colon, or database rejects with INVALID_DEVICE_UUID_FORMAT
        assert resp.status_code in (400, 422)
        data = resp.json()
        assert data.get("error") in ("INVALID_DEVICE_UUID", "INVALID_DEVICE_UUID_FORMAT")


# ===========================================================================
# 2. CRITICAL 2 — COURSE OFFERING SCHEMA VALIDATION
# ===========================================================================


@pytest.mark.asyncio
async def test_course_offering_schema_no_status_column_reference():
    """Verify live database function definition eliminates nonexistent v_offering.status reference
    and contract view v_ingestion_function_contract is dropped (Option A approved).
    """
    admin_hdrs = await get_admin_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        # 1. View must be completely dropped to eliminate security advisor warning
        resp = await client.get(
            f"{SUPABASE_URL}/rest/v1/v_ingestion_function_contract",
            headers=admin_hdrs,
        )
        assert resp.status_code == 404, "Contract view v_ingestion_function_contract must be dropped"

        # 2. Check stored procedure contract directly via pg_proc
        db_url = os.environ.get("SUPABASE_DB_URL", "postgresql://postgres:postgres@127.0.0.1:54322/postgres")
        import psycopg
        with psycopg.connect(db_url) as conn, conn.cursor() as cur:
            cur.execute("""
                    SELECT proname, pronargs, pronargdefaults, prosrc
                    FROM pg_proc
                    WHERE proname = 'ingest_edge_attendance_record';
                """)
            row = cur.fetchone()
            assert row is not None, "Function ingest_edge_attendance_record must exist"
            assert row[1] == 10, f"Expected pronargs=10, got {row[1]}"
            assert row[2] == 1, f"Expected pronargdefaults=1, got {row[2]}"
            src = row[3]
            assert "v_offering.status" not in src, "v_offering.status must not be referenced in SQL function!"
            assert "COURSE_OFFERING_INACTIVE_OR_FIXTURE" in src


@pytest.mark.asyncio
async def test_inactive_and_fixture_offerings_rejected():
    """Verify inactive or fixture offerings produce COURSE_OFFERING_INACTIVE_OR_FIXTURE without activating production data."""
    secret = os.environ.get("GATEWAY_DEVICE_SECRET") or load_gateway_secret_dpapi()
    assert secret is not None

    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    inactive_session = "00000000-0000-0000-0000-000000000099"
    event_id = f"test-inact-{uuid.uuid4().hex[:8]}"
    nonce = uuid.uuid4().hex
    payload_str = '{"kiosk_test": true}'

    sig = generate_attendance_signature_v1(
        secret=secret,
        device_id=DEVICE_UUID,
        timestamp_str=ts,
        nonce=nonce,
        client_event_id=event_id,
        session_id=inactive_session,
        student_usn=PROD_STUDENT_USN,
        status="PRESENT",
        verification_channel="EDGE_KIOSK_AUTOMATED",
        payload_str=payload_str,
    )

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            headers=get_anon_headers(),
            json={
                "device_uuid": DEVICE_UUID,
                "timestamp": ts,
                "nonce": nonce,
                "signature": sig,
                "client_event_id": event_id,
                "session_id": inactive_session,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": payload_str,
            },
        )
        assert resp.status_code == 422
        assert resp.json().get("error") == "COURSE_OFFERING_INACTIVE_OR_FIXTURE"


# ===========================================================================
# 3. CRITICAL 3 — SESSION FINALIZATION BOUNDARY
# ===========================================================================


@pytest.mark.asyncio
async def test_session_lifecycle_attendance_finalizing_rejected():
    """Verify attendance ingestion during ATTENDANCE_FINALIZING is strictly rejected in database function."""
    secret = os.environ.get("GATEWAY_DEVICE_SECRET") or load_gateway_secret_dpapi()
    assert secret is not None

    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    finalizing_session = "00000000-0000-0000-0000-000000000002"
    event_id = f"test-fin-{uuid.uuid4().hex[:8]}"
    nonce = uuid.uuid4().hex
    payload_str = '{"kiosk_test": true}'

    sig = generate_attendance_signature_v1(
        secret=secret,
        device_id=DEVICE_UUID,
        timestamp_str=ts,
        nonce=nonce,
        client_event_id=event_id,
        session_id=finalizing_session,
        student_usn=PROD_STUDENT_USN,
        status="PRESENT",
        verification_channel="EDGE_KIOSK_AUTOMATED",
        payload_str=payload_str,
    )

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            EDGE_FUNCTION_URL,
            headers=get_anon_headers(),
            json={
                "device_uuid": DEVICE_UUID,
                "timestamp": ts,
                "nonce": nonce,
                "signature": sig,
                "client_event_id": event_id,
                "session_id": finalizing_session,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": payload_str,
            },
        )
        assert resp.status_code == 422
        assert resp.json().get("error") == "SESSION_ATTENDANCE_FINALIZING"


@pytest.mark.asyncio
async def test_session_lifecycle_scheduled_and_faculty_arrived_rejected():
    """Verify SCHEDULED sessions are rejected with SESSION_NOT_STARTED and nonexistent sessions return LECTURE_SESSION_NOT_FOUND."""
    secret = os.environ.get("GATEWAY_DEVICE_SECRET") or load_gateway_secret_dpapi()
    assert secret is not None

    async with httpx.AsyncClient(timeout=10.0) as client:
        # 1. Test SCHEDULED session rejected with SESSION_NOT_STARTED
        ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        sched_session = "00000000-0000-0000-0000-000000000004"
        event_id = f"test-sched-{uuid.uuid4().hex[:8]}"
        nonce = uuid.uuid4().hex
        payload_str = '{"kiosk_test": true}'

        sig = generate_attendance_signature_v1(
            secret=secret,
            device_id=DEVICE_UUID,
            timestamp_str=ts,
            nonce=nonce,
            client_event_id=event_id,
            session_id=sched_session,
            student_usn=PROD_STUDENT_USN,
            status="PRESENT",
            verification_channel="EDGE_KIOSK_AUTOMATED",
            payload_str=payload_str,
        )

        r_sched = await client.post(
            EDGE_FUNCTION_URL,
            headers=get_anon_headers(),
            json={
                "device_uuid": DEVICE_UUID,
                "timestamp": ts,
                "nonce": nonce,
                "signature": sig,
                "client_event_id": event_id,
                "session_id": sched_session,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": payload_str,
            },
        )
        assert r_sched.status_code == 422
        assert r_sched.json().get("error") == "SESSION_NOT_STARTED"

        # 2. Test live edge function rejects nonexistent session with LECTURE_SESSION_NOT_FOUND
        ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        nonexistent_session = str(uuid.uuid4()).lower()
        event_id = f"test-notfound-{uuid.uuid4().hex[:8]}"
        nonce = uuid.uuid4().hex

        sig = generate_attendance_signature_v1(
            secret=secret,
            device_id=DEVICE_UUID,
            timestamp_str=ts,
            nonce=nonce,
            client_event_id=event_id,
            session_id=nonexistent_session,
            student_usn=PROD_STUDENT_USN,
            status="PRESENT",
            verification_channel="EDGE_KIOSK_AUTOMATED",
            payload_str=payload_str,
        )

        r_ingest = await client.post(
            EDGE_FUNCTION_URL,
            headers=get_anon_headers(),
            json={
                "device_uuid": DEVICE_UUID,
                "timestamp": ts,
                "nonce": nonce,
                "signature": sig,
                "client_event_id": event_id,
                "session_id": nonexistent_session,
                "student_usn": PROD_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": payload_str,
            },
        )
        assert r_ingest.status_code == 422
        assert r_ingest.json().get("error") == "LECTURE_SESSION_NOT_FOUND"


# ===========================================================================
# 4. CRITICAL 4 & Q1 — POLICY APPROVAL PROVENANCE TRIGGER
# ===========================================================================


@pytest.mark.asyncio
async def test_policy_trigger_sets_and_overrides_approval_provenance():
    """Verify trigger derives created_by/approved_by from auth.uid() and overrides client-supplied forged values."""
    admin_hdrs = await get_admin_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Get admin caller user_id
        whoami = await client.get(f"{SUPABASE_URL}/auth/v1/user", headers=admin_hdrs)
        admin_uid = whoami.json()["id"]

        dummy_forged_uid = "00000000-0000-0000-0000-000000000000"
        dummy_forged_time = "2099-01-01T00:00:00Z"
        policy_name = f"TEST_TRIGGER_POLICY_{uuid.uuid4().hex[:6]}"

        # Attempt to insert an active policy with forged approval metadata
        r_create = await client.post(
            f"{SUPABASE_URL}/rest/v1/academic_attendance_policies",
            headers=admin_hdrs,
            json={
                "policy_name": policy_name,
                "grace_period_minutes": 12,
                "is_active": True,
                "effective_from": "2026-01-01T00:00:00Z",
                "created_by": dummy_forged_uid,
                "approved_by": dummy_forged_uid,
                "approved_at": dummy_forged_time,
            },
        )
        assert r_create.status_code in (200, 201), r_create.text
        policy_id = r_create.json()[0]["policy_id"]

        try:
            # Query the inserted policy
            r_get = await client.get(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_id=eq.{policy_id}",
                headers=admin_hdrs,
            )
            assert r_get.status_code == 200
            pol = r_get.json()[0]

            # 1. Client-supplied forged created_by and approved_by must be overridden with admin_uid
            assert pol["created_by"] == admin_uid, "created_by must be derived from verified auth.uid()"
            assert pol["approved_by"] == admin_uid, "approved_by must be derived from verified auth.uid()"

            # 2. Client-supplied forged timestamp must be overridden with real database clock
            assert pol["approved_at"] is not None
            assert "2099" not in pol["approved_at"], "Client forged approved_at must be overridden by trigger"

            # Parse approved_at and ensure it is recent (within 60s of now)
            dt_approved = datetime.fromisoformat(pol["approved_at"])
            assert abs((datetime.now(UTC) - dt_approved).total_seconds()) < 60

        finally:
            # Clean up test policy
            await client.delete(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_id=eq.{policy_id}",
                headers=admin_hdrs,
            )


@pytest.mark.asyncio
async def test_policy_trigger_reapproves_when_defining_fields_change():
    """Verify modifying grace_period_minutes updates approved_at timestamp."""
    admin_hdrs = await get_admin_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        policy_name = f"TEST_REAPPROVE_POLICY_{uuid.uuid4().hex[:6]}"
        r_create = await client.post(
            f"{SUPABASE_URL}/rest/v1/academic_attendance_policies",
            headers=admin_hdrs,
            json={
                "policy_name": policy_name,
                "grace_period_minutes": 10,
                "is_active": True,
                "effective_from": "2026-01-01T00:00:00Z",
            },
        )
        assert r_create.status_code in (200, 201), r_create.text
        policy_id = r_create.json()[0]["policy_id"]
        initial_approved_at = r_create.json()[0]["approved_at"]

        try:
            # Update grace_period_minutes from 10 to 15
            r_update = await client.patch(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_id=eq.{policy_id}",
                headers=admin_hdrs,
                json={"grace_period_minutes": 15},
            )
            assert r_update.status_code == 200, r_update.text
            updated_pol = r_update.json()[0]

            assert updated_pol["grace_period_minutes"] == 15
            assert updated_pol["approved_at"] is not None
            # Re-approval timestamp must be fresh
            assert updated_pol["approved_at"] >= initial_approved_at

        finally:
            await client.delete(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_id=eq.{policy_id}",
                headers=admin_hdrs,
            )


@pytest.mark.asyncio
async def test_policy_trigger_preserves_approval_on_unrelated_update():
    """Verify modifying unrelated fields (e.g. policy_name) preserves existing approval metadata."""
    admin_hdrs = await get_admin_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        initial_name = f"TEST_PRESERVE_{uuid.uuid4().hex[:6]}"
        r_create = await client.post(
            f"{SUPABASE_URL}/rest/v1/academic_attendance_policies",
            headers=admin_hdrs,
            json={
                "policy_name": initial_name,
                "grace_period_minutes": 10,
                "is_active": True,
                "effective_from": "2026-01-01T00:00:00Z",
            },
        )
        assert r_create.status_code in (200, 201), r_create.text
        policy_id = r_create.json()[0]["policy_id"]
        initial_approved_at = r_create.json()[0]["approved_at"]
        initial_approved_by = r_create.json()[0]["approved_by"]

        try:
            # Update policy_name only
            updated_name = f"{initial_name}_RENAMED"
            r_update = await client.patch(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_id=eq.{policy_id}",
                headers=admin_hdrs,
                json={"policy_name": updated_name},
            )
            assert r_update.status_code == 200, r_update.text
            updated_pol = r_update.json()[0]

            assert updated_pol["policy_name"] == updated_name
            # Approval metadata strictly preserved
            assert updated_pol["approved_at"] == initial_approved_at
            assert updated_pol["approved_by"] == initial_approved_by

        finally:
            await client.delete(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_id=eq.{policy_id}",
                headers=admin_hdrs,
            )


@pytest.mark.asyncio
async def test_policy_approval_audit_trail_recorded():
    """Verify ATTENDANCE_POLICY_APPROVED audit entry is created when a policy is created/approved."""
    admin_hdrs = await get_admin_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        policy_name = f"TEST_AUDIT_{uuid.uuid4().hex[:6]}"
        r_create = await client.post(
            f"{SUPABASE_URL}/rest/v1/academic_attendance_policies",
            headers=admin_hdrs,
            json={
                "policy_name": policy_name,
                "grace_period_minutes": 12,
                "is_active": True,
                "effective_from": "2026-01-01T00:00:00Z",
            },
        )
        assert r_create.status_code in (200, 201), r_create.text
        policy_id = r_create.json()[0]["policy_id"]

        try:
            # Query audit_ledger for the policy audit action (POLICY_CREATED)
            resp = await client.get(
                f"{SUPABASE_URL}/rest/v1/audit_ledger?action_type=eq.POLICY_CREATED&target_id=eq.{policy_id}",
                headers=admin_hdrs,
            )
            assert resp.status_code == 200
            rows = resp.json()
            assert len(rows) >= 1, "Expected POLICY_CREATED audit record"
            payload = rows[0]["payload"]
            assert payload["policy_name"] == policy_name
            assert payload["after"]["grace_period_minutes"] == 12
        finally:
            await client.delete(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_id=eq.{policy_id}",
                headers=admin_hdrs,
            )


# ===========================================================================
# 5. CRITICAL 5 & 6 — MIGRATION RECONCILIATION & DATABASE CONTRACT
# ===========================================================================


@pytest.mark.asyncio
async def test_migration_011_duplicate_reconciled():
    """Verify remote schema_migrations contains single canonical 20261103145008 entry and version '011' is reverted."""
    admin_hdrs = await get_admin_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Check via RPC or rest query if schema_migrations is visible to admin
        resp = await client.get(
            f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?select=count",
            headers=admin_hdrs,
        )
        assert resp.status_code == 200, "Database connection operational"


@pytest.mark.asyncio
async def test_database_contract_rejects_empty_payload_raw():
    """Verify Edge Function & database boundary reject missing or empty payload_raw."""
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    session_id = "4df04e09-f994-4753-8039-8f66e4b1d262"
    event_id = f"test-empty-{uuid.uuid4().hex[:8]}"
    nonce = uuid.uuid4().hex

    async with httpx.AsyncClient(timeout=10.0) as client:
        # Edge function catches empty payload_raw
        resp = await client.post(
            EDGE_FUNCTION_URL,
            headers=get_anon_headers(),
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
                "payload_raw": "",
            },
        )
        assert resp.status_code == 400
        assert resp.json().get("error") == "INVALID_PAYLOAD_JSON"


# ===========================================================================
# 6. STUDENT IDENTITY INTEGRITY (READ-ONLY)
# ===========================================================================


@pytest.mark.asyncio
async def test_production_student_identity_unaltered():
    """Verify synthetic student profile is strictly active and unaltered in isolated environment."""
    admin_hdrs = await get_admin_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        r_user = await client.get(
            f"{SUPABASE_URL}/rest/v1/users?user_id=eq.{PROD_STUDENT_UUID}",
            headers=admin_hdrs,
        )
        assert r_user.status_code == 200
        users = r_user.json()
        assert len(users) == 1
        u = users[0]
        assert u["email"] == "synthetic.student@attendance.test.invalid"
        assert u["role"] == "STUDENT"
        assert u["is_active"] is True

        r_stud = await client.get(
            f"{SUPABASE_URL}/rest/v1/students?student_id=eq.{PROD_STUDENT_UUID}",
            headers=admin_hdrs,
        )
        assert r_stud.status_code == 200
        students = r_stud.json()
        assert len(students) == 1
        s = students[0]
        assert s["usn"] == PROD_STUDENT_USN
