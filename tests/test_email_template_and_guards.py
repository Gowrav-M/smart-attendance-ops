from pathlib import Path

import pytest

from app.services.hermes.google.email_template import (
    FACULTY_PORTAL_URL,
    PORTAL_URL,
    build_intelly_email_html,
    is_executive_or_staff_email,
)
from app.services.hermes.google.gmail_notifier import StudentGmailNotifier
from app.services.hermes.mcp_server import do_gmail_create_draft


def test_executive_eod_email_uses_faculty_template_and_no_student_usn_greeting():
    subject = "Executive EOD Summary - Dec 6, 2026"
    body = (
        "Executive EOD Summary — Sunday, December 6, 2026\n\n"
        "Daily attendance digest: 0 classes conducted today.\n"
        "1st IA shortage: 7 students are below 75% in at least one subject. "
        "All 7 individual shortage alerts have been staged as approval-required drafts; none were sent."
    )
    assert is_executive_or_staff_email(subject=subject, body=body, sender_name="HOD & EOD Digest")

    _, html_doc = build_intelly_email_html(
        subject=subject,
        body=body,
        student_name="GOWRAV M",
        student_usn="4MN24CI014",
        sender_name="HOD & EOD Digest — CSE (AI & ML), MITT",
    )

    assert "Dear HOD &amp; Faculty Coordinator," in html_doc
    assert "4MN24CI014" not in html_doc
    assert FACULTY_PORTAL_URL in html_doc
    assert "Open Live Faculty Portal" in html_doc
    assert PORTAL_URL not in html_doc
    assert ">1st IA<" not in html_doc


def test_individual_student_shortage_notice_keeps_student_branding():
    subject = "Official Academic Notice: 1st IA Attendance Alert"
    body = (
        "Dear GOWRAV M,\n\n"
        "Your current attendance stands at 72.0% across 50 sessions during 1st IA. "
        "Please meet the Class Coordinator immediately."
    )
    assert not is_executive_or_staff_email(subject=subject, body=body, portal_role="STUDENT")

    _, html_doc = build_intelly_email_html(
        subject=subject,
        body=body,
        student_name="GOWRAV M",
        student_usn="4MN24CI014",
        portal_role="STUDENT",
    )

    assert "Dear GOWRAV M" in html_doc
    assert "(4MN24CI014)" in html_doc
    assert PORTAL_URL in html_doc
    assert "Open Live Student Portal" in html_doc
    assert "1st IA" in html_doc


def test_do_gmail_create_draft_does_not_stamp_student_usn_on_eod_digest(tmp_path: Path):
    db_path = tmp_path / "test_attendance.db"
    res = do_gmail_create_draft(
        recipient="student014@example.edu",
        subject="Executive EOD Summary - Dec 6, 2026",
        body="Daily attendance digest: 1 recorded session. 7 students are below 75%. Staged as approval-required drafts.",
        sender_faculty_id="HOD & EOD Digest",
        role="ADMIN",
        db_path=db_path,
    )
    assert res["status"] == "DRAFT_CREATED"
    assert res["student_usn"] == "SYSTEM"
    assert res["student_name"] == "HOD & Faculty Coordinator"


