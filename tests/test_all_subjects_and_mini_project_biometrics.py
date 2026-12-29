"""
Targeted verification tests for full 11-subject weekly scheduling and
biometric face-recognition support for Mini Project (BAI586) & afternoon/lab classes.
"""

from __future__ import annotations

import datetime
import json
import sqlite3
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.api.kiosk import (
    CANONICAL_SUBJECT_CATALOG,
    CANONICAL_WEEKLY_TIMETABLE,
    _resolve_live_kiosk_context,
    get_stream_manager,
    set_stream_manager,
)
from app.main import app
from app.services.attendance_recorder import AttendanceRecorder
from app.services.hermes.attendance_query_service import resolve_subject_terms


def test_canonical_weekly_timetable_contains_all_missing_subjects() -> None:
    """All Mon-Fri classes including BAI586 Mini Project, BAIL 504, TRAIN501, BPEK559, NPTEL501 are scheduled."""
    all_codes = {
        slot["subject_code"]
        for slots in CANONICAL_WEEKLY_TIMETABLE.values()
        for slot in slots
    }
    for required in ("BAI586", "BAIL 504", "TRAIN501", "BPEK559", "NPTEL501"):
        assert required in all_codes, f"Missing {required} from CANONICAL_WEEKLY_TIMETABLE"

    friday_codes = [s["subject_code"] for s in CANONICAL_WEEKLY_TIMETABLE[5]]
    assert friday_codes[-1] == "BAI586"
    assert CANONICAL_WEEKLY_TIMETABLE[5][-1]["start_time"] == "13:45:00"
    assert CANONICAL_WEEKLY_TIMETABLE[5][-1]["end_time"] == "16:15:00"


def test_friday_afternoon_auto_resolves_mini_project() -> None:
    """Kiosk context automatically resolves Friday 14:15 IST to BAI586 Mini Project."""
    dummy_mgr = SimpleNamespace(
        diagnostic_mode=False,
        session_id="CSE-AIML-502-SANDHYA",
        manual_subject_code=None,
    )
    fri_afternoon = datetime.datetime(2026, 12, 4, 14, 15, 0)
    with patch("app.api.kiosk.datetime") as mock_dt:
        mock_dt.now.return_value = fri_afternoon
        ctx = _resolve_live_kiosk_context(dummy_mgr)

    assert ctx["subject_code"] == "BAI586"
    assert ctx["subject_name"] == "Mini Project"
    assert ctx["is_override"] is False


def test_kiosk_subject_override_and_face_record_for_mini_project(tmp_path: Path) -> None:
    """Selecting BAI586 via /api/v1/kiosk/subject lets face recognition record directly to Mini Project."""
    tmp_db = tmp_path / "test_kiosk.db"
    recorder = AttendanceRecorder(db_path=tmp_db, ledger_path=tmp_path / "ledger.json")
    now_m = time.monotonic()
    fake_orch = SimpleNamespace(
        _spoof_lockout_until_mono=0.0,
        attendance_recorder=recorder,
        active_attempt=SimpleNamespace(
            attempt_id="att-mp-001",
            challenge_id="chg-mp-001",
            student_id="4MN24CI014",
            student_name="Gowrav M",
            similarity_score=0.94,
            is_verified_ready=True,
            is_attendance_recorded=False,
            last_face_seen_mono=now_m,
            latch_expiry_mono=now_m + 30.0,
            verified_ready_at_mono=now_m,
            state_version=2,
        ),
        is_student_absence_expired=lambda now: False,
        is_verified_ready=lambda: True,
        mark_attendance_recorded=lambda sid, sname: None,
        reset_verification_session=lambda: None,
    )

    class DummyMgr:
        diagnostic_mode = False
        session_id = "CSE-AIML-502-SANDHYA"
        session_status = "IN_PROGRESS"
        manual_subject_code = None
        orchestrator = fake_orch

        def sync_active_session_id(self) -> None:
            if self.manual_subject_code:
                self.session_id = f"CSE-5A-{self.manual_subject_code.replace(' ', '')}-20261204"
            else:
                self.session_id = "CSE-AIML-502-SANDHYA"

        def reset_verification(self) -> None:
            pass

        def get_latest_telemetry(self) -> dict[str, object]:
            return {
                "ui_state": "VERIFIED_READY",
                "ready_to_authorize": True,
                "student_id": "4MN24CI014",
                "student_name": "Gowrav M",
                "similarity_score": 0.94,
                "attempt_id": "att-mp-001",
                "challenge_id": "chg-mp-001",
                "session_id": self.session_id,
            }

    prev_mgr = None
    try:
        prev_mgr = get_stream_manager()
    except Exception:
        prev_mgr = None
    dummy_mgr = DummyMgr()
    set_stream_manager(dummy_mgr)  # type: ignore[arg-type]
    try:
        with patch("app.api.kiosk._enqueue_kiosk_outbox_event", return_value=True):
            client = TestClient(app)

            list_res = client.get("/api/v1/kiosk/subjects")
            assert list_res.status_code == 200
            codes = {s["subject_code"] for s in list_res.json()["subjects"]}
            assert len(CANONICAL_SUBJECT_CATALOG) == 11
            assert {"BAI586", "BAIL 504", "TRAIN501", "BPEK559", "NPTEL501"}.issubset(codes)

            switch_res = client.post("/api/v1/kiosk/subject", json={"subject_code": "MINI PROJECT"})
            assert switch_res.status_code == 200
            switch_body = switch_res.json()
            assert switch_body["action"] == "KIOSK_SUBJECT_LOCKED"
            assert switch_body["details"]["subject_code"] == "BAI586"
            assert switch_body["details"]["is_override"] is True

            rec_res = client.post(
                "/api/v1/kiosk/record",
                json={
                    "attempt_id": "att-mp-001",
                    "challenge_id": "chg-mp-001",
                    "student_id": "4MN24CI014",
                    "session_id": dummy_mgr.session_id,
                },
            )
            assert rec_res.status_code == 200
            rec_body = rec_res.json()
            assert rec_body["success"] is True
            assert rec_body["details"]["subject_code"] == "BAI586"

            with sqlite3.connect(tmp_db) as conn:
                row = conn.execute(
                    "SELECT student_id, subject_code, channel FROM attendance_records LIMIT 1"
                ).fetchone()
            assert row == ("4MN24CI014", "BAI586", "FACE_BIOMETRIC")

            reset_res = client.post("/api/v1/kiosk/subject", json={"subject_code": "AUTO"})
            assert reset_res.status_code == 200
            assert reset_res.json()["action"] == "KIOSK_SUBJECT_AUTO"
    finally:
        if prev_mgr is not None:
            set_stream_manager(prev_mgr)


def test_hermes_aliases_and_dumped_dataset_include_all_11_subjects() -> None:
    """Hermes subject resolver, SQLite DB, and JSON export contain all 11 subjects."""
    assert "BAI586" in resolve_subject_terms("mini project")
    assert "BAIL 504" in resolve_subject_terms("dv lab")
    assert "TRAIN501" in resolve_subject_terms("ptt")
    assert "BPEK559" in resolve_subject_terms("music")
    assert "NPTEL501" in resolve_subject_terms("nptel")

    json_path = Path("web/src/lib/demo-simulation-data.json")
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["total_sessions"] == 333
    assert data["total_records"] == 333 * 64
    for required in ("BAI586", "BAIL 504", "TRAIN501", "BPEK559", "NPTEL501"):
        assert data["subject_breakdown"].get(required, 0) >= 10
