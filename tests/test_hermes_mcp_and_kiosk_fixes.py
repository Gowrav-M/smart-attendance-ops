"""
Regression tests for:
1. MCP STDIO clean JSON-RPC stdout (zero logging corruption) & <= 64-char tool names.
2. Daily biometric kiosk persistence across dates on the default CSE-AIML-502-SANDHYA stream + fail-closed DB error check.
3. Natural 'today' / 'first class' / Period 1 queries across live kiosk check-ins and unified rosters.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

from fastapi import HTTPException
import pytest

from app.api.kiosk import RecordAttendanceRequest, record_kiosk_attendance, set_stream_manager
from app.services.attendance_recorder import AttendanceRecorder
from app.services.camera_stream_manager import CameraStreamManager
from app.services.face_recognition import FaceInferenceResult, IdentityMatchResult, IdentityOutcome
from app.services.hermes.attendance_query_service import parse_natural_date_query
from app.services.hermes.biometric_chat_recognizer import PROJECT_ROOT as BIOMETRIC_PROJECT_ROOT
from app.services.hermes.biometric_chat_recognizer import recognize_students_in_image
from app.services.hermes.mcp_server import (
    DEFAULT_DB_PATH,
    _resolve_student_identifier,
    do_get_attendance_by_time_slot,
    do_get_course_attendance_analysis,
    do_get_daily_attendance_digest,
    do_get_faculty_daily_attendance,
    do_get_ia_attendance_report,
    do_get_present_students_today,
    do_get_student_attendance_timeline,
    do_get_student_shortage_analysis,
    do_get_weekly_attendance_summary,
    do_query_historical_attendance,
    do_summarize_class_attendance,
)
from app.services.hermes.runtime_bridge import HermesRuntimeBridge


def test_mcp_stdio_stdout_clean_jsonrpc_and_tool_names():
    """Launching mcp_server on STDIO must emit ONLY valid JSON-RPC lines on stdout and <=64 char prefixed tool names."""
    init_msg = json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "1.0"},
        },
    })
    initialized_notif = json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})
    list_msg = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    stdin_payload = f"{init_msg}\n{initialized_notif}\n{list_msg}\n"

    proc = subprocess.run(
        [sys.executable, "-m", "app.services.hermes.mcp_server"],
        input=stdin_payload,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=str(Path(__file__).resolve().parents[1]),
    )
    assert proc.returncode == 0, f"stderr: {proc.stderr}"
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    assert len(lines) >= 2, f"Expected JSON-RPC responses on stdout, got: {proc.stdout}"
    parsed = [json.loads(line) for line in lines]
    tools_resp = next((p for p in parsed if p.get("id") == 2), None)
    assert tools_resp is not None, f"Missing tools/list response: {parsed}"
    tools = tools_resp["result"]["tools"]
    assert len(tools) >= 40
    too_long = [t["name"] for t in tools if len(f"mcp__academic_operations__{t['name']}") > 64]
    assert not too_long, f"MCP tool names exceed 64-char limit: {too_long}"


def test_attendance_recorder_allows_same_session_id_on_different_dates(tmp_path: Path):
    """Static default session ID CSE-AIML-502-SANDHYA must persist across distinct lecture_dates while blocking same-day duplicates."""
    db_file = tmp_path / "kiosk.db"
    ledger_file = tmp_path / "ledger.json"
    recorder = AttendanceRecorder(db_path=db_file, ledger_path=ledger_file, debounce_seconds=0.0)

    rec_old = recorder.record_attendance(
        student_id="4MN24CI014",
        student_name="Gowrav M",
        channel="FACE_BIOMETRIC",
        confidence_score=0.92,
        session_id="CSE-AIML-502-SANDHYA",
        lecture_date="2026-11-14",
        subject_code="BCS502",
        period_index=1,
    )
    assert rec_old is not None

    rec_new = recorder.record_attendance(
        student_id="4MN24CI014",
        student_name="Gowrav M",
        channel="FACE_BIOMETRIC",
        confidence_score=0.95,
        session_id="CSE-AIML-502-SANDHYA",
        lecture_date="2026-11-27",
        subject_code="BCS 503-CN",
        period_index=1,
    )
    assert rec_new is not None
    assert rec_new["lecture_date"] == "2026-11-27"

    with sqlite3.connect(db_file) as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM attendance_records WHERE student_id='4MN24CI014'").fetchone()[0]
    assert cnt == 2


def test_kiosk_record_fails_closed_when_persistence_returns_none(tmp_path: Path):
    """If recorder fails to insert and student is not already recorded, /record must raise 500 rather than claiming success."""
    class _BrokenRecorder:
        def is_student_recorded_in_session(self, student_id: str, session_id: str) -> bool:
            return False

        def record_attendance(self, **kwargs):
            return None

    class _FakeOrch:
        active_attempt = None
        attendance_recorder = _BrokenRecorder()

        def mark_attendance_recorded(self, student_id: str, student_name: str) -> None:
            raise AssertionError("Should not mark recorded on DB failure")

    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=False)
    mgr.orchestrator = _FakeOrch()
    mgr.latest_telemetry = {
        "ready_to_authorize": True,
        "student_id": "4MN24CI014",
        "student_name": "Gowrav M",
        "similarity_score": 0.91,
        "session_id": mgr.session_id,
    }
    set_stream_manager(mgr)

    with pytest.raises(HTTPException) as exc_info:
        record_kiosk_attendance(RecordAttendanceRequest(student_id="4MN24CI014", session_id=mgr.session_id))
    assert exc_info.value.status_code == 500


def test_present_students_today_and_first_class_roster():
    """Period='first class' must return 2026-11-27 Period 1 BCS 503-CN with 58 present & 6 absent."""
    res = do_get_present_students_today(data_mode="UNIFIED", target_date="2026-11-27", period="first class", db_path=DEFAULT_DB_PATH)
    assert res["target_date"] == "2026-11-27"
    assert res["total_sessions"] == 4
    assert len(res["sessions"]) == 1
    p1 = res["sessions"][0]
    assert p1["period_number"] == 1
    assert p1["start_time"].startswith("08:30")
    assert p1["subject_code"] == "BCS 503-CN"
    assert p1["present_count"] == 58
    assert p1["absent_count"] == 6
    assert len(res["present_students"]) == 58
    assert len(res["absent_students"]) == 6
    assert any("4MN24CI014" in s for s in res["present_students"])

    slot_res = do_get_attendance_by_time_slot("first class", target_date="2026-11-27", db_path=DEFAULT_DB_PATH)
    assert slot_res["time_slot"] == "08:30:00"
    assert slot_res["period_number"] == 1
    assert len(slot_res["present_students"]) == 58

    digest = do_get_daily_attendance_digest("2026-11-27", db_path=DEFAULT_DB_PATH)
    assert len(digest["timetable_periods"]) == 4


def test_empty_weekend_day_returns_zero_classes_never_fabricated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Sunday/unscheduled empty dates must report 0 classes instead of fabricating 4 simulated subjects."""
    from app.services.hermes import mcp_server as mcp_mod

    empty_db = tmp_path / "empty_sunday.db"
    with sqlite3.connect(empty_db) as conn:
        conn.execute(
            "CREATE TABLE attendance_records (record_id TEXT PRIMARY KEY, session_id TEXT, student_id TEXT, student_name TEXT, recognition_channel TEXT, confidence_score REAL, snapshot_path TEXT, timestamp_utc TEXT, status TEXT)"
        )
        conn.commit()

    class _EmptyQuery:
        def select(self, *_a, **_kw):
            return self
        def eq(self, *_a, **_kw):
            return self
        def neq(self, *_a, **_kw):
            return self
        def order(self, *_a, **_kw):
            return self
        def execute(self):
            return type("_Res", (), {"data": []})()

    class _EmptyClient:
        def table(self, *_a, **_kw):
            return _EmptyQuery()

    class _EmptyOp:
        client = _EmptyClient()
        def sync_live_sessions(self, *_a, **_kw):
            return None

    class _EmptyEngine:
        def execute_query(self, **_kw):
            return {"individual_records": [], "session_breakdown": []}

    monkeypatch.setattr(mcp_mod, "get_operational_client", lambda **_kw: _EmptyOp())
    monkeypatch.setattr(mcp_mod, "AttendanceQueryEngine", lambda **_kw: _EmptyEngine())

    digest = do_get_daily_attendance_digest("2026-12-06", db_path=empty_db)
    assert digest["total_active_sessions"] == 0
    assert digest["timetable_periods"] == []
    assert digest["sessions"] == []
    assert "No classes" in digest["daily_attendance_summary"]


