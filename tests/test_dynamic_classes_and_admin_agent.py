from __future__ import annotations

from datetime import datetime
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.api import kiosk as kiosk_api
from app.main import app
from app.services.camera_stream_manager import CameraStreamManager
from app.services.hermes import mcp_server


class _FakeOpClient:
    def __init__(self, role: str, token: str | None = "test-jwt-tok"):
        self.caller_role = role
        self.access_token = token
        self.client = self


def test_kiosk_enters_standby_on_unscheduled_weekend_instead_of_bcs501(monkeypatch: pytest.MonkeyPatch):
    """On weekends or unscheduled hours with no active class, Kiosk enters Standby instead of defaulting to BCS 501."""
    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=False)
    mgr.latest_telemetry = {
        "ui_state": "VERIFIED_READY",
        "stage": "VERIFIED_READY",
        "student_id": "4MN24CI014",
        "student_name": "Gowrav M",
        "ready_to_authorize": True,
        "barcode_allowed": True,
        "session_id": "STANDBY-2026-12-06",
    }
    kiosk_api.set_stream_manager(mgr)

    # Sunday 11:00 IST with zero dated sessions
    fake_sunday = datetime(2026, 12, 6, 11, 0, 0, tzinfo=kiosk_api.IST)

    class _FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return fake_sunday

    monkeypatch.setattr(kiosk_api, "datetime", _FakeDateTime)
    monkeypatch.setattr(kiosk_api, "_load_live_dated_sessions", lambda _d: [])

    client = TestClient(app)
    sess_resp = client.get("/api/v1/kiosk/session")
    assert sess_resp.status_code == 200
    sess_data = sess_resp.json()
    assert sess_data["is_standby"] is True
    assert sess_data["status"] == "STANDBY"
    assert sess_data["course_code"] is None

    # Record & barcode must both fail closed (409) in Standby mode
    rec_resp = client.post("/api/v1/kiosk/record", json={})
    assert rec_resp.status_code == 409
    assert "Standby Mode" in rec_resp.json()["detail"]

    bc_resp = client.post(
        "/api/v1/kiosk/barcode",
        json={"barcode_payload": "4MN24CI014", "student_id": "4MN24CI014", "student_name": "Gowrav M"},
    )
    assert bc_resp.status_code == 409


def test_kiosk_activates_dated_weekend_class_over_standby(monkeypatch: pytest.MonkeyPatch):
    """When Admin/Faculty schedules a Saturday/Sunday class in lecture_sessions, Kiosk picks it up live."""
    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=False)
    kiosk_api.set_stream_manager(mgr)

    fake_sat = datetime(2026, 12, 6, 11, 15, 0, tzinfo=kiosk_api.IST)

    class _FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return fake_sat

    monkeypatch.setattr(kiosk_api, "datetime", _FakeDateTime)
    monkeypatch.setattr(
        kiosk_api,
        "_load_live_dated_sessions",
        lambda _d: [
            {
                "session_id": "11111111-2222-3333-4444-555555555555",
                "slot_id": None,
                "is_manual": True,
                "offering_id": "off-502",
                "subject_code": "BCS502",
                "subject_name": "Computer Networks",
                "faculty_name": "Prof. Sandhya R",
                "classroom": "Room CS-502",
                "start_time": "11:00:00",
                "end_time": "12:00:00",
                "status": "IN_PROGRESS",
            }
        ],
    )

    client = TestClient(app)
    sess_resp = client.get("/api/v1/kiosk/session")
    assert sess_resp.status_code == 200
    data = sess_resp.json()
    assert data["is_standby"] is False
    assert data["course_code"] == "BCS502"
    assert data["faculty_name"] == "Prof. Sandhya R"
    assert data["session_id"] == "11111111-2222-3333-4444-555555555555"

    # Manual STANDBY switch overrides back to Standby, then AUTO resumes live class
    sb_resp = client.post("/api/v1/kiosk/subject", json={"subject_code": "STANDBY"})
    assert sb_resp.status_code == 200
    assert sb_resp.json()["details"]["is_standby"] is True

    auto_resp = client.post("/api/v1/kiosk/subject", json={"subject_code": "AUTO"})
    assert auto_resp.status_code == 200
    assert auto_resp.json()["details"]["subject_code"] == "BCS502"


