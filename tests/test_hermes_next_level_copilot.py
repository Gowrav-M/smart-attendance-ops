"""
Regression tests for Next-Level Hermes Agent Co-Pilot capabilities:
1. Streaming mode preserved for image prompts (--format stream-json, never -Q blindfold).
2. Multi-frame burst temporal voting & live session roster diffing.
3. Code-free PDF/XLSX & VTU compliance Google Doc / local doc factory.
4. Gmail default role="FACULTY" governance check vs explicit ADMIN clearance.
5. CronBriefingService triage pass + acknowledge + 1-click APPROVAL_PROPOSAL_CARD payloads.
6. MCP tool registration & <= 64-char prefixed tool names.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.services.hermes.biometric_chat_recognizer import recognize_students_in_burst
from app.services.hermes.cron_briefing_service import CronBriefingService
from app.services.hermes.google.docs_generator import AcademicDocsGenerator
from app.services.hermes.mcp_server import (
    do_diff_recognized_with_session,
    do_export_attendance_document,
    do_gmail_create_draft,
)
from app.services.hermes_local_bridge import _build_hermes_chat_cmd, extract_and_stage_artifacts


def test_build_hermes_chat_cmd_preserves_stream_json_with_image(tmp_path: Path):
    """Attaching an image must keep --format stream-json and never fall back to -Q blindfold."""
    img = tmp_path / "snapshot_test.jpg"
    img.write_bytes(b"fakejpeg")
    cmd = _build_hermes_chat_cmd("Verify faces", tmp_path, session_id="conv-123", resolved_img=img)
    assert "--format" in cmd
    assert "stream-json" in cmd
    assert "-Q" not in cmd


def test_recognize_students_in_burst_temporal_consensus(tmp_path: Path):
    """Multi-frame burst requires >=2 frame hits and tolerates 1 noisy/spoof frame out of 4."""
    frames = [tmp_path / f"burst_{i}.jpg" for i in range(4)]
    for f in frames:
        f.write_bytes(b"jpg")

    fake_frame_results = [
        {
            "status": "SUCCESS",
            "enrolled_gallery_count": 3,
            "total_cohort_count": 64,
            "recognized_students": [
                {
                    "student_id": "4MN24CI014",
                    "student_name": "Gowrav M",
                    "similarity_score": 0.62,
                    "liveness_outcome": "LIVE",
                    "liveness_score": 0.88,
                }
            ],
            "faces": [],
        },
        {
            "status": "SUCCESS",
            "enrolled_gallery_count": 3,
            "total_cohort_count": 64,
            "recognized_students": [
                {
                    "student_id": "4MN24CI014",
                    "student_name": "Gowrav M",
                    "similarity_score": 0.59,
                    "liveness_outcome": "SPOOF_FLAG",
                    "liveness_score": 0.41,
                }
            ],
            "faces": [{"match_outcome": "UNKNOWN", "liveness_outcome": "SPOOF_FLAG", "reason": "Glare"}],
        },
        {
            "status": "SUCCESS",
            "enrolled_gallery_count": 3,
            "total_cohort_count": 64,
            "recognized_students": [
                {
                    "student_id": "4MN24CI014",
                    "student_name": "Gowrav M",
                    "similarity_score": 0.65,
                    "liveness_outcome": "LIVE",
                    "liveness_score": 0.91,
                }
            ],
            "faces": [],
        },
        {
            "status": "SUCCESS",
            "enrolled_gallery_count": 3,
            "total_cohort_count": 64,
            "recognized_students": [],
            "faces": [],
        },
    ]

    with patch("app.services.hermes.biometric_chat_recognizer.recognize_students_in_image", side_effect=fake_frame_results):
        res = recognize_students_in_burst(frames, role="FACULTY")

    assert res["status"] == "SUCCESS"
    assert res["read_only"] is True
    assert res["attendance_modified"] is False
    assert res["frames_analyzed"] == 4
    assert res["recognized_count"] == 1
    st = res["recognized_students"][0]
    assert st["student_id"] == "4MN24CI014"
    assert st["frame_hits"] == 3
    assert st["temporal_consensus"] == "VERIFIED_LIVE_BURST"

    # Student role must be blocked
    denied = recognize_students_in_burst(frames, role="STUDENT")
    assert denied["status"] == "FORBIDDEN"


def test_diff_recognized_with_session_partitions_roster():
    """Live roster diff splits recognized students into Present, Ready-to-Stage, and Missing."""
    mock_op = MagicMock()
    mock_op.fetch_active_session_roster.return_value = {
        "data_source": "supabase_live",
        "session_id": "11111111-1111-1111-1111-111111111111",
        "session": {"subject_code": "BCS 501", "subject_name": "Software Engineering"},
        "target_date": "2026-11-28",
        "total_enrolled": 3,
        "roster": [
            {"student_usn": "4MN24CI001", "student_name": "Aditi Rao", "current_status": "PRESENT"},
            {"student_usn": "4MN24CI014", "student_name": "Gowrav M", "current_status": "ABSENT"},
            {"student_usn": "4MN24CI025", "student_name": "Manoj Gowda", "current_status": "UNRECORDED"},
        ],
    }

    with patch("app.services.hermes.mcp_server.get_operational_client", return_value=mock_op):
        res = do_diff_recognized_with_session(["4MN24CI014"], course_code="BCS 501")

    assert res["card_type"] == "VISION_ROLLCALL_CARD"
    assert res["attendance_modified"] is False
    assert len(res["already_present_cloud"]) == 1
    assert res["already_present_cloud"][0]["student_usn"] == "4MN24CI001"
    assert len(res["seen_in_burst_needs_stage"]) == 1
    assert res["seen_in_burst_needs_stage"][0]["student_usn"] == "4MN24CI014"
    assert res["missing_from_class_count"] == 1


def test_gmail_create_draft_defaults_to_faculty_governance(tmp_path: Path):
    """Default role must enforce FACULTY approval unless ADMIN is explicitly passed."""
    fac_res = do_gmail_create_draft(
        recipient="student014@example.edu",
        subject="Shortage Advisory",
        body="Please review attendance.",
        student_id="4MN24CI014",
        db_path=tmp_path / "test.db",
    )
    assert fac_res["is_admin_cleared"] is False
    assert fac_res["requires_human_approval"] is True

    adm_res = do_gmail_create_draft(
        recipient="student014@example.edu",
        subject="Admin Notice",
        body="Official notice.",
        student_id="4MN24CI014",
        sender_faculty_id="admin",
        role="ADMIN",
        db_path=tmp_path / "test.db",
    )
    assert adm_res["is_admin_cleared"] is True
    assert adm_res["requires_human_approval"] is False


def test_code_free_document_exports_and_py_filter(tmp_path: Path):
    """Code-free exporter emits real PDF/XLSX files without .py helper leakage."""
    pdf_res = do_export_attendance_document(
        report_type="student_summary",
        output_format="pdf",
        student_id="4MN24CI014",
    )
    assert pdf_res["status"] == "SUCCESS"
    pdf_path = Path(pdf_res["file_path"])
    assert pdf_path.exists()
    assert pdf_path.suffix == ".pdf"

    xlsx_res = do_export_attendance_document(
        report_type="shortage_list",
        output_format="xlsx",
        course_code="BCS 501",
    )
    assert xlsx_res["status"] == "SUCCESS"
    xlsx_path = Path(xlsx_res["file_path"])
    assert xlsx_path.exists()
    assert xlsx_path.suffix == ".xlsx"

    # When both a generated PDF and a .py helper path are mentioned, .py must be stripped from download pills
    staged = extract_and_stage_artifacts([f"Saved {pdf_path} via D:\\SmartAttendanceAgent\\workspace\\create_attendance_summary.py"])
    assert any(item["name"] == pdf_path.name for item in staged)
    assert not any(item["name"].endswith(".py") for item in staged)

    # Local Google Docs compliance fallback generates formatted file when offline
    doc_gen = AcademicDocsGenerator(creds=None, reports_dir=tmp_path, offline_only=True)
    doc_res = doc_gen.generate_vtu_doc(
        doc_type="shortage_warning_notice",
        course_code="BCS 501",
        shortage_rows=[{"student_id": "4MN24CI004", "student_name": "Bharath N", "attended": 22, "conducted": 42, "percentage": 52.4, "classes_needed_to_reach_75": 38}],
    )
    assert doc_res["status"] == "SUCCESS"
    assert Path(doc_res["file_path"]).exists()

    # Clean up generated sample artifacts created inside workspace/reports
    pdf_path.unlink(missing_ok=True)
    xlsx_path.unlink(missing_ok=True)


def test_cron_briefing_service_triage_and_ack(tmp_path: Path):
    """CronBriefingService aggregates conflicts/disputes/emails into 1-click APPROVAL_PROPOSAL_CARDs safely."""
    svc = CronBriefingService(briefings_dir=tmp_path / "briefings", cron_output_dir=tmp_path / "cron_out")
    mock_op = MagicMock()
    mock_op.fetch_pending_conflicts.return_value = [
        {
            "conflict_id": "conf-1",
            "session_id": "sess-1",
            "student_id": "stu-1",
            "student_usn": "4MN24CI014",
            "student_name": "Gowrav M",
            "subject_code": "BCS 501",
            "session_date": "2026-11-28",
            "conflict_reason": "Low PAD score on backlit entrance",
        }
    ]
    mock_op.fetch_student_disputes.return_value = []

    mock_notifier = MagicMock()
    mock_notifier.search_student_messages.return_value = {
        "messages": [
            {
                "message_id": "msg-leave-1",
                "student_usn": "4MN24CI014",
                "student_name": "Gowrav M",
                "subject": "Medical Leave Request",
                "date": "2026-11-28",
            }
        ]
    }

    with patch("app.services.hermes.cron_briefing_service.get_operational_client", return_value=mock_op), \
         patch("app.services.hermes.cron_briefing_service.StudentGmailNotifier", return_value=mock_notifier):
        briefing = svc.run_triage_pass(days_back=7)
        listing = svc.list_briefings()
        ack = svc.acknowledge_briefing(briefing["briefing_id"], reviewer_user_id="prof-sandhya")

    assert briefing["summary"]["pending_conflicts"] == 1
    assert briefing["summary"]["leave_emails_scanned"] == 1
    assert briefing["action_cards"][0]["card_type"] == "APPROVAL_PROPOSAL_CARD"
    assert listing["unacknowledged_briefings"] == 1
    assert ack["status"] == "ACKNOWLEDGED"
    assert ack["briefing"]["acknowledged"] is True


def test_cron_jobs_reader_extracts_nested_response(tmp_path: Path):
    """list_cron_jobs reads jobs.json and extracts the ## Response text from cron/output/<id>/*.md."""
    jobs_file = tmp_path / "jobs.json"
    out_dir = tmp_path / "output"
    job_sub = out_dir / "job123"
    job_sub.mkdir(parents=True)
    (job_sub / "2026-11-28_15-37-50.md").write_text(
        "# Cron Job\n\n## Prompt\nignored\n\n## Response\n\nFound Monday leave email from 4MN24CI014.\n",
        encoding="utf-8",
    )
    jobs_file.write_text(
        json.dumps({
            "jobs": [
                {
                    "id": "job123",
                    "name": "Monitor Gmail",
                    "schedule_display": "every 30s",
                    "state": "completed",
                    "enabled": False,
                    "last_run_at": "2026-11-28T15:37:50+05:30",
                    "deliver": "origin",
                }
            ]
        }),
        encoding="utf-8",
    )

    svc = CronBriefingService(briefings_dir=tmp_path / "briefings", cron_output_dir=out_dir, cron_jobs_path=jobs_file)
    res = svc.list_cron_jobs()
    assert res["total_count"] == 1
    assert res["jobs"][0]["latest_response"] == "Found Monday leave email from 4MN24CI014."