def test_runtime_bridge_handles_who_is_present_today_first_class(monkeypatch: pytest.MonkeyPatch):
    """Fast-path REST fallback also resolves natural 'who is present today fro first class' queries."""
    from datetime import datetime as _real_datetime
    from app.services.hermes import mcp_server as mcp_mod
    from app.services.hermes import runtime_bridge as rb_mod

    class _FixedDatetime(_real_datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 27, 9, 5, 0, tzinfo=tz) if tz else cls(2026, 11, 27, 9, 5, 0)

    monkeypatch.setattr(rb_mod, "datetime", _FixedDatetime)
    monkeypatch.setattr(mcp_mod, "datetime", _FixedDatetime)

    bridge = HermesRuntimeBridge(db_path=DEFAULT_DB_PATH)
    out = bridge._execute_chat_fast(
        "who is present today fro first class",
        session_id="test-first-class",
        faculty_user_id="faculty-sandhya-r",
    )
    msg = out["message"]
    assert msg["tool_calls"][0]["tool"] == "get_present_students_today"
    assert "Period 1" in msg["content"] or "08:30" in msg["content"] or "P1" in msg["content"]


def test_present_students_today_whole_day_aggregates_all_periods():
    """Whole-day query without period filter must aggregate all 4 periods, not just Period 1."""
    res = do_get_present_students_today(data_mode="UNIFIED", target_date="2026-11-27", period=None, db_path=DEFAULT_DB_PATH)
    assert res["target_date"] == "2026-11-27"
    assert res["total_sessions"] == 4
    assert len(res["sessions"]) == 4
    assert len(res["periods_summary"]) == 4
    assert len(res["all_periods_overview"]) == 4
    assert res["present_all_periods_count"] == 50
    assert res["present_any_period_count"] == 64
    assert len(res["partial_attendance_students"]) == 14
    assert res["absent_all_periods"] == []
    assert "P1" in res["message"] and "P4" in res["message"]

    bridge = HermesRuntimeBridge(db_path=DEFAULT_DB_PATH)
    fast = bridge._execute_chat_fast("who is present today?", session_id="test-whole-day", faculty_user_id="faculty-sandhya-r")
    assert fast["message"]["tool_calls"][0]["tool"] == "get_present_students_today"


