"""
Comprehensive Test Suite for Admin Authentication Hardening (Phase 6.6).
Verifies strict cryptographic and database-backed authorization boundaries:
1. No token -> HTTP 401 Unauthorized.
2. Invalid or expired token -> HTTP 401 Unauthorized.
3. Authenticated STUDENT -> HTTP 403 Forbidden.
4. Authenticated FACULTY -> HTTP 403 Forbidden.
5. Authenticated ADMIN -> HTTP 200 Permitted.
6. Faculty/Student submitting operator_role='ADMIN' in request body -> HTTP 403 Forbidden (tamper rejection).
7. Changing operator_id or role in request body does NOT change the authenticated identity in audit trail.
8. The Hermes local bridge cannot be used to bypass Admin authentication (loopback without token -> 401, non-admin -> 403).
9. Audit entries record the verified Admin identity, not client-supplied strings.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.api.biometrics import set_enrollment_service
from app.core.admin_auth import AdminAuthService, get_admin_auth_service, set_admin_auth_service
from app.core.security import (
    decrypt_biometric_gallery,
    encrypt_biometric_gallery,
    get_or_create_dpapi_biometric_key,
)
from app.main import app
from app.services.biometric_enrollment_service import BiometricEnrollmentService
from app.services.face_recognition import OpenCVYuNetSFaceProvider
from app.services.hermes_local_bridge import app as bridge_app


# ============================================================================
# Mock Tokens & Identity Directory
# ============================================================================
MOCK_TOKENS = {
    "valid-admin-token-xyz": {
        "user_id": "usr-admin-001",
        "email": "registrar@institution.edu.in",
        "full_name": "Registrar Administrator",
        "role": "ADMIN",
        "is_active": True,
    },
    "valid-faculty-token-abc": {
        "user_id": "usr-faculty-001",
        "email": "sarah.jenkins@institution.edu.in",
        "full_name": "Prof. Sarah Jenkins",
        "role": "FACULTY",
        "is_active": True,
    },
    "valid-student-token-123": {
        "user_id": "usr-student-001",
        "email": "gaurav.m@institution.edu.in",
        "full_name": "Gaurav M.",
        "role": "STUDENT",
        "is_active": True,
    },
}


def mock_token_verifier(token: str) -> dict[str, Any] | None:
    """Mock verifier simulating Supabase GoTrue + public.users database lookup."""
    return MOCK_TOKENS.get(token)


@pytest.fixture
def isolated_auth_service() -> AdminAuthService:
    """Provides AdminAuthService with mock verifier attached for deterministic testing."""
    svc = AdminAuthService(token_verifier_override=mock_token_verifier)
    set_admin_auth_service(svc)
    return svc


@pytest.fixture
def isolated_biometric_service(tmp_path: Path) -> BiometricEnrollmentService:
    """Provides completely isolated biometric gallery and audit log under tmp_path."""
    test_gallery_path = tmp_path / "enrolled_faces.enc"
    test_audit_path = tmp_path / "enrollment_audit_log.json"
    test_metadata_path = tmp_path / "enrolled_faces_metadata.json"

    real_key = get_or_create_dpapi_biometric_key()
    prod_gallery_path = Path("data/embeddings/enrolled_faces.enc")

    if prod_gallery_path.exists():
        prod_data = decrypt_biometric_gallery(prod_gallery_path.read_bytes(), real_key)
    else:
        prod_data = {"4MN24CI014": [[0.1 + (i * 0.01)] * 128 for i in range(8)]}

    encrypted_init = encrypt_biometric_gallery(prod_data, real_key)
    test_gallery_path.write_bytes(encrypted_init)

    provider = OpenCVYuNetSFaceProvider()
    provider.load_gallery(test_gallery_path)

    svc = BiometricEnrollmentService(
        gallery_path=test_gallery_path,
        audit_log_path=test_audit_path,
        metadata_path=test_metadata_path,
        face_provider=provider,
    )
    set_enrollment_service(svc)
    from app.services.hermes_local_bridge import set_bridge_enrollment_service
    set_bridge_enrollment_service(svc)
    return svc


# ============================================================================
# Security Test 1: Missing Token -> HTTP 401
# ============================================================================
def test_missing_token_returns_401(isolated_auth_service, isolated_biometric_service):
    """Calling biometric enrollment or sample evaluation without any token must yield 401."""
    client = TestClient(app)

    # 1. Evaluate sample without token
    resp1 = client.post(
        "/api/v1/biometrics/evaluate-sample",
        json={"frame_base64": "dummy", "pose_index": 0},
    )
    assert resp1.status_code == 401, f"Expected 401, got {resp1.status_code}"
    assert "credentials" in resp1.json()["detail"].lower() or "missing" in resp1.json()["detail"].lower()

    # 2. Enroll without token
    resp2 = client.post(
        "/api/v1/biometrics/enroll",
        json={
            "usn": "4MN24CI013",
            "email": "student13@example.edu",
            "name": "Student 13",
            "embeddings": [[0.1] * 128],
        },
    )
    assert resp2.status_code == 401

    # 3. Audit log without token
    resp3 = client.get("/api/v1/biometrics/audit-log")
    assert resp3.status_code == 401


# ============================================================================
# Security Test 2: Invalid or Expired Token -> HTTP 401
# ============================================================================
def test_invalid_or_expired_token_returns_401(isolated_auth_service, isolated_biometric_service):
    """Presenting a corrupted, forged, or expired token must be rejected with 401."""
    client = TestClient(app)
    bad_headers = {"Authorization": "Bearer totally-fake-or-expired-jwt-token"}

    resp1 = client.post(
        "/api/v1/biometrics/enroll",
        headers=bad_headers,
        json={
            "usn": "4MN24CI013",
            "email": "student13@example.edu",
            "name": "Student 13",
            "embeddings": [[0.1] * 128],
        },
    )
    assert resp1.status_code == 401
    assert "invalid" in resp1.json()["detail"].lower() or "expired" in resp1.json()["detail"].lower()


# ============================================================================
# Security Test 3: Authenticated STUDENT -> HTTP 403
# ============================================================================
def test_student_token_rejected_with_403(isolated_auth_service, isolated_biometric_service):
    """A valid, authentic STUDENT token must be strictly denied access with 403."""
    client = TestClient(app)
    student_headers = {"Authorization": "Bearer valid-student-token-123"}

    resp = client.post(
        "/api/v1/biometrics/enroll",
        headers=student_headers,
        json={
            "usn": "4MN24CI013",
            "email": "student13@example.edu",
            "name": "Student 13",
            "embeddings": [[0.1] * 128],
        },
    )
    assert resp.status_code == 403
    assert "STUDENT" in resp.json()["detail"] or "Access Denied" in resp.json()["detail"]


# ============================================================================
# Security Test 4: Authenticated FACULTY -> HTTP 403
# ============================================================================
def test_faculty_token_rejected_with_403(isolated_auth_service, isolated_biometric_service):
    """A valid, authentic FACULTY token must be strictly denied access with 403."""
    client = TestClient(app)
    faculty_headers = {"Authorization": "Bearer valid-faculty-token-abc"}

    resp = client.post(
        "/api/v1/biometrics/enroll",
        headers=faculty_headers,
        json={
            "usn": "4MN24CI013",
            "email": "student13@example.edu",
            "name": "Student 13",
            "embeddings": [[0.1] * 128],
        },
    )
    assert resp.status_code == 403
    assert "FACULTY" in resp.json()["detail"] or "Access Denied" in resp.json()["detail"]


# ============================================================================
# Security Test 5: Role Spoofing in Request Body -> Still Rejected with HTTP 403
# ============================================================================
def test_role_spoofing_in_body_is_ignored_and_rejected(isolated_auth_service, isolated_biometric_service):
    """
    CRITICAL CHECK: If a faculty member or student submits {"operator_role": "ADMIN"}
    in the request body, the backend must ignore the body string, inspect the verified
    token, and reject the request with HTTP 403 Forbidden.
    """
    client = TestClient(app)
    faculty_headers = {"Authorization": "Bearer valid-faculty-token-abc"}

    # Faculty attempts role escalation via request body
    resp = client.post(
        "/api/v1/biometrics/enroll",
        headers=faculty_headers,
        json={
            "usn": "4MN24CI013",
            "email": "student13@example.edu",
            "name": "Student 13",
            "embeddings": [[0.1] * 128],
            "operator_role": "ADMIN",  # Spoofed!
            "operator_id": "spoofed-admin@mit.edu",  # Spoofed!
        },
    )
    assert resp.status_code == 403
    assert "FACULTY" in resp.json()["detail"] or "Access Denied" in resp.json()["detail"]


# ============================================================================
# Security Test 6: Authenticated ADMIN -> Permitted
# ============================================================================
def test_authenticated_admin_permitted(isolated_auth_service, isolated_biometric_service):
    """A verified ADMIN token succeeds in enrolling a valid classmate."""
    client = TestClient(app)
    admin_headers = {"Authorization": "Bearer valid-admin-token-xyz"}

    resp = client.post(
        "/api/v1/biometrics/enroll",
        headers=admin_headers,
        json={
            "usn": "4MN24CI013",
            "email": "student13@example.edu",
            "name": "Student 13",
            "embeddings": [[0.35] * 128, [0.36] * 128],
        },
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    data = resp.json()
    assert data["status"] == "SUCCESS"
    assert data["student_id"] == "4MN24CI013"
    assert data["operator_id"] == "registrar@institution.edu.in", "Operator ID must match verified admin email!"
    assert data["operator_role"] == "ADMIN"


# ============================================================================
# Security Test 7: Tamper Resistance on Operator Identity in Audit Log
# ============================================================================
def test_audit_log_records_verified_token_identity_not_body_string(isolated_auth_service, isolated_biometric_service):
    """
    Even if an admin sends a different operator_id in the JSON body, the audit log
    and commit record must exclusively record the authenticated user from the token.
    """
    client = TestClient(app)
    admin_headers = {"Authorization": "Bearer valid-admin-token-xyz"}

    resp = client.post(
        "/api/v1/biometrics/enroll",
        headers=admin_headers,
        json={
            "usn": "4MN24CI015",
            "email": "student14@example.edu",
            "name": "Student 14",
            "embeddings": [[-0.25] * 128, [-0.26] * 128],
            "operator_id": "fake-impostor-string",  # Attempted override in body
        },
    )
    assert resp.status_code == 200
    assert resp.json()["operator_id"] == "registrar@institution.edu.in"

    # Verify audit log on disk
    audit_resp = client.get("/api/v1/biometrics/audit-log", headers=admin_headers)
    assert audit_resp.status_code == 200
    events = audit_resp.json()["events"]
    assert len(events) >= 1

    last_event = events[-1]
    assert last_event["operator_id"] == "registrar@institution.edu.in"
    assert last_event["operator_role"] == "ADMIN"


# ============================================================================
# Security Test 8: Hermes Local Bridge Cannot Bypass Admin Auth
# ============================================================================
def test_local_bridge_cannot_bypass_admin_auth(isolated_auth_service, isolated_biometric_service):
    """
    The Hermes local bridge (/api/bridge/biometrics/enroll) must strictly enforce
    Admin token authentication. Loopback callers without tokens or with non-admin
    tokens must be rejected with 401 or 403.
    """
    from app.services.hermes_local_bridge import app as bridge_app
    bridge_client = TestClient(bridge_app)

    # 1. Loopback caller without token -> 401
    r_no_token = bridge_client.post(
        "/api/bridge/biometrics/enroll",
        json={
            "usn": "4MN24CI013",
            "email": "student13@example.edu",
            "name": "Student 13",
            "embeddings": [[0.1] * 128],
            "operator_role": "ADMIN",  # Spoofed role
        },
    )
    assert r_no_token.status_code == 401, f"Expected 401 without token, got {r_no_token.status_code}"

    # 2. Loopback caller with FACULTY token -> 403
    r_faculty = bridge_client.post(
        "/api/bridge/biometrics/enroll",
        headers={"Authorization": "Bearer valid-faculty-token-abc"},
        json={
            "usn": "4MN24CI013",
            "email": "student13@example.edu",
            "name": "Student 13",
            "embeddings": [[0.1] * 128],
        },
    )
    assert r_faculty.status_code == 403

    # 3. Loopback caller with genuine ADMIN token -> 200
    r_admin = bridge_client.post(
        "/api/bridge/biometrics/enroll",
        headers={"Authorization": "Bearer valid-admin-token-xyz"},
        json={
            "usn": "4MN24CI013",
            "email": "student13@example.edu",
            "name": "Student 13",
            "embeddings": [[0.35] * 128, [0.36] * 128],
        },
    )
    assert r_admin.status_code == 200
    assert r_admin.json()["operator_id"] == "registrar@institution.edu.in"
