import asyncio
import hashlib
import hmac
import threading
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.security import encrypt_biometric_gallery, get_or_create_dpapi_biometric_key
from app.db.outbox import OutboxSyncStatus, SQLiteOutbox
from app.main import app as gateway_app
from app.services.biometric_verification_orchestrator import BiometricVerificationOrchestrator, PipelineStage
from app.services.camera_stream_manager import CameraStreamManager, _enqueue_ws_latest
from app.services.cloud_sync_client import CloudSupabaseClient
from app.services.face_recognition import OpenCVYuNetSFaceProvider
from app.services.hermes_local_bridge import (
    PAIRING_TOKEN,
    _is_trusted_direct_loopback,
    _is_valid_bridge_credential,
    app as bridge_app,
)
from app.services.outbox_sync_worker import MockUpstreamClient, OutboxSyncWorker
from app.services.presentation_attack_detector import PADInferenceResult, PADOutcome


@pytest.mark.asyncio
async def test_camera_stream_manager_threadsafe_ws_dispatch():
    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=True)
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue(maxsize=5)
    mgr.register_ws_client(queue, loop=loop)

    def _emit_from_worker_thread():
        with mgr._ws_lock:
            for q, q_loop in mgr._ws_loops.items():
                q_loop.call_soon_threadsafe(_enqueue_ws_latest, q, {"ui_state": "LIVE", "seq": 1})
                q_loop.call_soon_threadsafe(_enqueue_ws_latest, q, {"ui_state": "LIVE", "seq": 2})

    t = threading.Thread(target=_emit_from_worker_thread)
    t.start()
    t.join(timeout=2.0)
    await asyncio.sleep(0.05)

    assert not queue.empty()
    items = []
    while not queue.empty():
        items.append(queue.get_nowait())
    assert items[-1]["seq"] == 2
    mgr.unregister_ws_client(queue)


def test_face_gallery_mtime_hot_reload(tmp_path: Path):
    enc_path = tmp_path / "enrolled_faces.enc"
    key = get_or_create_dpapi_biometric_key(tmp_path / ".biometric_key.dpapi")
    enc_path.write_bytes(encrypt_biometric_gallery({"4MN24CI014": [[0.1] * 128]}, key))

    provider = OpenCVYuNetSFaceProvider()
    assert provider.load_gallery(enc_path) >= 1
    assert "4MN24CI014" in provider.enrolled_gallery
    assert provider.reload_if_changed() is False

    # Simulate another enrollment process writing an updated encrypted gallery
    time.sleep(0.02)
    enc_path.write_bytes(
        encrypt_biometric_gallery(
            {"4MN24CI014": [[0.1] * 128], "4MN24CI065": [[0.2] * 128]},
            key,
        )
    )
    assert provider.reload_if_changed() is True
    assert "4MN24CI065" in provider.enrolled_gallery


def test_spoof_lockout_persists_across_frames_until_reset():
    orch = BiometricVerificationOrchestrator(session_id="TEST-LOCKOUT", diagnostic_mode=True)
    dummy_frame = np.zeros((240, 320, 3), dtype=np.uint8)
    fake_face = MagicMock(
        bbox=[40, 40, 100, 100],
        landmarks=[[80.0, 70.0]] * 5,
        embedding_vector=[0.1] * 128,
        quality_score=0.95,
    )
    fake_spoof = PADInferenceResult(
        outcome=PADOutcome.REPLAY_ATTACK,
        liveness_score=0.08,
        print_score=0.05,
        replay_score=0.92,
        latency_ms=4.2,
        model_name="MiniFASNet-Test",
        is_live=False,
    )

    with (
        patch.object(orch.face_provider, "detect_and_embed", return_value=[fake_face]),
        patch.object(orch.face_provider, "evaluate_quality", return_value=(True, 0.9, "OK")),
        patch.object(orch.pad_detector, "predict", return_value=fake_spoof),
    ):
        res1 = orch.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
        assert res1.stage == PipelineStage.SPOOF_DETECTED
        assert res1.barcode_override_allowed is False

        # Frame N+1 must stay locked out instead of immediately resetting to IDLE
        res2 = orch.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
        assert res2.stage == PipelineStage.SPOOF_DETECTED
        assert res2.barcode_override_allowed is False

    # Reset clears the lockout
    orch._spoof_lockout_until_mono = 0.0
    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=True)
    mgr.orchestrator = orch
    mgr.latest_telemetry = {"ui_state": "SPOOF_SUSPECTED", "barcode_allowed": False}
    mgr.reset_verification()
    assert mgr.latest_telemetry["ui_state"] == "IDLE"
    assert mgr.latest_telemetry["barcode_allowed"] is True


