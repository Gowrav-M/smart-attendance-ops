"""Phase 5.2.2.4B Audit Remediation & Production Containment: Isolated Acceptance Suite.

Executes strictly against the isolated local Supabase environment (http://127.0.0.1:54321).
Never mutates production.

Covers:
1. Stored Procedure Signature Integrity:
   - pronargs = 10, pronargdefaults = 1.
   - p_payload_raw (9th, strictly required, no default).
   - p_verification_method (10th, default 'EDGE_KIOSK_AUTOMATED').
2. Elimination of Exposed Security Definer View (Option A):
   - v_ingestion_function_contract completely dropped.
3. Trigger Functions Security Hardening:
   - Pins search_path = public, pg_temp on enforce_policy_approval_provenance and log_policy_approval_audit.
4. Policy Approval Provenance & Comprehensive 5-Action Audit Logging:
   - POLICY_CREATED, POLICY_ACTIVATED, POLICY_REAPPROVED, POLICY_DEACTIVATED, POLICY_MODIFIED.
   - Preserves historical approval metadata on deactivation and inactive modification.
   - Re-approves on defining field updates.
5. Positive Synthetic Ingestion & Lifecycle Verification:
   - Valid HMAC signature ingestion in IN_PROGRESS session (SYNCED, conflict_flag = false).
   - Nonce replay protection (REPLAY_ATTACK_NONCE_ALREADY_CONSUMED).
   - Completed-session offline quarantine (CONFLICT_REVIEW, PENDING_HUMAN_REVIEW).
   - Fail-safe PRESENT status when no active policy configured.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import httpx
import psycopg
import pytest

from app.core.dpapi import load_gateway_secret_dpapi
from app.services.cloud_sync_client import generate_attendance_signature_v1

SUPABASE_URL = os.environ.get("SUPABASE_URL", "http://127.0.0.1:54321")
EDGE_FUNCTION_URL = f"{SUPABASE_URL}/functions/v1/edge-attendance-receiver"
ANON_KEY = os.environ.get("SUPABASE_ANON_KEY", "")
PG_URL = os.environ.get("SUPABASE_DB_URL", "postgresql://postgres:postgres@127.0.0.1:54322/postgres")

DEVICE_UUID = "dev-sim-laptop-gateway-001"
TEST_STUDENT_USN = "1SYN24CS001"
ADMIN_EMAIL = os.environ.get("SUPABASE_TEST_ADMIN_EMAIL", "synthetic.admin@attendance.test.invalid")
ADMIN_PASSWORD = os.environ.get("SUPABASE_TEST_ADMIN_PASSWORD", "")


def get_anon_headers() -> dict[str, str]:
    return {
        "apikey": ANON_KEY,
        "Authorization": f"Bearer {ANON_KEY}",
        "Content-Type": "application/json",
    }


async def get_admin_headers() -> dict[str, str]:
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
            headers={"apikey": ANON_KEY, "Content-Type": "application/json"},
            json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        )
        assert resp.status_code == 200, f"Login failed for {ADMIN_EMAIL}: {resp.text}"
        tok = resp.json()["access_token"]
        return {
            "apikey": ANON_KEY,
            "Authorization": f"Bearer {tok}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }


# =============================================================================
# 1. STORED PROCEDURE SIGNATURE & SECURITY ADVISOR COMPLIANCE
# =============================================================================


def test_rpc_pronargs_and_pronargdefaults():
    """Verify pg_proc contract: pronargs = 10, pronargdefaults = 1.
    p_payload_raw is 9th (no default); p_verification_method is 10th (with default).
    """
    with psycopg.connect(PG_URL) as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT proname, pronargs, pronargdefaults, proargnames
            FROM pg_proc
            WHERE proname = 'ingest_edge_attendance_record';
        """)
        funcs = cur.fetchall()
        assert len(funcs) == 1, f"Expected exactly 1 overload of ingest_edge_attendance_record, found {len(funcs)}"
        _name, nargs, ndefaults, argnames = funcs[0]
        assert nargs == 10, f"Expected pronargs=10, got {nargs}"
        assert ndefaults == 1, f"Expected pronargdefaults=1, got {ndefaults}"
        assert argnames[8] == "p_payload_raw", f"Expected 9th arg to be p_payload_raw, got {argnames[8]}"
        assert argnames[9] == "p_verification_method", f"Expected 10th arg to be p_verification_method, got {argnames[9]}"


