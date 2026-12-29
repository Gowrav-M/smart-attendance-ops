"""Tests for mid-class ID card barcode Check-Out / Re-Entry, >2 exits ABSENT rule, and cooldown."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.api.kiosk import process_barcode_scan
from app.db.outbox import SQLiteOutbox
from app.services.attendance_recorder import AttendanceRecorder
from app.services.cloud_sync_client import CloudSupabaseClient


def test_barcode_movement_cooldown_and_max_two_exits_rule(tmp_path: Path):
    """Verifies In -> Cooldown -> Out(1) -> In -> Out(2) -> In -> Out(3)=>ABSENT & cumulative stay time."""
    db_path = tmp_path / "att.db"
    ledger_path = tmp_path / "ledger.json"
    recorder = AttendanceRecorder(db_path=db_path, ledger_path=ledger_path, debounce_seconds=0.0)

    # Reject checkout before initial check-in
    not_in = recorder.record_barcode_movement(
        student_id="4MN24CI014",
        student_name="Gowrav M",
        session_id="SESS-1",
        target_date="2026-12-02",
    )
    assert not_in["success"] is False
    assert not_in["action"] == "NOT_CHECKED_IN"

    # Initial check-in at T=0
    rec = recorder.record_attendance(
        student_id="4MN24CI014",
        student_name="Gowrav M",
        channel="FACE_BIOMETRIC",
        confidence_score=0.95,
        session_id="SESS-1",
        subject_code="BCS502",
        period_index=1,
        lecture_date="2026-12-02",
    )
    assert rec is not None
    t0 = AttendanceRecorder._parse_iso_utc(rec["timestamp_utc"])

    # Scan within 2 minutes -> COOLDOWN_ACTIVE
    too_soon = recorder.record_barcode_movement(
        student_id="4MN24CI014",
        student_name="Gowrav M",
        session_id="SESS-1",
        target_date="2026-12-02",
        cooldown_seconds=120.0,
        now_utc=t0 + timedelta(seconds=45),
    )
    assert too_soon["success"] is False
    assert too_soon["action"] == "COOLDOWN_ACTIVE"

    # 1st Check-Out at T + 10 min -> stay=10.0m, exit_count=1, still PRESENT
    out1 = recorder.record_barcode_movement(
        student_id="4MN24CI014",
        student_name="Gowrav M",
        session_id="SESS-1",
        target_date="2026-12-02",
        cooldown_seconds=120.0,
        now_utc=t0 + timedelta(minutes=10),
    )
    assert out1["success"] is True
    assert out1["action"] == "CHECKED_OUT"
    assert out1["exit_count"] == 1
    assert out1["is_checked_out"] is True
    assert out1["status"] == "PRESENT"
    assert out1["stay_duration_minutes"] == pytest.approx(10.0, abs=0.05)

    # Re-Entry at T + 15 min
    in1 = recorder.record_barcode_movement(
        student_id="4MN24CI014",
        student_name="Gowrav M",
        session_id="SESS-1",
        target_date="2026-12-02",
        cooldown_seconds=120.0,
        now_utc=t0 + timedelta(minutes=15),
    )
    assert in1["success"] is True
    assert in1["action"] == "RE_ENTERED"
    assert in1["is_checked_out"] is False
    assert in1["exit_count"] == 1

    # 2nd Check-Out at T + 30 min -> cumulative stay=25.0m, exit_count=2, still PRESENT
    out2 = recorder.record_barcode_movement(
        student_id="4MN24CI014",
        student_name="Gowrav M",
        session_id="SESS-1",
        target_date="2026-12-02",
        cooldown_seconds=120.0,
        now_utc=t0 + timedelta(minutes=30),
    )
    assert out2["success"] is True
    assert out2["action"] == "CHECKED_OUT"
    assert out2["exit_count"] == 2
    assert out2["status"] == "PRESENT"
    assert out2["stay_duration_minutes"] == pytest.approx(25.0, abs=0.05)

    # Re-Entry at T + 35 min
    in2 = recorder.record_barcode_movement(
        student_id="4MN24CI014",
        student_name="Gowrav M",
        session_id="SESS-1",
        target_date="2026-12-02",
        cooldown_seconds=120.0,
        now_utc=t0 + timedelta(minutes=35),
    )
    assert in2["success"] is True
    assert in2["action"] == "RE_ENTERED"

    # 3rd Check-Out (>2 check-outs) at T + 45 min -> AUTO ABSENT!
    out3 = recorder.record_barcode_movement(
        student_id="4MN24CI014",
        student_name="Gowrav M",
        session_id="SESS-1",
        target_date="2026-12-02",
        cooldown_seconds=120.0,
        now_utc=t0 + timedelta(minutes=45),
    )
    assert out3["success"] is True
    assert out3["action"] == "AUTO_ABSENT_MAX_EXITS"
    assert out3["exit_count"] == 3
    assert out3["status"] == "ABSENT"
    assert out3["stay_duration_minutes"] == pytest.approx(35.0, abs=0.05)


def test_process_barcode_scan_blocks_proxy_face_mismatch(tmp_path: Path):
    """Blocks scanning someone else's ID card when a different enrolled student's face is in frame."""
    recorder = AttendanceRecorder(
        db_path=tmp_path / "proxy.db",
        ledger_path=tmp_path / "proxy_ledger.json",
        debounce_seconds=0.0,
    )
    mgr = MagicMock()
    mgr.diagnostic_mode = False
    mgr.session_id = "CSE-AIML-502-SANDHYA"
    mgr.get_latest_telemetry.return_value = {"ui_state": "IDLE", "barcode_allowed": True}
    mgr.orchestrator = MagicMock()
    mgr.orchestrator._spoof_lockout_until_mono = 0.0
    mgr.orchestrator.attendance_recorder = recorder

    with pytest.raises(HTTPException) as exc_info:
        process_barcode_scan(
            mgr,
            barcode_payload="4MN24CI014",
            face_matched_usn="4MN24CI001",
            face_similarity=0.82,
        )

    assert exc_info.value.status_code == 403
    assert "PROXY SCAN BLOCKED" in exc_info.value.detail


@pytest.mark.asyncio
async def test_movement_outbox_sync_calls_ingest_edge_checkout_event(tmp_path: Path):
    """Ensures BarcodeMovementEvent routes through HMAC-signed ingest_edge_checkout_event RPC."""
    box = SQLiteOutbox(db_path=tmp_path / "outbox.db")
    now_iso = datetime.now(UTC).isoformat()
    inserted, cid = box.persist_movement_event_sync(
        session_id="50000001-0000-0000-0000-000000000099",
        student_id="4MN24CI014",
        student_name="Gowrav M",
        movement_action="CHECKED_OUT",
        status="PRESENT",
        exit_count=1,
        is_checked_out=True,
        check_out_time=now_iso,
        stay_duration_minutes=12.5,
        movement_events=[{"type": "OUT", "at": now_iso, "exit_index": 1}],
    )
    assert inserted is True
    assert cid.startswith("mov-")

    batch = await box.get_pending_batch(limit=10)
    assert len(batch) == 1
    assert batch[0]["payload_type"] == "BarcodeMovementEvent"

    client = CloudSupabaseClient(
        supabase_url="https://example.supabase.co",
        supabase_key="test-key",
        device_uuid="device-test-01",
        device_secret="secret-key-12345",
    )
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"success": True, "ack_id": "cloud-ack-checkout-1", "conflict": False}

    with patch.object(client, "_get_http_client") as mock_http:
        http_inst = AsyncMock()
        http_inst.post.return_value = mock_resp
        mock_http.return_value = http_inst

        res = await client.push_attendance_event(batch[0])

    assert res["success"] is True
    called_url = http_inst.post.call_args[0][0]
    assert called_url.endswith("/rest/v1/rpc/ingest_edge_checkout_event")


def test_camera_stream_manager_uses_zxing_decode(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """CameraStreamManager._capture_loop must invoke ZXingBarcodeReader.decode without crashing telemetry/JPEG output."""
    import numpy as np
    from app.services.biometric_verification_orchestrator import OrchestratedVerificationResult, PipelineStage
    from app.services.camera_stream_manager import CameraStreamManager

    decode_calls: list[tuple[int, ...]] = []
    mgr = CameraStreamManager(camera_index=1, outbox=SQLiteOutbox(db_path=tmp_path / "cam.db"), diagnostic_mode=False)

    class _FakeCap:
        def isOpened(self):
            return True

        def read(self):
            return True, np.full((480, 640, 3), 128, dtype=np.uint8)

        def release(self):
            pass

    class _FakeFaceProv:
        last_detected_landmarks = None

        def reload_if_changed(self):
            pass

    class _FakeOrch:
        face_provider = _FakeFaceProv()

        def process_frame(self, frame, registry):
            mgr._running = False
            return OrchestratedVerificationResult(
                stage=PipelineStage.AWAITING_FACE,
                status_message="Ready",
                student_id=None,
                student_name=None,
                similarity_score=0.0,
                pad_liveness_score=0.0,
                pad_outcome="NONE",
                liveness_prompt="Align face",
                liveness_step="0/0",
                remaining_seconds=0.0,
                face_bbox=None,
                is_authorized=False,
                total_cycle_ms=1.0,
            )

    monkeypatch.setattr(mgr, "_open_camera", lambda: _FakeCap())
    monkeypatch.setattr(mgr, "_refresh_student_registry_from_cloud", lambda: None)
    monkeypatch.setattr(mgr, "_sync_active_session_id", lambda: None)
    mgr.orchestrator = _FakeOrch()
    monkeypatch.setattr(
        mgr.barcode_reader,
        "decode",
        lambda img: decode_calls.append(img.shape) or None,
    )

    mgr._running = True
    mgr._capture_loop()

    assert decode_calls == [(480, 640, 3)]
    assert mgr.latest_jpeg is not None and len(mgr.latest_jpeg) > 100
    assert mgr.latest_telemetry["camera_available"] is True