def test_live_recipient_guard_restricts_live_send_to_gowrav_m(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("HERMES_LIVE_EMAIL_ALLOWLIST", raising=False)
    db_path = tmp_path / "test_guard.db"
    notifier = StudentGmailNotifier(db_path=db_path, audit_log_path=tmp_path / "audit.json")

    draft_other = notifier.prepare_notification_draft(
        student_usn="4MN24CI001",
        student_name="ABHISHEK B C",
        subject="1st IA Attendance Alert",
        body_content="Please review your attendance.",
        recipient_override="student02@example.edu",
    )

    # Dry-run continues to work cleanly for test/verification flows
    dry = notifier.approve_and_send_notification(
        draft_id=draft_other["draft_id"],
        approver_user_id="admin",
        approver_name="HOD",
        dry_run=True,
        approver_role="ADMIN",
    )
    assert dry["status"] == "SIMULATED_SUCCESS"

    # Real live dispatch to any student other than Gowrav M must be blocked
    draft_other_live = notifier.prepare_notification_draft(
        student_usn="4MN24CI002",
        student_name="ADARSH C",
        subject="1st IA Attendance Alert",
        body_content="Please review your attendance.",
        recipient_override="student03@example.edu",
    )
    with pytest.raises(PermissionError, match="LIVE RECIPIENT GUARD"):
        notifier.approve_and_send_notification(
            draft_id=draft_other_live["draft_id"],
            approver_user_id="admin",
            approver_name="HOD",
            dry_run=False,
            approver_role="ADMIN",
        )


def test_expired_jwt_is_discarded_cleanly():
    import base64
    import json
    from app.services.hermes.attendance_query_service import _is_jwt_expired, _sanitize_token

    header = base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}').decode().rstrip("=")
    expired_payload = base64.urlsafe_b64encode(json.dumps({"exp": 1700000000, "role": "authenticated"}).encode()).decode().rstrip("=")
    future_payload = base64.urlsafe_b64encode(json.dumps({"exp": 2200000000, "role": "authenticated"}).encode()).decode().rstrip("=")

    expired_jwt = f"{header}.{expired_payload}.sig"
    valid_jwt = f"{header}.{future_payload}.sig"

    assert _is_jwt_expired(expired_jwt) is True
    assert _sanitize_token(expired_jwt) is None
    assert _is_jwt_expired(valid_jwt) is False
    assert _sanitize_token(f"Bearer {valid_jwt}") == valid_jwt


def test_student_rbac_blocks_other_student_and_cohort_queries(tmp_path: Path, monkeypatch):
    from app.services.hermes.mcp_server import (
        do_get_course_attendance_analysis,
        do_get_student_attendance_timeline,
    )

    monkeypatch.setenv("HERMES_CALLER_ROLE", "STUDENT")
    monkeypatch.setenv("HERMES_CALLER_EMAIL", "student014@example.edu")
    monkeypatch.delenv("HERMES_CALLER_SUPABASE_JWT", raising=False)

    blocked_other = do_get_student_attendance_timeline("4MN24CI001", db_path=tmp_path / "empty.db")
    assert blocked_other["status"] == "FORBIDDEN"
    assert "4MN24CI014" in blocked_other["error"]

    blocked_cohort = do_get_course_attendance_analysis("BCS 501", db_path=tmp_path / "empty.db")
    assert blocked_cohort["status"] == "FORBIDDEN"


def test_build_hermes_chat_cmd_uses_stream_json():
    from app.services.hermes_local_bridge import _build_hermes_chat_cmd

    cmd = _build_hermes_chat_cmd("Hello", Path("."), role="STUDENT")
    assert "--format" in cmd
    assert "stream-json" in cmd
    assert "-t" not in cmd


def test_do_gmail_send_returns_structured_guard_reason(tmp_path: Path, monkeypatch):
    from app.services.hermes.mcp_server import do_gmail_create_draft, do_gmail_send_approved_message

    monkeypatch.delenv("HERMES_LIVE_EMAIL_ALLOWLIST", raising=False)
    db_path = tmp_path / "test_guard_msg.db"
    created = do_gmail_create_draft(
        recipient="student022@example.edu",
        subject="Attendance Status Update - 4MN24CI022",
        body="Attendance check.",
        student_id="4MN24CI022",
        role="ADMIN",
        db_path=db_path,
    )
    res = do_gmail_send_approved_message(
        draft_id=created["draft_id"],
        approver_user_id="admin",
        approver_name="Admin",
        role="ADMIN",
        dry_run=False,
        db_path=db_path,
    )
    assert res["status"] == "BLOCKED"
    assert res["reason"] == "LIVE_RECIPIENT_GUARD"
    assert "student014@example.edu" in res["error"]