def test_parse_natural_date_query_extended_expressions():
    """Verify natural relative dates, weekdays, and month ranges resolve deterministically."""
    for expr in ("tomorrow", "day before yesterday", "this month", "last month", "last friday", "previous week"):
        start_s, end_s, label = parse_natural_date_query(expr)
        assert start_s is not None and end_s is not None, f"Failed to parse '{expr}'"
        assert label


def test_student_identifier_resolution_names_suffixes_and_ambiguity():
    """Student resolution must support full names, non-4MN24CI suffixes, and ambiguous names."""
    khatal = _resolve_student_identifier("Student 21", db_path=DEFAULT_DB_PATH)
    assert khatal["found"] is True
    assert khatal["student_id"] == "4MN24CI022"
    assert khatal["ambiguous"] is False

    lat = _resolve_student_identifier("400", db_path=DEFAULT_DB_PATH)
    assert lat["student_id"] == "4MN25CI400"

    sr_exact = _resolve_student_identifier("4MN23CI042", db_path=DEFAULT_DB_PATH)
    assert sr_exact["student_id"] == "4MN23CI042"
    assert sr_exact["ambiguous"] is False

    amb_042 = _resolve_student_identifier("042", db_path=DEFAULT_DB_PATH)
    assert amb_042["ambiguous"] is True
    assert {m["student_id"] for m in amb_042["matches"]} >= {"4MN23CI042", "4MN24CI042"}

    amb_shreya = _resolve_student_identifier("Shreya", db_path=DEFAULT_DB_PATH)
    assert amb_shreya["ambiguous"] is True
    assert len(amb_shreya["matches"]) == 2

    timeline = do_get_student_attendance_timeline("Student 21", db_path=DEFAULT_DB_PATH)
    assert timeline["student_id"] == "4MN24CI022"
    assert timeline["total_conducted"] > 0

    hist = do_query_historical_attendance("2026-11-27", "2026-11-27", student_id="Student 21", db_path=DEFAULT_DB_PATH)
    assert hist["student_filter"] == "4MN24CI022"


