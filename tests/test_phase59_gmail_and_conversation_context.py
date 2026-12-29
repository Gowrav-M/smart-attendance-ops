"""
Phase 5.9 End-to-End Verification Test Suite.
Tests:
1. 20 Academic Operations MCP Tools Registration including 4 Gmail Tools.
2. Verified Student Recipient Lookup (Gowrav M -> 4MN24CI014 -> student014@example.edu).
3. Continuous 5-Turn Conversation with Pronoun & Context Resolution:
   - Turn 1: "Find Gowrav M using USN 4MN24CI014."
   - Turn 2: "Show his IA1 attendance."
   - Turn 3: "Prepare an appreciation email for him."
   - Turn 4: "Change the subject to Academic Attendance Recognition."
   - Turn 5: "Now send it to his registered Gmail address."
4. Database-backed Conversation Persistence & Restoration across Reloads.
5. Role-based Isolation (Faculty vs Admin).
6. Central Google Workspace Gmail Dispatch & Duplicate Send Prevention.
"""

import json
import sqlite3
import uuid
import pytest
from pathlib import Path

from app.services.hermes.conversation_manager import ConversationManager, init_conversation_tables
from app.services.hermes.google.gmail_notifier import StudentGmailNotifier, load_google_credentials
from app.services.hermes.mcp_server import (
    do_gmail_search_recipients,
    do_gmail_create_draft,
    do_gmail_send_approved_message,
    do_gmail_get_message_status,
)
from app.services.hermes.runtime_bridge import HermesRuntimeBridge

TEST_DB = Path("data/attendance.db")


def test_01_mcp_tools_and_gmail_registration():
    """Verify that all 20 MCP tools are registered including the 4 Gmail tools."""
    bridge = HermesRuntimeBridge(db_path=TEST_DB)
    status_data = bridge.get_integrations_status()

    academic_mcp = next(
        (i for i in status_data["integrations"] if i["id"] == "academic_operations_mcp"), None
    )
    assert academic_mcp is not None
    assert academic_mcp["tools_count"] >= 20

    gmail_tools = [
        "gmail_search_recipients",
        "gmail_create_draft",
        "gmail_send_approved_message",
        "gmail_get_message_status",
    ]
    for gt in gmail_tools:
        assert gt in academic_mcp["tools"], f"Missing tool: {gt}"


def test_02_verified_student_recipient_lookup():
    """Verify canonical recipient lookup for Gowrav M (USN 4MN24CI014)."""
    notifier = StudentGmailNotifier(db_path=TEST_DB)

    # 1. Search by USN
    results = notifier.search_recipients("4MN24CI014")
    assert len(results) >= 1
    gowrav = results[0]
    assert gowrav["usn"] == "4MN24CI014"
    assert "GOWRAV" in gowrav["name"].upper()
    assert gowrav["email"] == "student014@example.edu"
    assert gowrav["avg_pct"] == 100.0

    # 2. Canonical derivation
    canonical = StudentGmailNotifier.get_student_email_from_usn("4MN24CI014")
    assert canonical == "student014@example.edu"

    # 3. Invalid USN format rejection (no guessing)
    with pytest.raises(ValueError):
        StudentGmailNotifier.get_student_email_from_usn("INVALID_USN")