def test_barcode_rejects_malformed_and_mismatched_payload():
    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=True)
    mgr.latest_telemetry = {"ui_state": "IDLE", "barcode_allowed": True}
    from app.api.kiosk import set_stream_manager

    set_stream_manager(mgr)
    client = TestClient(gateway_app)

    bad_format = client.post(
        "/api/v1/kiosk/barcode",
        json={"barcode_payload": "!!", "student_id": "4MN24CI014"},
    )
    assert bad_format.status_code == 400

    mismatch = client.post(
        "/api/v1/kiosk/barcode",
        json={"barcode_payload": "4MN24CI060", "student_id": "4MN24CI014"},
    )
    assert mismatch.status_code == 400


@pytest.mark.asyncio
async def test_outbox_backoff_dead_letter_and_serialized_sync(tmp_path: Path):
    box = SQLiteOutbox(db_path=tmp_path / "outbox_test.db")
    await box.initialize()

    _, ev1 = await box.persist_attendance_record("S1", "4MN24CI014", "Gowrav", "FACE_BIOMETRIC", 0.9)
    _, ev2 = await box.persist_attendance_record("S1", "4MN24CI060", "Student 58", "FACE_BIOMETRIC", 0.9)

    # First failure applies backoff so ev2 is not blocked behind ev1
    await box.record_sync_failure(ev1, "timeout", max_retries=2, backoff_seconds=60.0)
    eligible = await box.get_pending_batch(limit=10, max_retries=2, respect_backoff=True)
    assert [r["client_event_id"] for r in eligible] == [ev2]

    # Second failure reaches max_retries=2 -> DEAD_LETTER
    await box.record_sync_failure(ev1, "timeout-2", max_retries=2, backoff_seconds=60.0)
    rec1 = await box.get_event_status(ev1)
    assert rec1["sync_status"] == OutboxSyncStatus.DEAD_LETTER

    # Concurrent sync_once calls must serialize under asyncio.Lock so ev2 is pushed exactly once
    client = MockUpstreamClient(online=True)
    worker = OutboxSyncWorker(outbox=box, client=client, max_retries=2)
    res_a, res_b = await asyncio.gather(worker.sync_once(), worker.sync_once())
    assert res_a["synced_count"] + res_b["synced_count"] == 1
    assert len(client.pushed_events) == 1


@pytest.mark.asyncio
async def test_cloud_sync_client_caches_session_uuid():
    client = CloudSupabaseClient(
        supabase_url="https://mock-supabase.co",
        supabase_key="mock-key",
        device_uuid="dev-sim-laptop-gateway-001",
        device_secret="secret-key-test",
    )
    mock_http = MagicMock()
    rpc_resp = MagicMock(status_code=200)
    rpc_resp.json.return_value = {"success": True, "session_id": "11111111-1111-1111-1111-111111111111"}
    mock_http.post = AsyncMock(return_value=rpc_resp)

    uuid1 = await client.ensure_cloud_session_uuid(mock_http, "2026-11-27", "BCS502")
    uuid2 = await client.ensure_cloud_session_uuid(mock_http, "2026-11-27", "BCS502")
    assert uuid1 == uuid2 == "11111111-1111-1111-1111-111111111111"
    assert mock_http.post.call_count == 1
    await client.aclose()


def test_hermes_bridge_redacts_pairing_token_and_verifies_hmac_tickets():
    client = TestClient(bridge_app)
    for route in ("/api/bridge/status", "/api/bridge/health"):
        resp = client.get(route)
        assert resp.status_code == 200
        body = resp.json()
        assert "pairing_token" not in body
        assert body["token_required"] is True

    # Loopback bypass must NOT trigger when X-Forwarded-For (ngrok proxy) is present
    assert _is_trusted_direct_loopback("127.0.0.1", {}) is True
    assert _is_trusted_direct_loopback("127.0.0.1", {"x-forwarded-for": "203.0.113.5"}) is False

    # Valid short-lived HMAC ticket must verify without exposing PAIRING_TOKEN
    exp = int(time.time()) + 120
    sig = hmac.new(
        PAIRING_TOKEN.encode("utf-8"),
        f"ws_ticket:{exp}:FACULTY".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    assert _is_valid_bridge_credential(f"v1.{exp}.FACULTY.{sig}") is True
    assert _is_valid_bridge_credential(f"v1.{exp}.ADMIN.{sig}") is False
    assert _is_valid_bridge_credential(f"v1.{int(time.time()) - 10}.FACULTY.{sig}") is False