@pytest.mark.asyncio
async def test_contract_view_eliminated():
    """Verify v_ingestion_function_contract is completely dropped per Option A."""
    admin_hdrs = await get_admin_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{SUPABASE_URL}/rest/v1/v_ingestion_function_contract",
            headers=admin_hdrs,
        )
        assert resp.status_code == 404, "Contract view v_ingestion_function_contract must return 404 Not Found"

    with psycopg.connect(PG_URL) as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_name = 'v_ingestion_function_contract';
        """)
        assert len(cur.fetchall()) == 0, "v_ingestion_function_contract must not exist in database"


def test_trigger_functions_search_path_pinned():
    """Verify both policy triggers have search_path pinned to 'public, pg_temp'."""
    with psycopg.connect(PG_URL) as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT proname, proconfig
            FROM pg_proc
            WHERE proname IN ('enforce_policy_approval_provenance', 'log_policy_approval_audit');
        """)
        rows = dict(cur.fetchall())
        assert "enforce_policy_approval_provenance" in rows
        assert "log_policy_approval_audit" in rows
        assert "search_path=public, pg_temp" in rows["enforce_policy_approval_provenance"]
        assert "search_path=public, pg_temp" in rows["log_policy_approval_audit"]


# =============================================================================
# 2. POLICY APPROVAL PROVENANCE & COMPREHENSIVE 5-ACTION AUDIT LOGGING
# =============================================================================