def test_sheets_exporter_flexible_colors_and_cell_only_scope():
    from app.services.hermes.google.historical_sheets_exporter import (
        _build_ia_matrix_payload,
        parse_a1_grid_range,
        parse_google_color,
    )

    red = parse_google_color("red", {"red": 1.0, "green": 1.0, "blue": 0.0})
    assert red["red"] > 0.9 and red["green"] < 0.85
    hex_col = parse_google_color("#10B981", {})
    assert round(hex_col["green"], 2) == 0.73

    grid = parse_a1_grid_range(0, "Complete_Roster!C2:H65")
    assert grid == {
        "sheetId": 0,
        "startColumnIndex": 2,
        "startRowIndex": 1,
        "endColumnIndex": 8,
        "endRowIndex": 65,
    }

    fake_ia = {
        "total_students": 1,
        "total_classes_conducted": 50,
        "unique_students_in_critical_shortage": 1,
        "unique_students_in_any_shortage": 1,
        "subject_summaries": [
            {
                "subject_code": "BCS 501",
                "original_subject_code": "BCS 501",
                "subject_name": "SE",
                "classes_conducted": 20,
                "average_attendance_percentage": 70.0,
                "critical_shortage_count": 1,
                "warning_shortage_count": 0,
                "total_shortage_count": 1,
                "critical_shortage_students": [
                    {"usn": "4MN24CI004", "name": "Student 05", "attended": 12, "conducted": 20, "percentage": 60.0}
                ],
                "warning_shortage_students": [],
            }
        ],
        "student_summaries": [
            {
                "usn": "4MN24CI004",
                "name": "Student 05",
                "subjects": {"BCS 501": {"attended": 12, "conducted": 20, "percentage": 60.0}},
                "total_conducted": 20,
                "total_attended": 12,
                "overall_percentage": 60.0,
                "has_critical_shortage": True,
                "has_warning_shortage": False,
            }
        ],
    }

    _, _, _, _, y_rows, y_cells, _ = _build_ia_matrix_payload(
        fake_ia,
        institution="MIT",
        department="CSE (AI & ML)",
        assessment_period="1st IA",
        highlight_shortage=True,
        highlight_scope="cells",
    )
    assert y_rows == {}
    assert len(y_cells) >= 2


def test_format_sheet_and_batch_update_respect_student_rbac(monkeypatch):
    from app.services.hermes.mcp_server import do_format_google_sheet, do_google_workspace_batch_update

    monkeypatch.setenv("HERMES_CALLER_ROLE", "STUDENT")
    monkeypatch.setenv("HERMES_CALLER_EMAIL", "student014@example.edu")
    assert do_format_google_sheet("fake-id", background_color="red")["status"] == "FORBIDDEN"
    assert do_google_workspace_batch_update("sheets", "fake-id", [])["status"] == "FORBIDDEN"