def test_new_mcp_tools_registered_under_64_chars():
    """All newly added MCP tools must register cleanly with prefixed names <= 64 chars."""
    init_msg = json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "pytest", "version": "1.0"}},
    })
    notif = json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})
    list_msg = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})

    proc = subprocess.Popen(
        [sys.executable, "-m", "app.services.hermes.mcp_server"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=str(Path(__file__).resolve().parents[1]),
    )
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write(init_msg + "\n")
    proc.stdin.flush()
    init_line = proc.stdout.readline()
    assert '"id": 1' in init_line or '"id":1' in init_line
    proc.stdin.write(notif + "\n" + list_msg + "\n")
    proc.stdin.flush()
    tools_line = proc.stdout.readline()
    proc.stdin.close()
    proc.wait(timeout=30)
    assert proc.returncode == 0
    tools_resp = json.loads(tools_line)
    names = {t["name"] for t in tools_resp["result"]["tools"]}
    expected_new = {
        "list_pending_conflicts_and_disputes",
        "reconcile_leave_emails_conflicts",
        "diff_recognized_with_session",
        "camera_burst_rollcall_audit",
        "export_attendance_google_sheet",
        "read_google_sheet",
        "update_google_sheet_cells",
        "share_google_workspace_file",
        "list_upcoming_calendar_events",
        "create_faculty_followup_task",
        "generate_vtu_compliance_doc",
        "export_attendance_document",
    }
    assert expected_new.issubset(names), f"Missing MCP tools: {expected_new - names}"
    too_long = [n for n in names if len(f"mcp__academic_operations__{n}") > 64]
    assert not too_long, f"MCP tool names exceed 64 chars: {too_long}"


def test_google_workspace_shortage_xlsx_and_drive_sharing(tmp_path: Path):
    """Verifies XLSX shortage export has non-zero rows + yellow styling, peak absence has no KeyError, and Drive sharing works."""
    import openpyxl
    from app.services.hermes.google.drive_sharing import share_drive_file
    from app.services.hermes.google.historical_sheets_exporter import HistoricalSheetsExporter
    from app.services.hermes.mcp_server import (
        do_export_attendance_google_sheet,
        do_get_peak_absence_analysis,
        do_get_student_shortage_analysis,
    )

    # 1. Peak absence must never raise KeyError('unexcused_absent_count')
    peak = do_get_peak_absence_analysis("2026-09-01", "2026-12-06")
    assert "top_peak_absence_dates" in peak

    # 2. BCS 501 shortage analysis exposes non-empty shortage_students & all_students
    sh = do_get_student_shortage_analysis("BCS 501", threshold_percentage=85.0)
    assert sh["shortage_count"] > 0
    assert sh["shortage_students"] == sh["critical_detention_risk_students"]
    assert len(sh["all_students"]) >= 7

    # 3. Direct XLSX shortage export returns >0 rows & highlights shortage rows in yellow
    xlsx_res = do_export_attendance_document(
        report_type="shortage_list",
        output_format="xlsx",
        course_code="BCS 501",
    )
    assert xlsx_res["status"] == "SUCCESS"
    assert xlsx_res["rows_exported"] > 0
    wb = openpyxl.load_workbook(xlsx_res["file_path"])
    ws = wb["Shortage_List"]
    hdr_row = next(r for r in range(1, ws.max_row + 1) if ws.cell(row=r, column=1).value == "USN")
    first_data_fill = ws.cell(row=hdr_row + 1, column=1).fill.start_color.rgb
    assert str(first_data_fill).endswith(("FDE047", "FEF08A")), f"Unexpected fill: {first_data_fill}"

    # 4. Drive sharing helper supports anyone-with-link edit URLs & IDs
    mock_drive = MagicMock()
    mock_drive.permissions.return_value.create.return_value.execute.return_value = {"id": "perm-1", "type": "anyone", "role": "writer"}
    mock_drive.files.return_value.get.return_value.execute.return_value = {
        "id": "sheet123",
        "name": "BCS 501 Shortage",
        "mimeType": "application/vnd.google-apps.spreadsheet",
        "webViewLink": "https://docs.google.com/spreadsheets/d/sheet123/edit",
    }
    shared = share_drive_file(None, "https://docs.google.com/spreadsheets/d/sheet123/edit", role="edit", drive_service=mock_drive)
    assert shared["status"] == "SHARED"
    assert shared["role"] == "writer"
    assert shared["share_type"] == "anyone"
    assert shared["access_summary"] == "Anyone with the link can edit"

    # 5. Google Sheet exporter creates sheet, applies yellow batchUpdate styling, and shares if requested
    mock_sheets = MagicMock()
    mock_sheets.spreadsheets.return_value.create.return_value.execute.return_value = {
        "spreadsheetId": "gsheet-abc",
        "sheets": [
            {"properties": {"title": "Shortage_List", "sheetId": 0}},
            {"properties": {"title": "Course_Roster", "sheetId": 1}},
        ],
    }
    mock_sheets.spreadsheets.return_value.values.return_value.batchUpdate.return_value.execute.return_value = {}
    mock_sheets.spreadsheets.return_value.batchUpdate.return_value.execute.return_value = {}

    def _fake_build(service_name, version, credentials=None):
        return mock_sheets if service_name == "sheets" else mock_drive

    exporter = HistoricalSheetsExporter(creds=MagicMock())
    with patch("app.services.hermes.google.historical_sheets_exporter.build", side_effect=_fake_build), \
         patch("app.services.hermes.google.drive_sharing.build", side_effect=_fake_build):
        gs_res = exporter.export_course_shortage_sheet(
            course_code="BCS 501",
            highlight_shortage=True,
            share_anyone_role="writer",
        )
    assert gs_res["status"] == "SUCCESS"
    assert gs_res["shortage_count"] > 0
    assert gs_res["sharing"]["access_summary"] == "Anyone with the link can edit"
    style_call = mock_sheets.spreadsheets.return_value.batchUpdate.call_args.kwargs["body"]["requests"]
    assert any("repeatCell" in req for req in style_call)

    # 6. Fallback XLSX route preserves BCS 501 rows > 0 when Sheets fails
    with patch("app.services.hermes.google.historical_sheets_exporter.HistoricalSheetsExporter.export_course_shortage_sheet", side_effect=RuntimeError("mock offline")):
        fb = do_export_attendance_google_sheet(course_code="BCS 501", report_type="shortage_list")
    assert fb["status"] == "LOCAL_XLSX_FALLBACK"
    assert fb["rows_exported"] > 0


def test_operator_identity_and_clean_subject_counts():
    """Verifies legacy 21CS53/1MS* exclusion, accurate conducted_classes (<200 vs 3072), and JWT email decode."""
    import base64
    from app.services.hermes.mcp_server import do_get_subject_absence_analysis
    from app.services.hermes_local_bridge import _extract_email_from_jwt

    # 1. Decode operator Gmail safely from JWT payload
    hdr = base64.urlsafe_b64encode(b'{"alg":"HS256"}').decode().rstrip("=")
    pld = base64.urlsafe_b64encode(b'{"email":"demo-faculty@example.edu"}').decode().rstrip("=")
    assert _extract_email_from_jwt(f"{hdr}.{pld}.sig") == "demo-faculty@example.edu"

    # 2. Subject summary excludes legacy 21CS53 and reports conducted_classes (not 3072 total scans)
    subj = do_get_subject_absence_analysis("2026-09-01", "2026-12-06")
    codes = {s["subject_code"] for s in subj.get("subjects", [])}
    assert "21CS53" not in codes
    for s in subj.get("subjects", []):
        assert 0 < s.get("conducted_classes", 0) < 200, f"Invalid conducted_classes for {s}"


def test_usn_range_expansion_and_subject_alias_isolation():
    """Verifies short numeric USN ranges + 4mn23 prefix resolution and BCS503/BCS 508 alias boundaries."""
    from app.services.hermes.attendance_query_service import resolve_subject_terms
    from app.services.hermes.mcp_server import _expand_target_usns_for_agent, _resolve_student_identifier

    resolved = _resolve_student_identifier("4mn23")
    assert resolved["student_id"] == "4MN23CI042"

    usns, meta = _expand_target_usns_for_agent(student_usns="usn 1 to 30 and that 4mn23 one")
    assert "4MN23CI042" in usns
    assert "4MN24CI001" in usns
    assert "4MN24CI030" in usns
    assert len(usns) == 30
    assert meta["unresolved_tokens"] == []

    bcs503_terms = resolve_subject_terms("BCS503")
    assert "BCS503" in bcs503_terms
    assert "BCS 503" not in bcs503_terms  # avoids ilike '%BCS 503%' leaking BCS 503-CN

    bcs508_spaced = resolve_subject_terms("BCS 508")
    assert "BCS508" in bcs508_spaced


def test_scoped_client_dynamic_jwt_and_storage_headers(monkeypatch: pytest.MonkeyPatch):
    """Ensures caller JWT propagates to ClientOptions (for Storage RLS) and refreshes dynamically on AttendanceQueryEngine."""
    from app.services.hermes import attendance_query_service as aqs

    captured: list[dict] = []

    class _FakePostgrest:
        def __init__(self):
            self.tokens: list[str] = []

        def auth(self, tok: str) -> None:
            self.tokens.append(tok)

    class _FakeSupabaseClient:
        def __init__(self):
            self.postgrest = _FakePostgrest()

    def _fake_create_client(url, key, options=None):
        hdrs = getattr(options, "headers", None) if options is not None else None
        client = _FakeSupabaseClient()
        captured.append({"url": url, "key": key, "headers": hdrs, "client": client})
        return client

    monkeypatch.setattr(aqs, "create_client", _fake_create_client)

    ctx_seq = iter([
        {"supabase_jwt": "", "role": "FACULTY"},
        {"supabase_jwt": "eyJ.test.jwt123", "role": "FACULTY"},
    ])
    monkeypatch.setattr(aqs, "_load_caller_session_context", lambda: next(ctx_seq))

    engine = aqs.AttendanceQueryEngine()
    anon_client = engine.get_client()
    assert captured[-1]["headers"] is None
    assert anon_client is captured[-1]["client"]

    authed_client = engine.get_client()
    assert captured[-1]["headers"] == {"Authorization": "Bearer eyJ.test.jwt123"}
    assert authed_client is captured[-1]["client"]
    assert authed_client.postgrest.tokens == ["eyJ.test.jwt123"]


def test_daily_digest_uses_live_unified_sessions_when_sqlite_lacks_date(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Live dates >= 2026-12-01 with zero SQLite simulated rows must read v_sessions_unified rather than failing or using hardcoded templates."""
    import sqlite3
    from app.services.hermes import mcp_server as mcp

    empty_db = tmp_path / "empty_ops.db"
    with sqlite3.connect(empty_db) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS attendance_records (record_id TEXT PRIMARY KEY)")

    fake_session = {
        "session_id": "74bada13-2a02-450d-90b2-8b8786c6ea2e",
        "session_date": "2026-12-02",
        "start_time": "08:30:00",
        "end_time": "09:30:00",
        "subject_code": "BAI515A",
        "subject_name": "Unix System Programming",
        "faculty_name": "Mamatha N B",
        "section_name": "5A",
        "session_status": "COMPLETED",
        "record_origin": "LIVE_ATTENDANCE",
    }

    class _FakeExec:
        def __init__(self, data):
            self.data = data

        def execute(self):
            return self

        def select(self, *_a, **_kw):
            return self

        def eq(self, *_a, **_kw):
            return self

        def order(self, *_a, **_kw):
            return self

    class _FakeOp:
        def __init__(self):
            self.client = self

        def sync_live_sessions(self, _d: str) -> None:
            return None

        def table(self, name: str):
            assert name == "v_sessions_unified"
            return _FakeExec([fake_session])

    class _FakeEngine:
        def execute_query(self, **_kwargs):
            return {
                "is_offline_cache": False,
                "individual_records": [
                    {
                        "session_id": fake_session["session_id"],
                        "student_usn": "4MN24CI014",
                        "student_name": "Gowrav M.",
                        "normalized_status": "PRESENT",
                        "status": "PRESENT",
                    }
                ],
                "session_breakdown": [
                    {
                        "session_id": fake_session["session_id"],
                        "start_time": "08:30:00",
                        "subject_code": "BAI515A",
                        "subject_name": "Unix System Programming",
                        "present_count": 1,
                        "absent_count": 0,
                        "total_enrolled": 1,
                        "compliance_pct": 100.0,
                        "absent_students": [],
                    }
                ],
            }

    monkeypatch.setattr(mcp, "get_operational_client", lambda **_kw: _FakeOp())
    monkeypatch.setattr(mcp, "AttendanceQueryEngine", lambda **_kw: _FakeEngine())

    digest = mcp.do_get_daily_attendance_digest("2026-12-02", db_path=empty_db)
    assert len(digest["timetable_periods"]) == 1
    assert digest["timetable_periods"][0]["subject_code"] == "BAI515A"
    assert digest["timetable_periods"][0]["present_count"] == 1


def test_checkin_time_normalization_and_existing_present_timing_update(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Retroactive/time-travel timing requests like 'am' or '08:30 AM' resolve existing PRESENT rows and pass checkin_time."""
    from app.services.hermes import mcp_server as mcp

    assert mcp._normalize_checkin_time_arg("am", "08:30:00") == "08:30:00"
    assert mcp._normalize_checkin_time_arg("8:35 AM", "08:30:00") == "08:35:00"
    assert mcp._normalize_checkin_time_arg("01:45 pm", "13:45:00") == "13:45:00"

    recorded_calls: list[dict] = []

    class _QueryStub:
        def __init__(self, rows):
            self._rows = rows

        def select(self, *_a, **_kw):
            return self

        def eq(self, *_a, **_kw):
            return self

        def in_(self, *_a, **_kw):
            return self

        def order(self, *_a, **_kw):
            return self

        def execute(self):
            class _R:
                def __init__(self, data):
                    self.data = data

            return _R(self._rows)

    class _FakeOp:
        def __init__(self):
            self.caller_role = "FACULTY"
            self.client = self

        def sync_live_sessions(self, _d: str) -> None:
            return None

        def table(self, name: str):
            if name == "v_sessions_unified":
                return _QueryStub([
                    {
                        "session_id": "74bada13-2a02-450d-90b2-8b8786c6ea2e",
                        "session_date": "2026-12-02",
                        "start_time": "08:30:00",
                        "subject_code": "BAI515A",
                        "subject_name": "Unix System Programming",
                    }
                ])
            if name == "v_attendance_unified":
                return _QueryStub([
                    {"student_usn": "4MN23CI042", "normalized_status": "PRESENT"},
                    {"student_usn": "4MN24CI001", "normalized_status": "PRESENT"},
                ])
            raise AssertionError(f"Unexpected table {name}")

        def agent_mark_attendance(self, **kwargs):
            recorded_calls.append(kwargs)
            return {
                "success": True,
                "session_id": kwargs.get("session_id"),
                "marked_count": len(kwargs.get("student_usns", [])),
                "check_in_time_ist": "08:30 AM",
            }

    monkeypatch.setattr(mcp, "get_operational_client", lambda **_kw: _FakeOp())

    res = mcp.do_mark_attendance_direct(
        course_code="BAI515A",
        target_date="2026-12-02",
        period="1",
        checkin_time="am",
        db_path=tmp_path / "dummy.db",
    )
    assert res["success"] is True
    assert len(recorded_calls) == 1
    assert recorded_calls[0]["student_usns"] == ["4MN23CI042", "4MN24CI001"]
    assert recorded_calls[0]["checkin_time"] == "08:30:00"


