import pytest
from fastapi.testclient import TestClient

from app.api.kiosk import set_stream_manager
from app.main import app
from app.services.camera_stream_manager import CameraStreamManager


@pytest.fixture
def mock_stream_manager():
    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=True)
    # Set simulated telemetry state for testing
    mgr.latest_telemetry = {
        "ui_state": "IDLE",
        "stage": "AWAITING_FACE",
        "status_message": "Awaiting student face",
        "student_name": None,
        "student_id": None,
        "similarity_score": 0.0,
        "pad_liveness_score": 0.0,
        "pad_outcome": "NONE",
        "liveness_prompt": "Stand in frame",
        "liveness_step": "0/0",
        "remaining_seconds": 0.0,
        "face_bbox": None,
        "retry_guidance": None,
        "barcode_allowed": True,
        "is_authorized": False,
        "fps": 30.0,
        "cycle_ms": 23.4,
        "camera_name": "Mock Test Camera",
        "camera_available": True,
        "session_id": "CSE-AIML-502-SANDHYA",
        "timestamp_utc": 1730456000.0,
    }
    set_stream_manager(mgr)
    return mgr


def test_kiosk_session_endpoint(mock_stream_manager: CameraStreamManager):
    client = TestClient(app)
    resp = client.get("/api/v1/kiosk/session")
    assert resp.status_code == 200
    data = resp.json()
    assert data["session_id"] == "CSE-AIML-502-SANDHYA"
    assert data["course_code"] == "21CS52"
    assert data["status"] == "IN_PROGRESS"


def test_kiosk_state_and_reset(mock_stream_manager: CameraStreamManager):
    client = TestClient(app)

    # State
    resp = client.get("/api/v1/kiosk/state")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ui_state"] == "IDLE"

    # Reset
    reset_resp = client.post("/api/v1/kiosk/reset")
    assert reset_resp.status_code == 200
    assert reset_resp.json()["success"] is True


def test_barcode_fallback_allowed_when_idle(mock_stream_manager: CameraStreamManager):
    client = TestClient(app)
    resp = client.post(
        "/api/v1/kiosk/barcode",
        json={
            "barcode_payload": "4MN24CI014",
            "student_id": "4MN24CI014",
            "student_name": "Gowrav M",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["action"] in ["BARCODE_RECORDED", "ALREADY_RECORDED"]


def test_barcode_fallback_locked_out_on_spoof_suspected(mock_stream_manager: CameraStreamManager):
    client = TestClient(app)
    # Simulate a detected presentation attack state
    mock_stream_manager.latest_telemetry["ui_state"] = "SPOOF_SUSPECTED"
    mock_stream_manager.latest_telemetry["barcode_allowed"] = False

    resp = client.post(
        "/api/v1/kiosk/barcode",
        json={
            "barcode_payload": "4MN24CI014",
            "student_id": "4MN24CI014",
            "student_name": "Gowrav M",
        },
    )
    # MUST BE 403 Forbidden! Barcode cannot bypass a suspected spoof!
    assert resp.status_code == 403
    assert "Presentation attack detected" in resp.json()["detail"]


def test_kiosk_serve_html_and_health(mock_stream_manager: CameraStreamManager):
    client = TestClient(app)

    # Kiosk HTML page
    kiosk_resp = client.get("/kiosk")
    assert kiosk_resp.status_code == 200
    assert "Maharaja Institute of Technology Thandavapura" in kiosk_resp.text

    # Root redirect
    root_resp = client.get("/", follow_redirects=False)
    assert root_resp.status_code == 307
    assert root_resp.headers["location"] == "/kiosk"

    # Health endpoint
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "HEALTHY"


def test_outbox_api_status(mock_stream_manager: CameraStreamManager):
    client = TestClient(app)
    resp = client.get("/api/v1/outbox/status")
    assert resp.status_code == 200
    data = resp.json()
    assert "summary" in data
    assert "unsynced_count" in data