def test_real_cohort_shortage_ia_course_weekly_and_faculty_tools():
    """Verify shortage, IA alias, course alias, unified session summary, weekly, and faculty tools use real 64-student data."""
    shortage_indiv = do_get_student_shortage_analysis("CN", "Student 21", db_path=DEFAULT_DB_PATH)
    assert shortage_indiv["data_source"] == "aggregate_attendance_summaries"
    assert shortage_indiv["student_summary"]["student_id"] == "4MN24CI022"
    assert shortage_indiv["student_summary"]["conducted_classes"] == 22
    assert shortage_indiv["student_summary"]["attended_classes"] == 16

    shortage_roster = do_get_student_shortage_analysis("CN", db_path=DEFAULT_DB_PATH)
    assert shortage_roster["total_enrolled"] == 64

    ia_all = do_get_ia_attendance_report("IA-1", db_path=DEFAULT_DB_PATH)
    assert ia_all["assessment_period"] == "1st IA"
    assert ia_all["total_students"] == 64
    assert ia_all["total_subjects"] == 6

    ia_cn = do_get_ia_attendance_report("IA-1", subject_code="CN", db_path=DEFAULT_DB_PATH)
    assert ia_cn["total_subjects"] == 1
    assert ia_cn["subject_summaries"][0]["subject_code"] == "BCS502"

    course_cn = do_get_course_attendance_analysis("CN", db_path=DEFAULT_DB_PATH)
    assert course_cn["course_name"] == "Computer Networks"
    assert course_cn["total_enrolled"] == 64
    assert course_cn["total_conducted"] == 22

    weekly = do_get_weekly_attendance_summary("this week", db_path=DEFAULT_DB_PATH)
    assert weekly["total_sessions"] >= 0
    assert "summary" in weekly

    fac = do_get_faculty_daily_attendance("Sandhya", "2026-11-27", db_path=DEFAULT_DB_PATH)
    assert fac["total_sessions"] >= 1
    sess = fac["sessions"][0]
    assert len(sess["present_students"]) == 58
    assert len(sess["absent_students"]) == 6

    sess_sum = do_summarize_class_attendance(sess["session_id"], db_path=DEFAULT_DB_PATH)
    assert sess_sum["enrolled_capacity"] == 64
    assert sess_sum["present_count"] == 58
    assert sess_sum["absent_count"] == 6