def test_03_exact_5_turn_conversation_context():
    """
    Executes the exact multi-turn conversation sequence in one session:
    1. Find Gowrav M using USN 4MN24CI014.
    2. Show his IA1 attendance. (resolves 'his')
    3. Prepare an appreciation email for him. (resolves 'him')
    4. Change the subject to Academic Attendance Recognition. (resolves 'the subject')
    5. Now send it to his registered Gmail address. (resolves 'it' and 'his')
    """
    bridge = HermesRuntimeBridge(db_path=TEST_DB)
    session_id = f"test-conv-{uuid.uuid4().hex[:8]}"

    # Turn 1: Lookup Gowrav M
    t1 = bridge.execute_chat("Find Gowrav M using USN 4MN24CI014.", session_id=session_id)
    assert t1["session_id"] == session_id
    assert "4MN24CI014" in t1["message"]["content"]
    assert "student014@example.edu" in t1["message"]["content"]
    assert any(tc["tool"] == "gmail_search_recipients" for tc in t1["message"]["tool_calls"])

    # Verify active entity memory
    ctx1 = bridge.conversation_manager.get_conversation_context(session_id)
    assert ctx1["active_student_usn"] == "4MN24CI014"

    # Turn 2: Show his IA1 attendance (resolves 'his' -> 4MN24CI014)
    t2 = bridge.execute_chat("Show his IA1 attendance.", session_id=session_id)
    assert "100.0%" in t2["message"]["content"]
    assert "4MN24CI014" in t2["message"]["content"]
    assert any(tc["tool"] == "get_ia_attendance_report" for tc in t2["message"]["tool_calls"])

    # Turn 3: Prepare appreciation email for him (resolves 'him' -> 4MN24CI014)
    t3 = bridge.execute_chat("Prepare an appreciation email for him.", session_id=session_id)
    assert "DRAFT-" in t3["message"]["content"]
    assert "student014@example.edu" in t3["message"]["content"]
    assert "PENDING_APPROVAL" in t3["message"]["content"]
    assert any(c["card_type"] == "GMAIL_DRAFT_CARD" for c in t3["message"]["evidence_cards"])

    ctx3 = bridge.conversation_manager.get_conversation_context(session_id)
    active_draft_id = ctx3["active_draft_id"]
    assert active_draft_id is not None
    assert active_draft_id.startswith("DRAFT-")

    # Turn 4: Change subject (resolves 'the subject' -> active_draft_id)
    t4 = bridge.execute_chat("Change the subject to Academic Attendance Recognition.", session_id=session_id)
    assert "Academic Attendance Recognition" in t4["message"]["content"]
    draft_card = next(c for c in t4["message"]["evidence_cards"] if c["card_type"] == "GMAIL_DRAFT_CARD")
    assert draft_card["subject"] == "Academic Attendance Recognition"

    # Turn 5: Approve and send (resolves 'it' -> active_draft_id)
    t5 = bridge.execute_chat("Now send it to his registered Gmail address.", session_id=session_id)
    assert "DISPATCHED" in t5["message"]["content"].upper() or "SUCCESSFULLY_SENT" in t5["message"]["content"].upper()
    sent_card = next(c for c in t5["message"]["evidence_cards"] if c["card_type"] == "GMAIL_SENT_CARD")
    assert sent_card["recipient"] == "student014@example.edu"
    assert sent_card["sender"] == "ops@institution.example.edu"
    assert sent_card["status"] == "SUCCESSFULLY_SENT"
    assert sent_card["message_id"] is not None


def test_04_database_backed_conversation_restoration():
    """Verify that messages survive backend restart and can be fully retrieved from SQLite."""
    session_id = f"test-persist-{uuid.uuid4().hex[:8]}"
    cm1 = ConversationManager(db_path=TEST_DB)
    cm1.get_or_create_conversation(session_id, user_id="faculty-sandhya-r", role="FACULTY")
    cm1.add_message(session_id, role="user", content="Find Gowrav M.")
    cm1.add_message(session_id, role="assistant", content="Found student 4MN24CI014.")
    cm1.update_active_entities(session_id, active_student_usn="4MN24CI014")

    # Instantiate completely fresh ConversationManager instance (simulating restart)
    cm2 = ConversationManager(db_path=TEST_DB)
    messages = cm2.get_messages(session_id)
    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "Find Gowrav M."
    assert messages[1]["role"] == "assistant"

    ctx = cm2.get_conversation_context(session_id)
    assert ctx["active_student_usn"] == "4MN24CI014"


def test_05_role_based_context_isolation():
    """Verify conversations for FACULTY and ADMIN are kept strictly separated."""
    cm = ConversationManager(db_path=TEST_DB)
    f_sid = f"fac-{uuid.uuid4().hex[:6]}"
    a_sid = f"adm-{uuid.uuid4().hex[:6]}"

    cm.get_or_create_conversation(f_sid, user_id="faculty-sandhya-r", role="FACULTY")
    cm.get_or_create_conversation(a_sid, user_id="admin-hod-aiml", role="ADMIN")

    faculty_convs = cm.list_conversations(user_id="faculty-sandhya-r", role="FACULTY")
    admin_convs = cm.list_conversations(user_id="admin-hod-aiml", role="ADMIN")

    assert any(c["conversation_id"] == f_sid for c in faculty_convs)
    assert not any(c["conversation_id"] == a_sid for c in faculty_convs)

    assert any(c["conversation_id"] == a_sid for c in admin_convs)
    assert not any(c["conversation_id"] == f_sid for c in admin_convs)


def test_06_duplicate_send_prevention():
    """Verify that attempting to send an already dispatched draft is blocked."""
    notifier = StudentGmailNotifier(db_path=TEST_DB)
    draft = notifier.prepare_notification_draft(
        student_usn="4MN24CI014",
        student_name="Gowrav M",
        subject="Duplicate Check Notice",
        body_content="Test body content.",
        sender_faculty_id="faculty-sandhya-r",
    )
    draft_id = draft["draft_id"]

    # First send (simulated dry_run)
    res1 = notifier.approve_and_send_notification(
        draft_id=draft_id,
        approver_user_id="faculty-sandhya-r",
        approver_name="Prof. Sandhya R",
        dry_run=True,
    )
    assert res1["status"] == "SIMULATED_SUCCESS"

    # Second send attempt must raise ValueError
    with pytest.raises(ValueError) as exc:
        notifier.approve_and_send_notification(
            draft_id=draft_id,
            approver_user_id="faculty-sandhya-r",
            approver_name="Prof. Sandhya R",
            dry_run=True,
        )
    assert "already been dispatched" in str(exc.value)