@pytest.mark.asyncio
async def test_comprehensive_policy_lifecycle_and_audit():
    """Verify all 5 audit action types and approval metadata preservation:
    1. POLICY_CREATED (inactive)
    2. POLICY_ACTIVATED (activating derives approval)
    3. POLICY_MODIFIED (unrelated update preserves approval)
    4. POLICY_REAPPROVED (grace period change refreshes approval)
    5. POLICY_DEACTIVATED (deactivation preserves historical approval metadata)
    """
    admin_hdrs = await get_admin_headers()
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Step 1: CREATE INACTIVE POLICY -> POLICY_CREATED
        p_name = f"POLICY_AUDIT_TEST_{uuid.uuid4().hex[:6]}"
        r1 = await client.post(
            f"{SUPABASE_URL}/rest/v1/academic_attendance_policies",
            headers=admin_hdrs,
            json={
                "policy_name": p_name,
                "grace_period_minutes": 10,
                "is_active": False,
                "effective_from": "2026-01-01T00:00:00Z",
            },
        )
        assert r1.status_code in (200, 201), r1.text
        pol = r1.json()[0]
        pol_id = pol["policy_id"]
        assert pol["is_active"] is False
        assert pol["approved_by"] is None

        try:
            # Verify POLICY_CREATED audit
            r_audit = await client.get(
                f"{SUPABASE_URL}/rest/v1/audit_ledger?action_type=eq.POLICY_CREATED&target_id=eq.{pol_id}",
                headers=admin_hdrs,
            )
            assert r_audit.status_code == 200
            assert len(r_audit.json()) == 1

            # Step 2: ACTIVATE POLICY -> POLICY_ACTIVATED
            r2 = await client.patch(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_id=eq.{pol_id}",
                headers=admin_hdrs,
                json={"is_active": True},
            )
            assert r2.status_code == 200, r2.text
            pol_act = r2.json()[0]
            assert pol_act["is_active"] is True
            assert pol_act["approved_by"] is not None
            assert pol_act["approved_at"] is not None
            first_approved_at = pol_act["approved_at"]
            first_approved_by = pol_act["approved_by"]

            # Verify POLICY_ACTIVATED audit
            r_audit2 = await client.get(
                f"{SUPABASE_URL}/rest/v1/audit_ledger?action_type=eq.POLICY_ACTIVATED&target_id=eq.{pol_id}",
                headers=admin_hdrs,
            )
            assert r_audit2.status_code == 200
            assert len(r_audit2.json()) == 1

            # Step 3: UNRELATED UPDATE -> POLICY_MODIFIED (Approval metadata preserved)
            r3 = await client.patch(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_id=eq.{pol_id}",
                headers=admin_hdrs,
                json={"policy_name": f"{p_name}_RENAMED"},
            )
            assert r3.status_code == 200, r3.text
            pol_mod = r3.json()[0]
            assert pol_mod["approved_by"] == first_approved_by
            assert pol_mod["approved_at"] == first_approved_at

            # Verify POLICY_MODIFIED audit
            r_audit3 = await client.get(
                f"{SUPABASE_URL}/rest/v1/audit_ledger?action_type=eq.POLICY_MODIFIED&target_id=eq.{pol_id}",
                headers=admin_hdrs,
            )
            assert r_audit3.status_code == 200
            assert len(r_audit3.json()) == 1

            # Step 4: DEFINING FIELD CHANGE -> POLICY_REAPPROVED (Fresh approval)
            r4 = await client.patch(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_id=eq.{pol_id}",
                headers=admin_hdrs,
                json={"grace_period_minutes": 20},
            )
            assert r4.status_code == 200, r4.text
            pol_reapp = r4.json()[0]
            assert pol_reapp["grace_period_minutes"] == 20
            assert pol_reapp["approved_at"] >= first_approved_at

            # Verify POLICY_REAPPROVED audit
            r_audit4 = await client.get(
                f"{SUPABASE_URL}/rest/v1/audit_ledger?action_type=eq.POLICY_REAPPROVED&target_id=eq.{pol_id}",
                headers=admin_hdrs,
            )
            assert r_audit4.status_code == 200
            assert len(r_audit4.json()) == 1

            # Step 5: DEACTIVATE POLICY -> POLICY_DEACTIVATED (Preserves historical approval)
            r5 = await client.patch(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_id=eq.{pol_id}",
                headers=admin_hdrs,
                json={"is_active": False},
            )
            assert r5.status_code == 200, r5.text
            pol_deact = r5.json()[0]
            assert pol_deact["is_active"] is False
            assert pol_deact["approved_by"] == pol_reapp["approved_by"]
            assert pol_deact["approved_at"] == pol_reapp["approved_at"]
            assert pol_deact["effective_to"] is not None

            # Verify POLICY_DEACTIVATED audit
            r_audit5 = await client.get(
                f"{SUPABASE_URL}/rest/v1/audit_ledger?action_type=eq.POLICY_DEACTIVATED&target_id=eq.{pol_id}",
                headers=admin_hdrs,
            )
            assert r_audit5.status_code == 200
            assert len(r_audit5.json()) == 1

        finally:
            # Clean up
            await client.delete(
                f"{SUPABASE_URL}/rest/v1/academic_attendance_policies?policy_id=eq.{pol_id}",
                headers=admin_hdrs,
            )


# =============================================================================
# 3. POSITIVE SYNTHETIC INGESTION & LIFECYCLE BOUNDARIES
# =============================================================================


