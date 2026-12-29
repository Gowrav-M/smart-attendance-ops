"""
Integration tests for FastAPI Hermes Academic AI Assistant endpoints.
Verifies chat execution, streaming, integrations hub, and human-in-the-loop governance.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_get_integrations_hub_status():
    response = client.get("/api/v1/hermes/integrations")
    assert response.status_code == 200
    data = response.json()
    assert "integrations" in data
    integration_ids = [item["id"] for item in data["integrations"]]
    assert "hermes_runtime" in integration_ids
    assert "academic_operations_mcp" in integration_ids
    assert "ai_providers" in integration_ids
    assert "nous_portal" in integration_ids
    assert "google_workspace" in integration_ids


def test_chat_shortage_query():
    response = client.post(
        "/api/v1/hermes/chat",
        json={"query": "Analyze student shortage risk for BCS 501 under VTU rules"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "SUCCESS"
    assert "session_id" in data
    msg = data["message"]
    assert msg["role"] == "assistant"
    assert "VTU Attendance Compliance" in msg["content"] or "Course Roster Shortage Report" in msg["content"]
    assert len(msg["tool_calls"]) >= 1
    assert msg["tool_calls"][0]["tool"] == "get_student_shortage_analysis"
    assert len(msg["evidence_cards"]) >= 1


def test_chat_anomaly_investigation():
    response = client.post(
        "/api/v1/hermes/chat",
        json={"query": "Investigate attendance discrepancies and duplicate scans for 4MN24CI014"},
    )
    assert response.status_code == 200
    data = response.json()
    msg = data["message"]
    assert msg["role"] == "assistant"
    assert "4MN24CI014" in msg["content"]
    assert len(msg["tool_calls"]) >= 1
    assert msg["tool_calls"][0]["tool"] == "investigate_attendance_anomaly"


def test_chat_class_summary():
    response = client.post(
        "/api/v1/hermes/chat",
        json={"query": "Summarize lecture session attendance for CSE-AIML-502-SANDHYA"},
    )
    assert response.status_code == 200
    data = response.json()
    msg = data["message"]
    assert "Lecture Attendance Summary" in msg["content"]
    assert any(tc["tool"] == "summarize_class_attendance" for tc in msg["tool_calls"])


def test_chat_draft_correction_proposal():
    response = client.post(
        "/api/v1/hermes/chat",
        json={"query": "Draft attendance correction proposal for 4MN24CI014 to mark present"},
    )
    assert response.status_code == 200
    data = response.json()
    msg = data["message"]
    assert "Attendance Correction Proposal Created" in msg["content"]
    assert len(msg["proposals"]) >= 1
    prop = msg["proposals"][0]
    assert prop["status"] == "PROPOSED"
    assert prop["proposer_agent_id"] == "hermes-agent"
    assert "human_governance_notice" in prop


def test_chat_stream_sse():
    response = client.post(
        "/api/v1/hermes/chat/stream",
        json={"query": "Analyze VTU attendance shortages for BCS 501"},
    )
    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    content = response.text
    assert "event: thinking" in content
    assert "event: delta" in content
    assert "event: done" in content


def test_proposals_human_governance_workflow():
    # 1. Draft proposal via chat
    chat_resp = client.post(
        "/api/v1/hermes/chat",
        json={"query": "Draft correction proposal for 4MN24CI014 in CSE-AIML-502-SANDHYA to mark PRESENT"},
    )
    prop = chat_resp.json()["message"]["proposals"][0]
    proposal_id = prop["proposal_id"]

    # 2. List proposals
    list_resp = client.get("/api/v1/hermes/proposals")
    assert list_resp.status_code == 200
    proposals = list_resp.json()["proposals"]
    assert any(p["proposal_id"] == proposal_id for p in proposals)

    # 3. Security Invariant: AI agent self-approval is rejected (HTTP 403 Forbidden)
    self_approve_resp = client.post(
        f"/api/v1/hermes/proposals/{proposal_id}/review",
        json={"reviewer_user_id": "hermes-agent", "approved": True},
    )
    assert self_approve_resp.status_code == 403
    assert "cannot self-approve" in self_approve_resp.json()["detail"]

    # 4. Human faculty member can approve
    faculty_approve_resp = client.post(
        f"/api/v1/hermes/proposals/{proposal_id}/review",
        json={"reviewer_user_id": "faculty-sandhya-r", "approved": True},
    )
    assert faculty_approve_resp.status_code == 200
    approved_data = faculty_approve_resp.json()
    assert approved_data["status"] == "SUCCESS"
    assert approved_data["proposal"]["status"] == "FACULTY_APPROVED"
    assert approved_data["proposal"]["reviewed_by"] == "faculty-sandhya-r"