def test_07_google_credentials_validity():
    """Verify central Google credentials can be loaded and token is valid."""
    creds = load_google_credentials()
    assert creds is not None
    assert creds.valid or creds.refresh_token is not None


def test_08_cohort_recipient_clearance_and_html_mime(monkeypatch):
    """Verify any of the 64 cohort students (e.g. 4MN24CI022) can receive faculty-approved HTML emails, while unknown external recipients still require admin clearance."""
    import base64
    from unittest.mock import MagicMock

    notifier = StudentGmailNotifier(db_path=TEST_DB)
    assert notifier._is_verified_institutional_recipient("student022@example.edu") is True
    assert notifier._is_verified_institutional_recipient("unauthorized.outsider@example.com") is False

    html_draft = notifier.prepare_notification_draft(
        student_usn="4MN24CI022",
        student_name="Student 21",
        subject="HTML Test Attendance Summary",
        body_content="<div><h1>Attendance Report</h1><p>81.4%</p></div>",
        sender_faculty_id="faculty",
    )

    mock_service = MagicMock()
    mock_service.users.return_value.messages.return_value.send.return_value.execute.return_value = {
        "id": "MOCK-HTML-MSG-022"
    }
    monkeypatch.setattr("app.services.hermes.google.gmail_notifier.load_google_credentials", lambda: object())
    monkeypatch.setattr("app.services.hermes.google.gmail_notifier.build", lambda *a, **kw: mock_service)

    try:
        res = notifier.approve_and_send_notification(
            draft_id=html_draft["draft_id"],
            approver_user_id="faculty",
            approver_name="Faculty",
            dry_run=False,
            approver_role="FACULTY",
        )
        assert res["status"] == "SUCCESSFULLY_SENT"
        assert res["recipient"] == "student022@example.edu"

        sent_body = mock_service.users.return_value.messages.return_value.send.call_args.kwargs["body"]["raw"]
        decoded_mime = base64.urlsafe_b64decode(sent_body.encode("utf-8")).decode("utf-8", errors="ignore")
        import email
        msg_obj = email.message_from_string(decoded_mime)
        html_parts = [
            p.get_payload(decode=True).decode("utf-8", errors="ignore")
            for p in msg_obj.walk()
            if p.get_content_type() == "text/html"
        ]
        assert len(html_parts) == 1
        assert "#F7F3EB" in html_parts[0]
        assert "#111113" in html_parts[0]
        assert "Open Live Student Portal" in html_parts[0]
        assert "81.4%" in html_parts[0]

        # Also verify non-attendance custom notices render in Intelly HTML without fake attendance KPIs
        general_draft = notifier.prepare_notification_draft(
            student_usn="4MN24CI022",
            student_name="Student 21",
            subject="Mini Project Review Schedule",
            body_content="Please bring your team's signed SRS document to CS-502 at 10:30 AM tomorrow.",
            sender_faculty_id="faculty",
        )
        res_general = notifier.approve_and_send_notification(
            draft_id=general_draft["draft_id"],
            approver_user_id="faculty",
            approver_name="Faculty",
            dry_run=False,
            approver_role="FACULTY",
        )
        assert res_general["status"] == "SUCCESSFULLY_SENT"
        sent_gen_raw = mock_service.users.return_value.messages.return_value.send.call_args.kwargs["body"]["raw"]
        decoded_gen = base64.urlsafe_b64decode(sent_gen_raw.encode("utf-8")).decode("utf-8", errors="ignore")
        gen_html = [
            p.get_payload(decode=True).decode("utf-8", errors="ignore")
            for p in email.message_from_string(decoded_gen).walk()
            if p.get_content_type() == "text/html"
        ][0]
        assert "Mini Project" in gen_html
        assert "signed SRS document to CS-502" in gen_html
        assert "Overall Attendance" not in gen_html

        outsider_draft = notifier.prepare_notification_draft(
            student_usn="4MN24CI022",
            student_name="External",
            subject="Blocked External Test",
            body_content="Plain body",
            sender_faculty_id="faculty",
            recipient_override="unauthorized.outsider@example.com",
        )
        with pytest.raises(PermissionError):
            notifier.approve_and_send_notification(
                draft_id=outsider_draft["draft_id"],
                approver_user_id="faculty",
                approver_name="Faculty",
                dry_run=False,
                approver_role="FACULTY",
            )
    finally:
        with sqlite3.connect(TEST_DB) as conn:
            conn.execute("DELETE FROM gmail_drafts WHERE draft_id = ?", (html_draft["draft_id"],))
            conn.execute("DELETE FROM gmail_drafts WHERE subject IN ('Blocked External Test', 'Mini Project Review Schedule')")
            conn.commit()


