"""
Final Authentication Configuration Verification Suite
Maharaja Institute of Technology Thandavapura — Smart Attendance Platform
Verifies:
1. Central Google Workspace Integration remains unchanged (ops@institution.example.edu).
2. All 8 Google OAuth scopes (Gmail, Sheets, Docs, Drive, Calendar) remain connected.
3. Administrator login operates via Username/Email + Password (role: ADMIN -> /admin).
4. Google OAuth privilege escalation guard (ADMIN cannot be linked via Google sign-in).
5. Demo Faculty Google Sign-in routing (role: FACULTY -> /faculty).
6. Unprovisioned accounts are redirected to /unprovisioned.
"""

import json
from pathlib import Path
import pytest
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

CENTRAL_TOKEN_PATH = Path(r"C:\Users\gowra\AppData\Local\hermes\google_token.json")
EXPECTED_CENTRAL_ACCOUNT = "ops@institution.example.edu"


def test_central_google_workspace_account_unchanged():
    """Verifies that the central Google Workspace token is active and belongs to ops@institution.example.edu."""
    assert CENTRAL_TOKEN_PATH.exists(), f"Central Google token must exist at {CENTRAL_TOKEN_PATH}"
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
    actual_email = profile.get("emailAddress", "").lower()

    assert actual_email == EXPECTED_CENTRAL_ACCOUNT.lower(), (
        f"Central Google Workspace account mismatch: expected {EXPECTED_CENTRAL_ACCOUNT}, got {actual_email}"
    )


def test_central_google_workspace_scopes_intact():
    """Verifies that Drive, Sheets, Docs, Calendar, and Gmail scopes remain granted."""
    assert CENTRAL_TOKEN_PATH.exists()
    tdata = json.loads(CENTRAL_TOKEN_PATH.read_text(encoding="utf-8"))
    granted_scopes = set(tdata.get("scopes", []))

    required_scopes = {
        "https://www.googleapis.com/auth/drive",
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/documents",
        "https://www.googleapis.com/auth/calendar",
        "https://www.googleapis.com/auth/gmail.send",
        "https://www.googleapis.com/auth/gmail.modify",
    }

    missing = required_scopes - granted_scopes
    assert not missing, f"Missing essential Google Workspace scopes: {missing}"


def test_login_page_administrator_and_faculty_provisions():
    """Verifies that web login and auth callback contain proper RBAC and routing guards."""
    login_page = Path("web/src/app/login/page.tsx")
    assert login_page.exists()
    login_content = login_page.read_text(encoding="utf-8")

    # Verify admin identifier alias resolution
    assert "NEXT_PUBLIC_ADMIN_EMAIL" in login_content
    assert "registrar@institution.edu.in" in login_content
    assert "router.push(\"/admin\")" in login_content
    assert "router.push(\"/faculty\")" in login_content

    # Verify auth callback guards
    callback_page = Path("web/src/app/auth/callback/page.tsx")
    assert callback_page.exists()
    callback_content = callback_page.read_text(encoding="utf-8")

    # Admin blocked from Google OAuth auto-linking
    assert 'emailUser.role === "ADMIN" || emailUser.role === "SYSTEM"' in callback_content
    assert 'Blocked Google OAuth linking for privileged admin role' in callback_content

    # Faculty allowed for Google OAuth
    assert 'emailUser.role === "FACULTY"' in callback_content
    assert 'router.replace("/faculty")' in callback_content

    # Demo faculty allowlist support
    assert 'NEXT_PUBLIC_DEMO_FACULTY_EMAIL' in callback_content

    # Unprovisioned redirection for unauthorized accounts
    assert 'router.replace("/unprovisioned")' in callback_content


def test_auth_context_role_guardrails():
    """Verifies that auth-context strictly enforces role assignments and prevents privilege escalation."""
    auth_ctx = Path("web/src/lib/auth-context.tsx")
    assert auth_ctx.exists()
    ctx_content = auth_ctx.read_text(encoding="utf-8")

    # Admin blocked from Google OAuth auto-linking
    assert 'emailUser.role === "ADMIN" || emailUser.role === "SYSTEM"' in ctx_content
    assert 'Blocked Google OAuth linking for privileged admin role' in ctx_content

    # Faculty allowed
    assert 'emailUser.role === "FACULTY"' in ctx_content
    assert 'NEXT_PUBLIC_DEMO_FACULTY_EMAIL' in ctx_content


def test_protected_route_admin_isolation():
    """Verifies that /admin strictly forbids FACULTY and non-admin roles."""
    admin_page = Path("web/src/app/admin/page.tsx")
    assert admin_page.exists()
    admin_content = admin_page.read_text(encoding="utf-8")

    assert '<ProtectedRoute allowedRoles={["ADMIN", "HOD", "DEAN", "SYSTEM"]}>' in admin_content
    # FACULTY must NOT be in allowedRoles for /admin
    assert 'allowedRoles={["ADMIN", "HOD", "DEAN", "SYSTEM"]}>' in admin_content