def test_unlocked_workspace_and_pdf_tools_respect_rbac_and_attachments(tmp_path: Path, monkeypatch):
    from unittest.mock import MagicMock
    from app.services.hermes.google.drive_sharing import manage_drive_file
    from app.services.hermes.google.gmail_notifier import StudentGmailNotifier
    from app.services.hermes.mcp_server import (
        _color_dict_to_hex,
        do_create_google_doc,
        do_edit_google_form,
        do_export_attendance_document,
        do_manage_calendar_event,
        do_manage_gmail_message,
        do_manage_google_drive,
        do_read_google_workspace_file,
    )

    assert _color_dict_to_hex("red", "#FEF08A") == "#FECACA"
    assert _color_dict_to_hex("#EF4444", "#FEF08A") == "#EF4444"

    # Student RBAC blocks all newly unlocked Drive/Docs/Calendar/Forms/Gmail management tools
    monkeypatch.setenv("HERMES_CALLER_ROLE", "STUDENT")
    monkeypatch.setenv("HERMES_CALLER_EMAIL", "student014@example.edu")
    assert do_manage_google_drive("list")["status"] == "FORBIDDEN"
    assert do_read_google_workspace_file("docs", "doc-1")["status"] == "FORBIDDEN"
    assert do_create_google_doc("Title", "Body")["status"] == "FORBIDDEN"
    assert do_manage_calendar_event("list")["status"] == "FORBIDDEN"
    assert do_edit_google_form("form-1", question_title="Reason")["status"] == "FORBIDDEN"
    assert do_manage_gmail_message("msg-1", "mark_read")["status"] == "FORBIDDEN"

    # Faculty PDF export with custom colors and cell-only scope works cleanly
    monkeypatch.setenv("HERMES_CALLER_ROLE", "FACULTY")
    monkeypatch.setenv("HERMES_CALLER_EMAIL", "demo-faculty@example.edu")
    pdf_out = do_export_attendance_document(
        report_type="course_report",
        output_format="pdf",
        course_code="BCS 501",
        highlight_scope="cells",
        warning_color="red",
        critical_color="dark_red",
    )
    assert pdf_out["status"] == "SUCCESS"
    assert Path(pdf_out["file_path"]).exists()

    # Drive manager mock sanity check
    mock_drive = MagicMock()
    mock_drive.files.return_value.list.return_value.execute.return_value = {
        "files": [{"id": "f1", "name": "Sheet1", "mimeType": "application/vnd.google-apps.spreadsheet", "webViewLink": "https://example.com"}]
    }
    drive_res = manage_drive_file(None, action="search", query="Sheet1", drive_service=mock_drive)
    assert drive_res["status"] == "SUCCESS" and drive_res["count"] == 1

    # Gmail attachment & CC/thread_id persistence + owner guard across CC/BCC
    db_path = tmp_path / "gmail_att.db"
    notifier = StudentGmailNotifier(db_path=db_path, audit_log_path=tmp_path / "audit.json")
    att_file = tmp_path / "sample.pdf"
    att_file.write_bytes(b"%PDF-1.4\n%%EOF")
    d = notifier.prepare_notification_draft(
        student_usn="SYSTEM",
        student_name="HOD & Faculty Coordinator",
        subject="Attached Report",
        body_content="See attached PDF.",
        recipient_override="student014@example.edu",
        cc="student03@example.edu",
        attachments=[str(att_file)],
        thread_id="thr-123",
    )
    import pytest
    with pytest.raises(PermissionError, match="LIVE RECIPIENT GUARD"):
        notifier.approve_and_send_notification(
            draft_id=d["draft_id"],
            approver_user_id="admin",
            approver_name="Admin",
            dry_run=False,
            approver_role="ADMIN",
        )