def test_biometric_chat_recognizer_readonly_matched_unknown_and_role_gating(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Read-only biometric recognition must match enrolled faces, mark static uploads honestly, and deny STUDENT role."""
    import cv2
    import numpy as np
    from fastapi.testclient import TestClient
    from app.services.hermes_local_bridge import PAIRING_TOKEN, app as bridge_app

    sample_img = tmp_path / "snapshot_test.jpg"
    canvas = np.full((240, 320, 3), 120, dtype=np.uint8)
    assert cv2.imwrite(str(sample_img), canvas)

    class _FakeMatchedProvider:
        min_face_size = 50
        enrolled_gallery = {"4MN24CI014": [np.zeros(128, dtype=np.float32)]}

        def detect_and_embed(self, image, require_quality=False, compute_embedding=True):
            return [
                FaceInferenceResult(
                    bbox=[40, 30, 120, 120],
                    landmarks=[[80, 70], [120, 70], [100, 95], [85, 120], [115, 120]],
                    confidence=0.96,
                    quality_score=0.91,
                    liveness_score=0.88,
                    liveness_outcome="BONA_FIDE",
                    embedding_vector=[0.1] * 128,
                )
            ]

        def evaluate_quality(self, crop):
            return True, 0.91, "OK"

        def match_identity(self, embedding):
            return IdentityMatchResult(
                outcome=IdentityOutcome.MATCHED,
                student_id="4MN24CI014",
                top1_score=0.82,
                top2_score=0.31,
                margin=0.51,
                reason="Matched 4MN24CI014",
            )

    res_live = recognize_students_in_image(
        sample_img,
        is_live_camera=True,
        role="FACULTY",
        db_path=DEFAULT_DB_PATH,
        provider=_FakeMatchedProvider(),
    )
    assert res_live["status"] == "SUCCESS"
    assert res_live["read_only"] is True
    assert res_live["attendance_modified"] is False
    assert res_live["verification_mode"] == "LIVE_CAMERA_SNAPSHOT"
    assert res_live["recognized_count"] == 1
    st = res_live["recognized_students"][0]
    assert st["student_id"] == "4MN24CI014"
    assert "GOWRAV" in st["student_name"].upper()
    assert st["overall_conducted"] > 0

    class _FakeUnknownProvider(_FakeMatchedProvider):
        def match_identity(self, embedding):
            return IdentityMatchResult(
                outcome=IdentityOutcome.UNKNOWN,
                student_id=None,
                top1_score=0.29,
                top2_score=0.22,
                margin=0.07,
                reason="Below acceptance threshold",
            )

    res_upload = recognize_students_in_image(
        sample_img,
        is_live_camera=False,
        role="ADMIN",
        db_path=DEFAULT_DB_PATH,
        provider=_FakeUnknownProvider(),
    )
    assert res_upload["status"] == "SUCCESS"
    assert res_upload["verification_mode"] == "UPLOADED_STATIC_IMAGE"
    assert res_upload["recognized_count"] == 0
    assert res_upload["faces"][0]["match_outcome"] == "UNKNOWN"
    assert res_upload["faces"][0]["liveness_outcome"] == "NOT_APPLICABLE_STATIC_UPLOAD"

    denied = recognize_students_in_image(sample_img, role="STUDENT", provider=_FakeMatchedProvider())
    assert denied["status"] == "FORBIDDEN"
    assert denied["recognized_students"] == []

    client = TestClient(bridge_app)
    # Without token from non-loopback testclient host -> 401
    http_unauth = client.post(
        "/api/bridge/biometrics/recognize-image",
        json={"image_path": str(sample_img), "is_live_camera": False, "role": "STUDENT"},
    )
    assert http_unauth.status_code == 401

    # With valid pairing token but STUDENT role -> 403
    http_denied = client.post(
        "/api/bridge/biometrics/recognize-image",
        headers={"X-Bridge-Token": PAIRING_TOKEN},
        json={"image_path": str(sample_img), "is_live_camera": False, "role": "STUDENT"},
    )
    assert http_denied.status_code == 403

    # Verify encrypted gallery & DPAPI key load cleanly even when CWD != PROJECT_ROOT
    sample_real = BIOMETRIC_PROJECT_ROOT / "models" / "sample_face.jpg"
    if sample_real.exists():
        http_faculty = client.post(
            "/api/bridge/biometrics/recognize-image",
            headers={"X-Bridge-Token": PAIRING_TOKEN},
            json={"image_path": str(sample_real), "is_live_camera": False, "role": "FACULTY"},
        )
        assert http_faculty.status_code == 200
        body = http_faculty.json()
        assert body["status"] == "SUCCESS"
        assert body["read_only"] is True
        assert body["attendance_modified"] is False
        assert body["enrolled_gallery_count"] >= 2

        monkeypatch.chdir(tmp_path)
        res_real = recognize_students_in_image(
            sample_real,
            is_live_camera=False,
            role="FACULTY",
            db_path=DEFAULT_DB_PATH,
        )
        assert res_real["status"] == "SUCCESS"
        assert res_real["enrolled_gallery_count"] >= 2
        assert res_real["read_only"] is True
        assert res_real["attendance_modified"] is False


def test_kiosk_obsidian_faceid_ui_and_zero_neon_cyan():
    """Verify upgraded Kiosk serves Face-ID canvas, Dynamic Island HUD, and Obsidian+Gold+Sage palette without #00f0ff."""
    kiosk_html = (BIOMETRIC_PROJECT_ROOT / "app" / "static" / "kiosk" / "index.html").read_text(encoding="utf-8")
    kiosk_css = (BIOMETRIC_PROJECT_ROOT / "app" / "static" / "kiosk" / "css" / "styles.css").read_text(encoding="utf-8")
    kiosk_cam_js = (BIOMETRIC_PROJECT_ROOT / "app" / "static" / "kiosk" / "js" / "components" / "camera.js").read_text(encoding="utf-8")

    assert 'id="biometricCanvas"' in kiosk_html
    assert 'id="cameraDynamicIsland"' in kiosk_html
    assert 'id="btnAuthorizeAttendance"' in kiosk_html
    assert 'id="btnToggleAudio"' in kiosk_html
    assert "#00f0ff" not in kiosk_css.lower()
    assert "#111113" in kiosk_css.lower()
    assert "#fce77a" in kiosk_css.lower()
    assert "#b0c58a" in kiosk_css.lower()
    assert "requestAnimationFrame" in kiosk_cam_js
    assert "face_landmarks" in kiosk_cam_js


def test_mirror_mode_alignment_kiosk_and_hermes_bridge():
    """Verify selfie-mirror orientation defaults on Kiosk + Hermes bridge stay synced with left/right liveness yaw."""
    import numpy as np
    from app.services.active_liveness_service import (
        ActiveLivenessService,
        ChallengeAction,
        LivenessSessionState,
    )
    from app.services.hermes_local_bridge import LaptopCameraManager

    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=True)
    assert mgr.mirror_camera is True
    mgr.initialize_orchestrator()
    assert mgr.orchestrator is not None
    assert mgr.orchestrator.mirror_mode is True
    assert mgr.orchestrator.liveness_service.mirror_mode is True

    direct_mgr = CameraStreamManager(camera_index=999, diagnostic_mode=True, mirror_camera=False)
    direct_mgr.initialize_orchestrator()
    assert direct_mgr.orchestrator.liveness_service.mirror_mode is False

    # Check horizontal flip helper in Hermes LaptopCameraManager
    asym = np.zeros((10, 10, 3), dtype=np.uint8)
    asym[:, 0] = [0, 0, 255]  # Left column red before flip
    bridge_cam = LaptopCameraManager.__new__(LaptopCameraManager)
    bridge_cam.mirror_camera = True
    flipped = bridge_cam._orient_frame(asym)
    assert np.array_equal(flipped[0, -1], np.array([0, 0, 255], dtype=np.uint8))
    assert np.array_equal(flipped[0, 0], np.array([0, 0, 0], dtype=np.uint8))

    # Mirror liveness: subject turning left moves nose toward smaller X (-yaw_shift in screen coordinates)
    service = ActiveLivenessService(timeout_seconds=5.0, hold_frames=2, mirror_mode=True)
    service.configure_session(ChallengeAction.TURN_LEFT, ChallengeAction.TURN_RIGHT)

    def _lm(yaw_shift: float):
        return [
            [80.0, 100.0],
            [140.0, 100.0],
            [110.0 + yaw_shift * 60.0, 146.4],
            [85.0, 180.0],
            [135.0, 180.0],
        ]

    for _ in range(2):
        service.process_frame(_lm(0.0))
    assert service.state == LivenessSessionState.CHALLENGE_STEP_1

    # Turn LEFT on mirrored screen -> nose shifts left (-X)
    for _ in range(2):
        service.process_frame(_lm(-0.15))
    assert service.state == LivenessSessionState.STEP_1_PASSED

    service.process_frame(_lm(0.0))
    assert service.state == LivenessSessionState.CHALLENGE_STEP_2

    # Turn RIGHT on mirrored screen -> nose shifts right (+X)
    for _ in range(2):
        res = service.process_frame(_lm(0.15))
    assert service.state == LivenessSessionState.LIVENESS_PASSED
    assert res.is_completed is True


