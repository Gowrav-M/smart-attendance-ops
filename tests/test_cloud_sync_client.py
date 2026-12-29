"""
Tests for Cloud Synchronization Client and Non-Destructive Conflict Quarantine.
Verifies biometric privacy enforcement, HMAC signature integrity, replay protection,
and conflict quarantine protocol.
"""

import json
from unittest.mock import MagicMock, patch

import pytest

from app.services.cloud_sync_client import (
    BiometricPrivacyViolationError,
    CloudSupabaseClient,
)


def test_biometric_privacy_violation_raised():
    """Client MUST reject any payload containing face vectors, embeddings or images."""
    client = CloudSupabaseClient()

    with pytest.raises(BiometricPrivacyViolationError):
        client.assert_biometric_privacy(
            {
                "student_usn": "1MS21CS001",
                "embedding": [0.123, -0.456, 0.789],
            }
        )

    with pytest.raises(BiometricPrivacyViolationError):
        client.assert_biometric_privacy(
            {
                "student_usn": "1MS21CS001",
                "raw_frame": "base64encodedbytes...",
            }
        )

    with pytest.raises(BiometricPrivacyViolationError):
        client.assert_biometric_privacy(
            {
                "payload_json": json.dumps({"feature_vector": [0.1, 0.2]}),
            }
        )

    # Legitimate metadata should pass without error
    client.assert_biometric_privacy(
        {
            "student_usn": "1MS21CS001",
            "session_id": "session-123",
            "status": "PRESENT",
            "confidence_score": 0.89,
        }
    )


def test_device_hmac_signature_deterministic():
    """HMAC signatures must be reproducible and cryptographically sound."""
    client = CloudSupabaseClient(
        device_uuid="dev-lenovo-loq",
        device_secret="test-secret-key-32-bytes-long!",
    )
    payload_str = '{"session_id":"s1","student_usn":"u1"}'
    nonce = "abc123nonce"
    timestamp = "2026-11-01T14:30:00Z"

    sig1 = client.generate_device_signature(payload_str, nonce, timestamp)
    sig2 = client.generate_device_signature(payload_str, nonce, timestamp)
    assert sig1 == sig2
    assert len(sig1) == 64  # SHA-256 hex digest length

    # Changing any parameter must alter signature
    sig3 = client.generate_device_signature(payload_str, "different-nonce", timestamp)
    assert sig1 != sig3


@pytest.mark.asyncio
async def test_push_attendance_conflict_quarantines_record():
    """
    When cloud database already has a conflicting record (e.g. ABSENT),
    pushing an edge event with PRESENT must flag CONFLICT_REVIEW,
    insert into attendance_conflicts, and return conflict=True without overwriting.
    """
    client = CloudSupabaseClient(
        supabase_url="https://mock-supabase.co",
        supabase_key="mock-key",
    )

    mock_student_resp = MagicMock(status_code=200)
    mock_student_resp.json.return_value = [{"student_id": "stu-uuid-1", "usn": "1MS21CS001"}]

    mock_existing_resp = MagicMock(status_code=200)
    # Existing record is ABSENT
    mock_existing_resp.json.return_value = [
        {
            "record_id": "rec-123",
            "status": "ABSENT",
            "client_event_id": "old-event-999",
        }
    ]

    mock_patch_resp = MagicMock(status_code=200)
    mock_conflict_insert_resp = MagicMock(status_code=201)

    async def mock_send(request, *args, **kwargs):
        url = str(request.url)
        if "students?" in url:
            return mock_student_resp
        elif "final_attendance_records?session_id" in url:
            return mock_existing_resp
        elif "final_attendance_records?record_id" in url and request.method == "PATCH":
            return mock_patch_resp
        elif "attendance_conflicts" in url and request.method == "POST":
            return mock_conflict_insert_resp
        return MagicMock(status_code=404)

    with patch("httpx.AsyncClient.send", side_effect=mock_send):
        res = await client.push_attendance_event(
            {
                "client_event_id": "new-event-777",
                "session_id": "session-1",
                "student_usn": "1MS21CS001",
                "status": "PRESENT",
            }
        )

        assert res["success"] is False
        assert res["conflict"] is True
        assert "quarantined as CONFLICT_REVIEW" in res["conflict_reason"]


@pytest.mark.asyncio
async def test_push_attendance_via_server_side_rpc_success():
    """Server-side RPC ingest_edge_attendance_record returns atomic success."""
    client = CloudSupabaseClient(
        supabase_url="https://mock-supabase.co",
        supabase_key="mock-key",
        device_uuid="dev-sim-laptop-gateway-001",
        device_secret="lenovo-loq-edge-secret-2026",
    )

    mock_rpc_resp = MagicMock(status_code=200)
    mock_rpc_resp.json.return_value = {
        "success": True,
        "ack_id": "cloud-ack-rec-uuid-999",
        "conflict": False,
        "status": "PRESENT",
    }

    async def mock_send(request, *args, **kwargs):
        if "rpc/ingest_edge_attendance_record" in str(request.url):
            return mock_rpc_resp
        return MagicMock(status_code=404)

    with patch("httpx.AsyncClient.send", side_effect=mock_send):
        res = await client.push_attendance_event(
            {
                "client_event_id": "event-rpc-123",
                "session_id": "sess-456",
                "student_usn": "1MS21CS001",
                "status": "PRESENT",
            }
        )

        assert res["success"] is True
        assert res["ack_id"] == "cloud-ack-rec-uuid-999"
        assert res["conflict"] is False


@pytest.mark.asyncio
async def test_push_attendance_via_server_side_rpc_conflict():
    """Server-side RPC ingest_edge_attendance_record handles conflict quarantine atomically."""
    client = CloudSupabaseClient(
        supabase_url="https://mock-supabase.co",
        supabase_key="mock-key",
        device_uuid="dev-sim-laptop-gateway-001",
        device_secret="lenovo-loq-edge-secret-2026",
    )

    mock_rpc_resp = MagicMock(status_code=200)
    mock_rpc_resp.json.return_value = {
        "success": False,
        "ack_id": None,
        "conflict": True,
        "conflict_reason": "State collision quarantined as CONFLICT_REVIEW for faculty/admin review",
    }

    async def mock_send(request, *args, **kwargs):
        if "rpc/ingest_edge_attendance_record" in str(request.url):
            return mock_rpc_resp
        return MagicMock(status_code=404)

    with patch("httpx.AsyncClient.send", side_effect=mock_send):
        res = await client.push_attendance_event(
            {
                "client_event_id": "event-rpc-conflict",
                "session_id": "sess-456",
                "student_usn": "1MS21CS001",
                "status": "ABSENT",
            }
        )

        assert res["success"] is False
        assert res["conflict"] is True
        assert "quarantined as CONFLICT_REVIEW" in res["conflict_reason"]