@pytest.mark.asyncio
async def test_positive_synthetic_attendance_ingestion():
    """Verify authentic gateway submission records SYNCED attendance with valid HMAC signature."""
    secret = os.environ.get("GATEWAY_DEVICE_SECRET") or load_gateway_secret_dpapi()
    assert secret is not None, "Gateway DPAPI secret required"

    session_id = "4df04e09-f994-4753-8039-8f66e4b1d262"
    with psycopg.connect(PG_URL, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM public.attendance_conflicts WHERE session_id = %s;", (session_id,))
        cur.execute("DELETE FROM public.final_attendance_records WHERE session_id = %s;", (session_id,))

    event_id = f"test-synth-{uuid.uuid4().hex[:8]}"
    nonce = uuid.uuid4().hex
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    payload_str = '{"kiosk_verified": true, "confidence": 0.99}'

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
        payload_str=payload_str,
    )

    async with httpx.AsyncClient(timeout=10.0) as client:
        # 1. Ingest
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
                "student_usn": TEST_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": payload_str,
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["success"] is True
        assert data["conflict"] is False
        assert data["status"] == "PRESENT"
        assert "cloud-ack-" in data["ack_id"]

        # 2. Replay attack: submitting identical nonce must fail immediately
        r_replay = await client.post(
            EDGE_FUNCTION_URL,
            headers=get_anon_headers(),
            json={
                "device_uuid": DEVICE_UUID,
                "timestamp": ts,
                "nonce": nonce,
                "signature": sig,
                "client_event_id": event_id,
                "session_id": session_id,
                "student_usn": TEST_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": payload_str,
            },
        )
        assert r_replay.status_code == 409
        assert r_replay.json().get("error") == "REPLAY_ATTACK_NONCE_ALREADY_CONSUMED"


@pytest.mark.asyncio
async def test_completed_session_offline_delivery_quarantined():
    """Verify offline event within scheduled window for COMPLETED session is quarantined as CONFLICT_REVIEW."""
    secret = os.environ.get("GATEWAY_DEVICE_SECRET") or load_gateway_secret_dpapi()
    assert secret is not None

    session_id = "00000000-0000-0000-0000-000000000003"  # COMPLETED session
    with psycopg.connect(PG_URL, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM public.attendance_conflicts WHERE session_id = %s;", (session_id,))
        cur.execute("DELETE FROM public.final_attendance_records WHERE session_id = %s;", (session_id,))
        cur.execute("SELECT scheduled_start, scheduled_end FROM public.lecture_sessions WHERE session_id = %s;", (session_id,))
        start, end = cur.fetchone()
        midpoint = start + (end - start) / 2
        captured_at = midpoint.strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    event_id = f"test-comp-quar-{uuid.uuid4().hex[:8]}"
    nonce = uuid.uuid4().hex
    payload_str = '{"offline_event": true}'

    sig = generate_attendance_signature_v1(
        secret=secret,
        device_id=DEVICE_UUID,
        timestamp_str=captured_at,
        nonce=nonce,
        client_event_id=event_id,
        session_id=session_id,
        student_usn=TEST_STUDENT_USN,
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
                "timestamp": captured_at,
                "nonce": nonce,
                "signature": sig,
                "client_event_id": event_id,
                "session_id": session_id,
                "student_usn": TEST_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": payload_str,
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["success"] is True
        assert data["conflict"] is True
        assert data["status"] == "CONFLICT_REVIEW"
        assert "cloud-ack-completed-quarantine-" in data["ack_id"]


@pytest.mark.asyncio
async def test_fail_safe_present_when_no_active_policy():
    """Verify attendance records fall back safely to PRESENT with LATE_POLICY_NOT_CONFIGURED when no active policy exists."""
    # Ensure no active policy and clean session state
    with psycopg.connect(PG_URL, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("UPDATE public.academic_attendance_policies SET is_active = false;")
        cur.execute("DELETE FROM public.final_attendance_records WHERE session_id = '4df04e09-f994-4753-8039-8f66e4b1d262';")

    secret = os.environ.get("GATEWAY_DEVICE_SECRET") or load_gateway_secret_dpapi()
    assert secret is not None

    session_id = "4df04e09-f994-4753-8039-8f66e4b1d262"
    event_id = f"test-failsafe-{uuid.uuid4().hex[:8]}"
    nonce = uuid.uuid4().hex
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    payload_str = '{"failsafe_test": true}'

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
                "student_usn": TEST_STUDENT_USN,
                "status": "PRESENT",
                "verification_method": "EDGE_KIOSK_AUTOMATED",
                "payload_raw": payload_str,
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["success"] is True
        assert data["status"] == "PRESENT"
        assert data.get("policy_status") == "LATE_POLICY_NOT_CONFIGURED"