def test_09_kiosk_sync_watchdog_healthy_and_degraded_alert(monkeypatch, tmp_path):
    """Verify Kiosk & Sync Watchdog reports healthy telemetry and sends Intelly HTML alert when degraded."""
    import base64
    import email
    from unittest.mock import MagicMock
    from app.services.hermes.watchdog_service import run_kiosk_sync_watchdog

    outbox_db = tmp_path / "edge_outbox.db"
    with sqlite3.connect(outbox_db) as conn:
        conn.execute(
            """
            CREATE TABLE edge_outbox (
                client_event_id TEXT PRIMARY KEY,
                device_hardware_uuid TEXT,
                session_id TEXT,
                payload_type TEXT,
                payload_json TEXT,
                source_timestamp_utc TEXT,
                created_at_utc TEXT,
                is_synced INTEGER,
                sync_status TEXT,
                idempotency_key TEXT,
                dispute_reason TEXT,
                synced_at_utc TEXT,
                server_ack_id TEXT,
                retry_count INTEGER,
                last_error TEXT,
                next_retry_at_utc TEXT
            )
            """
        )
        conn.commit()

    monkeypatch.setattr(
        "app.services.hermes.watchdog_service._probe_http",
        lambda url, timeout_s=3.0: {"reachable": True, "status_code": 200, "url": url},
    )
    monkeypatch.setattr(
        "app.services.hermes.watchdog_service._inspect_supabase_devices",
        lambda mid_session_drop_minutes=120: {
            "connected": True,
            "devices_count": 1,
            "devices": [{"hardware_uuid": "CS-502-KIOSK", "status": "ACTIVE", "heartbeat_age_minutes": 1.0}],
            "dropped_devices": [],
        },
    )
    healthy = run_kiosk_sync_watchdog(send_alert_if_degraded=True, db_path=TEST_DB, outbox_path=outbox_db)
    assert healthy["overall_status"] == "HEALTHY"
    assert healthy["alert_dispatched"] is None

    # Now simulate Edge Gateway offline + failed outbox row
    with sqlite3.connect(outbox_db) as conn:
        conn.execute(
            "INSERT INTO edge_outbox (client_event_id, is_synced, sync_status, retry_count, last_error) VALUES (?, 0, 'FAILED', 3, 'Timeout')",
            ("evt-watchdog-1",),
        )
        conn.commit()

    monkeypatch.setattr(
        "app.services.hermes.watchdog_service._probe_http",
        lambda url, timeout_s=3.0: {"reachable": "8000" not in url, "status_code": 200 if "8000" not in url else None, "url": url},
    )
    mock_service = MagicMock()
    mock_service.users.return_value.messages.return_value.send.return_value.execute.return_value = {
        "id": "MOCK-WATCHDOG-ALERT-01"
    }
    monkeypatch.setattr("app.services.hermes.google.gmail_notifier.load_google_credentials", lambda: object())
    monkeypatch.setattr("app.services.hermes.google.gmail_notifier.build", lambda *a, **kw: mock_service)

    try:
        degraded = run_kiosk_sync_watchdog(
            send_alert_if_degraded=True,
            alert_recipient="ops@institution.example.edu",
            db_path=TEST_DB,
            outbox_path=outbox_db,
        )
        assert degraded["overall_status"] == "DEGRADED"
        assert degraded["alert_dispatched"]["status"] == "SUCCESSFULLY_SENT"
        assert degraded["alert_dispatched"]["recipient"] == "ops@institution.example.edu"

        raw_msg = mock_service.users.return_value.messages.return_value.send.call_args.kwargs["body"]["raw"]
        decoded = base64.urlsafe_b64decode(raw_msg.encode("utf-8")).decode("utf-8", errors="ignore")
        html_part = [
            p.get_payload(decode=True).decode("utf-8", errors="ignore")
            for p in email.message_from_string(decoded).walk()
            if p.get_content_type() == "text/html"
        ][0]
        assert "Edge Gateway (:8000) unreachable" in html_part
        assert "(SYSTEM)" not in html_part
    finally:
        with sqlite3.connect(TEST_DB) as conn:
            conn.execute("DELETE FROM gmail_drafts WHERE sender_faculty_id = 'system-watchdog'")
            conn.commit()