def test_per_faculty_google_credentials_resolution_and_isolation(tmp_path, monkeypatch):
    import json
    from app.services.hermes.google import oauth_creds

    central_token = tmp_path / "google_token.json"
    central_token.write_text(
        json.dumps(
            {
                "token": "central-access-tok",
                "refresh_token": "central-refresh-tok",
                "token_uri": "https://oauth2.googleapis.com/token",
                "client_id": "central-cid",
                "client_secret": "central-csec",
                "scopes": ["https://www.googleapis.com/auth/drive"],
            }
        ),
        encoding="utf-8",
    )
    session_file = tmp_path / ".caller_session.json"
    monkeypatch.setattr(oauth_creds, "CALLER_SESSION_PATH", session_file)
    monkeypatch.setattr(oauth_creds, "DEFAULT_GOOGLE_TOKEN_PATH", central_token)

    # 1. Explicit HERMES_CALLER_GOOGLE_TOKEN takes highest precedence
    monkeypatch.setenv("HERMES_CALLER_EMAIL", "faculty-alt@example.edu")
    monkeypatch.setenv("HERMES_CALLER_GOOGLE_TOKEN", "faculty-session-tok-123")
    creds = oauth_creds.load_google_credentials_for_caller(central_token)
    assert creds is not None and creds.token == "faculty-session-tok-123"

    # 2. Supabase faculty_google_tokens override works when live token isn't in env
    monkeypatch.delenv("HERMES_CALLER_GOOGLE_TOKEN", raising=False)
    monkeypatch.setattr(
        oauth_creds,
        "_fetch_faculty_token_from_supabase",
        lambda email: {"access_token": f"supa-tok-for-{email}", "scopes": ["https://www.googleapis.com/auth/gmail.send"]},
    )
    creds2 = oauth_creds.load_google_credentials_for_caller(central_token)
    assert creds2 is not None and creds2.token == "supa-tok-for-faculty-alt@example.edu"

    # 3. Caller isolation: never inherit another faculty's token from .caller_session.json
    session_file.write_text(
        json.dumps({"email": "other.faculty@gmail.com", "google_access_token": "other-secret-tok"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(oauth_creds, "_fetch_faculty_token_from_supabase", lambda _email: None)
    creds3 = oauth_creds.load_google_credentials_for_caller(central_token)
    assert creds3 is not None and creds3.token == "central-access-tok"


def test_faculty_directory_search_and_faculty_to_faculty_email_and_share(tmp_path, monkeypatch):
    from unittest.mock import MagicMock
    from app.services.hermes.google.gmail_notifier import StudentGmailNotifier
    from app.services.hermes.mcp_server import do_get_faculty_directory, do_gmail_create_draft

    sample_faculty = [
        {
            "type": "FACULTY",
            "faculty_id": "f0000000-0000-0000-0000-000000000004",
            "employee_code": "FAC-SNK",
            "name": "Prof. Shreenidhi N Koppal",
            "designation": "Assistant Professor",
            "role": "FACULTY",
            "email": "faculty-alt@example.edu",
            "is_active": True,
            "login_enabled": True,
            "verified": True,
        }
    ]
    monkeypatch.setattr(StudentGmailNotifier, "_fetch_faculty_directory", staticmethod(lambda: sample_faculty))
    monkeypatch.setenv("HERMES_CALLER_ROLE", "FACULTY")
    monkeypatch.setenv("HERMES_CALLER_EMAIL", "demo-faculty@example.edu")

    dir_res = do_get_faculty_directory("shreenidhi")
    assert dir_res["status"] == "SUCCESS" and dir_res["count"] == 1
    assert dir_res["faculty"][0]["email"] == "faculty-alt@example.edu"

    db_path = tmp_path / "fac_mail.db"
    notifier = StudentGmailNotifier(db_path=db_path, audit_log_path=tmp_path / "audit.json")
    found = notifier.search_recipients("Prof. Shreenidhi")
    assert any(r["email"] == "faculty-alt@example.edu" for r in found)

    draft = do_gmail_create_draft(
        recipient="Prof. Shreenidhi",
        subject="Faculty Attendance Sheet Shared",
        body="Shared attendance Google Sheet access with you.",
        db_path=db_path,
    )
    assert draft["recipient"] == "faculty-alt@example.edu"

    mock_service = MagicMock()
    mock_service.users.return_value.messages.return_value.send.return_value.execute.return_value = {"id": "FAC-MSG-1"}
    monkeypatch.setattr("app.services.hermes.google.gmail_notifier.load_google_credentials", lambda: object())
    monkeypatch.setattr("app.services.hermes.google.gmail_notifier.build", lambda *a, **kw: mock_service)

    sent = notifier.approve_and_send_notification(
        draft_id=draft["draft_id"],
        approver_user_id="faculty",
        approver_name="Faculty Coordinator",
        dry_run=False,
        approver_role="FACULTY",
    )
    assert sent["status"] == "SUCCESSFULLY_SENT"
    assert sent["message_id"] == "FAC-MSG-1"