def test_hermes_role_scoping_and_confirmation_gates(monkeypatch: pytest.MonkeyPatch):
    """
    Verifies shared Hermes tools:
    - FACULTY can schedule classes & control Kiosk, but is blocked (403) from Admin CRUD.
    - ADMIN can execute creates/updates directly, while destructive removals require confirm=True.
    """
    invoked: list[tuple[str, dict]] = []

    def _fake_urlopen_factory(role_mode: str):
        class _Resp:
            status = 200

            def __init__(self, payload: bytes):
                self._payload = payload

            def read(self):
                return self._payload

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        import io
        import json

        def _fake_urlopen(req, timeout=15.0):
            body = json.loads(req.data.decode("utf-8")) if req.data else {}
            action = body.get("action")
            invoked.append((str(action), body))
            if action == "admin_overview_directory":
                return _Resp(
                    json.dumps(
                        {
                            "success": True,
                            "students": [
                                {
                                    "student_id": "stu-uuid-055",
                                    "usn": "4MN24CI055",
                                    "current_semester": 5,
                                    "users": {"full_name": "Student FiftyFive", "email": "student53@example.edu"},
                                }
                            ],
                            "faculty": [
                                {
                                    "faculty_id": "fac-uuid-1",
                                    "employee_code": "FAC01",
                                    "users": {"full_name": "Prof. Sandhya R", "email": "sandhya@mit.edu"},
                                }
                            ],
                            "offerings": [],
                            "timetable_slots": [],
                            "classrooms": [{"classroom_id": "room-502", "room_number": "CS-502"}],
                        }
                    ).encode("utf-8")
                )
            return _Resp(json.dumps({"success": True, "session_id": "sess-99"}).encode("utf-8"))

        return _fake_urlopen

    monkeypatch.setattr(mcp_server, "_resolve_offering_id_from_query", lambda *a, **kw: ("off-cn", {"subjects": {"code": "BCS502"}}))
    monkeypatch.setattr(mcp_server, "_resolve_faculty_id_from_query", lambda *a, **kw: "fac-uuid-1")
    monkeypatch.setattr(mcp_server, "_call_local_kiosk_api", lambda *a, **kw: (True, {"mode": "AUTO"}))

    # 1. FACULTY: allowed for scheduling class, blocked for Admin student creation
    monkeypatch.setattr(mcp_server, "get_operational_client", lambda db_path=None: _FakeOpClient("FACULTY"))
    import urllib.request

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen_factory("FACULTY"))

    fac_sched = mcp_server.do_schedule_or_substitute_class(
        subject_code="BCS502",
        session_date="2026-12-06",
        start_time="10:00 AM",
        end_time="11:00 AM",
        faculty_name_or_code="Prof. Sandhya R",
    )
    assert fac_sched["success"] is True
    assert fac_sched["start_time"] == "10:00:00"

    fac_admin_block = mcp_server.do_admin_manage_student(
        action="create", usn="4MN24CI070", full_name="Test", email="test@mit.edu"
    )
    assert fac_admin_block["success"] is False
    assert fac_admin_block["status"] in ("ERROR", "FORBIDDEN")
    assert "ADMIN" in fac_admin_block["error"]

    # 2. ADMIN: confirmation gate prevents unconfirmed remove_student; confirm=True executes
    monkeypatch.setattr(mcp_server, "get_operational_client", lambda db_path=None: _FakeOpClient("ADMIN"))
    invoked.clear()

    gate_res = mcp_server.do_admin_manage_student(action="remove", usn="4MN24CI055", confirm=False)
    assert gate_res["success"] is False
    assert gate_res["status"] == "CONFIRMATION_REQUIRED"
    assert not any(a == "remove_student" for a, _ in invoked)

    confirmed_res = mcp_server.do_admin_manage_student(action="remove", usn="4MN24CI055", confirm=True)
    assert confirmed_res["success"] is True
    assert any(a == "remove_student" for a, _ in invoked)
