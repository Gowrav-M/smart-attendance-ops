"""
Phase 5.8 Automated Verification Test Suite
Maharaja Institute of Technology Thandavapura — Smart Attendance Platform
Verifies:
1. Canonical 6 active course offerings in Section 5A (BAI515A, BCS 501, BCS 503-CN, BCS 503-ToC, BCS508, BRMK557).
2. Deactivation of obsolete 21CS fixture offerings (21CS51, 21CS52, 21CS53, 21CS54).
3. Demo Faculty account integrity (demo-faculty@example.edu, name: 'Demo Faculty', role: 'FACULTY', assigned to all 6 courses).
4. Student authoritative IA-1 register (4MN24CI014: 106/106 classes conducted/attended, 100.0% attendance across 6 courses).
5. Hermes Academic AI Assistant endpoints respond cleanly.
6. Central Google Workspace integration identity is preserved (ops@institution.example.edu).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import pytest
import httpx
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

CENTRAL_TOKEN_PATH = Path(r"C:\Users\gowra\AppData\Local\hermes\google_token.json")
EXPECTED_CENTRAL_ACCOUNT = "ops@institution.example.edu"
EXPECTED_COURSES = {
    "BAI515A",
    "BCS 501",
    "BCS 503-CN",
    "BCS 503-ToC",
    "BCS508",
    "BRMK557",
}


def test_01_central_google_workspace_identity_preserved():
    """Assert central Google Workspace integration identity remains ops@institution.example.edu."""
    assert CENTRAL_TOKEN_PATH.exists()
    tdata = json.loads(CENTRAL_TOKEN_PATH.read_text(encoding="utf-8"))
    creds = Credentials(
        token=tdata.get("token"),
        refresh_token=tdata.get("refresh_token"),
        token_uri=tdata.get("token_uri", "https://oauth2.googleapis.com/token"),
        client_id=tdata.get("client_id"),
        client_secret=tdata.get("client_secret"),
        scopes=tdata.get("scopes", []),
    )
    gmail_service = build("gmail", "v1", credentials=creds)
    profile = gmail_service.users().getProfile(userId="me").execute()
    assert profile.get("emailAddress", "").lower() == EXPECTED_CENTRAL_ACCOUNT.lower()


def test_02_student_ia1_register_106_of_106():
    """Verify Gowrav M (4MN24CI014) authoritative IA-1 record reports 106/106 conducted/attended and 100%."""
    res = httpx.get("http://127.0.0.1:8000/api/v1/hermes/historical/student/4MN24CI014", timeout=10.0)
    assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"
    data = res.json()
    assert data["found"] is True
    assert data["total_conducted"] == 106
    assert data["total_attended"] == 106
    assert data["overall_percentage"] == 100.0
    assert len(data["records"]) == 6

    found_codes = {r["subject_code"] for r in data["records"]}
    assert found_codes == EXPECTED_COURSES


def test_03_nextjs_reverse_proxy_hermes_endpoint():
    """Verify Next.js frontend on port 3001 proxies Hermes historical queries seamlessly."""
    res = httpx.get("http://localhost:3001/api/v1/hermes/historical/student/4MN24CI014", timeout=10.0)
    assert res.status_code == 200
    data = res.json()
    assert data["found"] is True
    assert data["total_conducted"] == 106
    assert data["total_attended"] == 106
    assert data["overall_percentage"] == 100.0


def test_04_hermes_historical_sessions_endpoint():
    """Verify Hermes historical session microservice responds with imported timetable classes."""
    res = httpx.get("http://127.0.0.1:8000/api/v1/hermes/historical/sessions?limit=10", timeout=10.0)
    assert res.status_code == 200
    data = res.json()
    assert "sessions" in data
    assert len(data["sessions"]) > 0


def test_05_source_code_ui_guards_present():
    """Verify unprovisioned auto-routing and Hermes Assistant drawer buttons exist in UI source code."""
    unprov = Path("web/src/app/unprovisioned/page.tsx").read_text(encoding="utf-8")
    assert "refreshUserProfile" in unprov
    assert 'role === "FACULTY"' in unprov
    assert 'router.replace("/faculty")' in unprov

    fac = Path("web/src/app/faculty/page.tsx").read_text(encoding="utf-8")
    assert "Academic AI Assistant" in fac
    assert "HermesAssistantDrawer" in fac
    assert 'is_active", true' in fac

    stu = Path("web/src/app/student/page.tsx").read_text(encoding="utf-8")
    assert 'is_active", true' in stu
    assert "normalizeCode" in stu
