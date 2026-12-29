"""
Unit and integration tests for Hermes Gmail Inbox Search and Student Email Reading capabilities.
Validates:
1. Inbox search retrieval and student identity resolution.
2. Intent classification (e.g. LEAVE_OR_HOLIDAY_REQUEST, ATTENDANCE_INQUIRY).
3. Runtime bridge chat handling and evidence card emission.
4. Strict safety safeguard: read-only inspection never sends unauthorized emails.
"""

from unittest.mock import MagicMock, patch
import pytest

from app.services.hermes.google.gmail_notifier import StudentGmailNotifier
from app.services.hermes.mcp_server import do_gmail_search_inbox, do_gmail_read_message
from app.services.hermes.runtime_bridge import HermesRuntimeBridge


def test_gmail_inbox_search_mocked():
    """Validates that search_inbox extracts student metadata and categorizes holiday request."""
    notifier = StudentGmailNotifier()

    mock_msg_payload = {
        "id": "mock-msg-101",
        "threadId": "mock-th-101",
        "snippet": "I need holidya for next monday 23 nov 2026 due to fever,so j need permession",
        "payload": {
            "mimeType": "text/plain",
            "headers": [
                {"name": "From", "value": "GOWRAV M <student014@example.edu>"},
                {"name": "To", "value": "ops@institution.example.edu"},
                {"name": "Subject", "value": "Re: Attendance confirmation for November 21, 2026"},
                {"name": "Date", "value": "Sat, 21 Nov 2026 21:55:42 +0530"},
            ],
            "body": {
                "data": "SSBuZWVkIGhvbGlkeWEgZm9yIG5leHQgbW9uZGF5IDIzIG5vdiAyMDI2IGR1ZSB0byBmZXZlcixzbyBqIG5lZWQgcGVybWVzc2lvbg=="
            },
        },
    }

    mock_service = MagicMock()
    mock_service.users().messages().list().execute.return_value = {
        "messages": [{"id": "mock-msg-101"}]
    }
    mock_service.users().messages().get().execute.return_value = mock_msg_payload

    with patch("app.services.hermes.google.gmail_notifier.build", return_value=mock_service), \
         patch("app.services.hermes.google.gmail_notifier.load_google_credentials", return_value=MagicMock()):
        results = notifier.search_inbox(query="holiday leave fever", max_results=5)
        assert len(results) == 1
        res = results[0]
        assert res["message_id"] == "mock-msg-101"
        assert res["sender_email"] == "student014@example.edu"
        assert res["category"] == "LEAVE_OR_HOLIDAY_REQUEST"
        assert "fever" in res["body"].lower()


def test_do_gmail_search_inbox_mcp():
    """Validates the MCP server handler do_gmail_search_inbox."""
    with patch.object(StudentGmailNotifier, "search_inbox", return_value=[{
        "status": "DELIVERED_ON_GOOGLE_SERVERS",
        "message_id": "test-mid-1",
        "subject": "Medical Leave Request",
        "category": "LEAVE_OR_HOLIDAY_REQUEST",
        "student_name": "Gowrav M",
        "student_usn": "4MN24CI014",
    }]):
        res = do_gmail_search_inbox(query="leave")
        assert res["status"] == "SUCCESS"
        assert res["count"] == 1
        assert res["messages"][0]["student_usn"] == "4MN24CI014"


def test_runtime_bridge_executes_chat_for_student_mail_query():
    """Validates that runtime bridge correctly resolves 'Check whether someone as sent a mail from the student'."""
    bridge = HermesRuntimeBridge()

    mock_email = {
        "status": "DELIVERED_ON_GOOGLE_SERVERS",
        "message_id": "1a1feedbf89a1285",
        "subject": "Re: Attendance confirmation for November 21, 2026",
        "sender_email": "student014@example.edu",
        "sender_name": "Gowrav M",
        "student_usn": "4MN24CI014",
        "student_name": "GOWRAV M",
        "student_verified": True,
        "date": "Sat, 21 Nov 2026 21:55:42 +0530",
        "snippet": "I need holidya for next monday 23 nov 2026 due to fever,so j need permession",
        "body": "I need holidya for next monday 23 nov 2026 due to fever,so j need permession",
        "category": "LEAVE_OR_HOLIDAY_REQUEST",
        "intent_summary": "Student requesting leave or holiday authorization due to medical or personal reasons.",
    }

    with patch.object(StudentGmailNotifier, "search_inbox", return_value=[mock_email]):
        res = bridge._execute_chat_fast(
            "Check whether someone as sent a mail from the student",
            session_id="test-session-inbox-01",
        )

        msg = res["message"]
        content = msg["content"]
        assert "Incoming Student Email Found in Inbox" in content
        assert "GOWRAV M" in content
        assert "4MN24CI014" in content
        assert "LEAVE_OR_HOLIDAY_REQUEST" in content
        assert "fever" in content

        # Check evidence cards
        cards = msg.get("evidence_cards", [])
        assert any(c.get("card_type") == "GMAIL_INBOX_CARD" for c in cards)

        # Safety constraint: No outbound proposal or draft sending executed
        assert not any(c.get("card_type") == "GMAIL_SENT_CARD" for c in cards)
