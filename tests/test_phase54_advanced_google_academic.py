"""
Integration and capability tests for Phase 5.4:
Google Workspace Ecosystem Expansion & Advanced Agentic Academic Automation.
Verifies:
- Programmatic Google Slides generation (16:9 5-slide deck)
- Google Classroom API client & MIT Local Academic Course Adapter
- Dual-path Google Forms dispute intake & Sheets response ingestion
- Google Calendar academic recovery lecture scheduling (status: tentative)
- Hermes Academic Operations MCP tool integrations & Governance invariants
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.hermes.google.classroom_adapter import MITAcademicCourseAdapter, UnifiedClassroomService
from app.services.hermes.google.calendar_tasks_manager import AcademicTasksManager
from app.services.hermes.mcp_server import (
    do_create_student_exception_form,
    do_generate_attendance_slides_presentation,
    do_schedule_academic_recovery_session,
    do_sync_academic_courses,
    do_sync_form_exception_disputes,
)

client = TestClient(app)


def test_classroom_mit_academic_course_adapter():
    """Verifies MIT Academic Course Adapter normalizes department offerings."""
    adapter = MITAcademicCourseAdapter()
    res = adapter.list_courses()
    assert res["source"] == "MIT_LOCAL_ADAPTER"
    assert res["institution"] == "Maharaja Institute of Technology Thandavapura"
    assert res["total_courses"] >= 4

    # Verify course codes & department mapping (canonical Section 5A 2026)
    course_codes = [c["course_code"] for c in res["courses"]]
    assert "BCS 501" in course_codes
    assert "BCS502" in course_codes
    assert "BCS503" in course_codes
    assert "BAI515A" in course_codes

    # Verify single course details with roster
    bcs501 = adapter.get_course_details("BCS 501")
    assert bcs501 is not None
    assert bcs501["teacher_name"] == "Prof. Abhilash R"
    assert bcs501["enrolled_capacity"] == 64
    assert len(bcs501["student_roster"]) >= 6
    assert any(s["student_id"] == "4MN24CI014" for s in bcs501["student_roster"])


def test_unified_classroom_service_provenance():
    """Verifies UnifiedClassroomService maintains clear provenance."""
    service = UnifiedClassroomService()
    res = service.get_courses()
    assert res["active_source"] in ["GOOGLE_CLASSROOM_API", "MIT_LOCAL_ADAPTER"]
    assert res["total_courses"] >= 4
    assert "courses" in res
    if res["active_source"] == "MIT_LOCAL_ADAPTER":
        assert "required_classroom_scopes" in res
        assert any("classroom" in s for s in res["required_classroom_scopes"])


def test_academic_tasks_manager_local_queue():
    """Verifies AcademicTasksManager queues follow-up tasks without blocking faculty."""
    tm = AcademicTasksManager()
    res = tm.create_faculty_followup_task(
        title="Review Attendance Shortage for Bharath N (52.4%)",
        notes="Student missed 20 lectures in BCS 501. Condonation application pending.",
        faculty_email="sandhya.r@mitthandavapura.edu.in",
    )
    assert res["title"] == "Review Attendance Shortage for Bharath N (52.4%)"
    assert res["assigned_to"] == "sandhya.r@mitthandavapura.edu.in"
    assert res["status"] in ["CREATED", "PENDING_FACULTY_ACTION"]


def test_mcp_generate_attendance_slides():
    """Verifies Google Slides generator creates 5-slide deck."""
    res = do_generate_attendance_slides_presentation(
        department="CSE(AI&ML)",
        academic_week="Week 10 - Odd Semester 2026",
    )
    assert "presentation_id" in res
    assert res["total_slides"] == 5
    assert "docs.google.com/presentation" in res["presentation_url"]
    assert "Maharaja Institute of Technology Thandavapura" in res["institution"]


def test_mcp_create_student_exception_form():
    """Verifies Google Forms provisioning dual-path."""
    res = do_create_student_exception_form(course_code="BCS 501", session_id="CSE-AIML-502-SANDHYA")
    assert "form_id" in res
    assert "title" in res
    assert "intake_fields" in res
    assert len(res["intake_fields"]) >= 5


def test_mcp_calendar_recovery_session():
    """Verifies academic recovery session creation in Google Calendar with status=tentative."""
    res = do_schedule_academic_recovery_session(
        course_code="BCS 501",
        topic="Software Engineering Architecture Recovery",
        days_ahead=3,
        classroom="CSE(AI&ML) - 502",
    )
    assert res["status"] == "TENTATIVE_PROPOSED"
    assert "event_id" in res
    assert "human_governance_notice" in res
    assert "BCS 501" in res["course_code"]


def test_chat_slides_generation():
    """Verifies faculty chat triggers Google Slides presentation generation."""
    response = client.post(
        "/api/v1/hermes/chat",
        json={"query": "Generate weekly attendance slides presentation deck for the department"},
    )
    assert response.status_code == 200
    data = response.json()
    msg = data["message"]
    assert any(tc["tool"] == "generate_attendance_slides_presentation" for tc in msg["tool_calls"])
    assert any(card["card_type"] == "SLIDES_PRESENTATION_CARD" for card in msg["evidence_cards"])
    assert "Presentation Generated" in msg["content"]


def test_chat_forms_intake():
    """Verifies faculty chat triggers student exception form creation."""
    response = client.post(
        "/api/v1/hermes/chat",
        json={"query": "Create a student attendance dispute and medical exception intake form"},
    )
    assert response.status_code == 200
    data = response.json()
    msg = data["message"]
    assert any(tc["tool"] == "create_student_exception_form" for tc in msg["tool_calls"])
    assert any(card["card_type"] == "FORMS_INTAKE_CARD" for card in msg["evidence_cards"])


def test_chat_course_synchronization():
    """Verifies faculty chat triggers course roster synchronization."""
    response = client.post(
        "/api/v1/hermes/chat",
        json={"query": "Synchronize academic courses and classroom rosters"},
    )
    assert response.status_code == 200
    data = response.json()
    msg = data["message"]
    assert any(tc["tool"] == "sync_academic_courses" for tc in msg["tool_calls"])
    assert any(card["card_type"] == "CLASSROOM_SYNC_CARD" for card in msg["evidence_cards"])


def test_chat_recovery_scheduling():
    """Verifies faculty chat triggers academic recovery scheduling in Google Calendar."""
    response = client.post(
        "/api/v1/hermes/chat",
        json={"query": "Schedule an academic recovery lecture session in Google Calendar for BCS 501"},
    )
    assert response.status_code == 200
    data = response.json()
    msg = data["message"]
    assert any(tc["tool"] == "schedule_academic_recovery_session" for tc in msg["tool_calls"])
    assert any(card["card_type"] == "CALENDAR_SCHEDULE_CARD" for card in msg["evidence_cards"])