def test_kiosk_outbox_enqueue_and_cloud_session_sync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify out-of-hours slot fallback, sync outbox enqueueing from /record, and CloudSupabaseClient provisioning."""
    import asyncio
    from datetime import datetime
    from app.api import kiosk as kiosk_api
    from app.api.outbox import get_sync_worker, set_outbox, set_sync_worker
    from app.db.outbox import SQLiteOutbox
    from app.services.cloud_sync_client import CloudSupabaseClient
    from app.services.outbox_sync_worker import OutboxSyncWorker

    # 1. Verify _resolve_live_kiosk_context attaches afternoon out-of-hours scan on 2026-11-27 to Period 4 BCS 503-ToC
    class _FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 27, 15, 2, 0, tzinfo=tz)

    monkeypatch.setattr(kiosk_api, "datetime", _FixedDatetime)
    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=False)
    ctx = kiosk_api._resolve_live_kiosk_context(mgr, db_path=DEFAULT_DB_PATH)
    assert ctx["lecture_date"] == "2026-11-27"
    assert ctx["period_index"] == 4
    assert ctx["subject_code"] == "BCS 503-ToC"
    assert ctx["effective_session_id"] == "CSE-AIML-502-SANDHYA@2026-11-27-P4"

    # 2. Verify record_kiosk_attendance enqueues to SQLiteOutbox using get_sync_worker default CloudSupabaseClient
    from app.api.outbox import get_outbox

    prev_box = get_outbox()
    prev_worker = get_sync_worker()
    test_box = SQLiteOutbox(db_path=tmp_path / "edge_outbox.db")
    asyncio.run(test_box.initialize())
    try:
        set_outbox(test_box)
        set_sync_worker(None)
        worker = get_sync_worker()
        assert isinstance(worker.client, CloudSupabaseClient)

        rec = AttendanceRecorder(
            db_path=tmp_path / "att.db",
            ledger_path=tmp_path / "ledger.json",
            debounce_seconds=0.0,
        )

        class _Orch:
            active_attempt = None
            attendance_recorder = rec

            def mark_attendance_recorded(self, student_id: str, student_name: str) -> None:
                self.recorded = (student_id, student_name)

        mgr.orchestrator = _Orch()
        mgr.latest_telemetry = {
            "ready_to_authorize": True,
            "student_id": "4MN24CI014",
            "student_name": "Gowrav M",
            "similarity_score": 0.89,
            "session_id": mgr.session_id,
        }
        set_stream_manager(mgr)

        resp = record_kiosk_attendance(RecordAttendanceRequest(student_id="4MN24CI014", session_id=mgr.session_id))
        assert resp.success is True
        assert resp.action == "ATTENDANCE_RECORDED"

        batch = asyncio.run(test_box.get_pending_batch())
        assert len(batch) == 1
        assert batch[0]["session_id"] == "CSE-AIML-502-SANDHYA@2026-11-27-P4"
        payload = json.loads(batch[0]["payload_json"])
        assert payload["metadata"]["verification_method"] == "FACE_MATCH_WITH_LIVENESS"
        assert payload["metadata"]["subject_code"] == "BCS 503-ToC"
    finally:
        set_outbox(prev_box)
        set_sync_worker(prev_worker)

    # 3. Verify CloudSupabaseClient provisions UUID session before edge-attendance-receiver
    called_urls: list[str] = []

    class _Resp:
        def __init__(self, status_code: int, body: dict):
            self.status_code = status_code
            self._body = body
            self.text = json.dumps(body)

        def json(self):
            return self._body

    class _FakeHttp:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None, headers=None):
            called_urls.append(url)
            if "provision_kiosk_lecture_session" in url:
                return _Resp(200, {"success": True, "session_id": "11111111-2222-3333-4444-555555555555"})
            assert json["session_id"] == "11111111-2222-3333-4444-555555555555"
            assert json["verification_method"] == "FACE_MATCH_WITH_LIVENESS"
            return _Resp(200, {"success": True, "ack_id": "cloud-ack-test", "conflict": False})

    monkeypatch.setattr("app.services.cloud_sync_client.httpx.AsyncClient", _FakeHttp)
    client = CloudSupabaseClient(device_secret="0" * 64)
    sync_res = asyncio.run(client.push_attendance_event(batch[0]))
    assert sync_res["success"] is True
    assert sync_res["ack_id"] == "cloud-ack-test"
    assert any("provision_kiosk_lecture_session" in u for u in called_urls)
    assert any("edge-attendance-receiver" in u for u in called_urls)
    _ = OutboxSyncWorker
