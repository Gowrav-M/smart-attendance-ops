"""
Automated Test Suite for Scalable Biometric Face Enrollment (Phase 6.5).
Verifies all 10 core safety, identity, duplicate prevention, and cryptographic requirements:
1. Existing Gowrav profile (4MN24CI014) remains enrolled, unchanged, and cryptographically preserved.
2. A current-roster student with matching USN, verified email, and name is verified successfully.
3. A mismatched email is rejected with EMAIL_MISMATCH.
4. A mismatched name is flagged for review with NAME_MISMATCH_REQUIRES_REVIEW.
5. An unknown USN is rejected with USN_NOT_FOUND.
6. Legacy fixture USNs (1MS21CS...) are excluded with LEGACY_STUDENT_EXCLUDED.
7. Duplicate enrollment of an already-enrolled student is blocked unless explicitly authorized.
8. A new student's profile does not overwrite another student's profile.
9. Adding a new profile does not break biometric recognition of previously enrolled students.
10. An unauthorized user (e.g. STUDENT role) cannot enroll or modify biometric profiles.
11. Duplicate face collision detection blocks impostor faces resembling enrolled identities.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from app.core.security import (
    decrypt_biometric_gallery,
    encrypt_biometric_gallery,
    generate_biometric_encryption_key,
    get_or_create_dpapi_biometric_key,
)
from app.services.biometric_enrollment_service import (
    BiometricEnrollmentService,
    EnrollmentErrorCode,
    IdentityValidationStatus,
)
from app.services.face_recognition import (
    IdentityMatchResult,
    IdentityOutcome,
    OpenCVYuNetSFaceProvider,
)


@pytest.fixture
def real_enrollment_service() -> BiometricEnrollmentService:
    """Fixture providing service wired to production encrypted gallery in read-only mode."""
    return BiometricEnrollmentService()


@pytest.fixture
def isolated_service(tmp_path: Path) -> BiometricEnrollmentService:
    """Fixture providing completely isolated test gallery and audit logs under tmp_path."""
    test_gallery_path = tmp_path / "enrolled_faces.enc"
    test_audit_path = tmp_path / "enrollment_audit_log.json"
    test_metadata_path = tmp_path / "enrolled_faces_metadata.json"

    # Pre-populate isolated gallery with Gowrav's real profile so tests mirror production state
    real_key = get_or_create_dpapi_biometric_key()
    prod_gallery_path = Path("data/embeddings/enrolled_faces.enc")

    if prod_gallery_path.exists():
        prod_data = decrypt_biometric_gallery(prod_gallery_path.read_bytes(), real_key)
    else:
        # Synthetic 8-pose baseline for Gowrav
        prod_data = {"4MN24CI014": [[0.1 + (i * 0.01)] * 128 for i in range(8)]}

    encrypted_init = encrypt_biometric_gallery(prod_data, real_key)
    test_gallery_path.write_bytes(encrypted_init)

    provider = OpenCVYuNetSFaceProvider()
    provider.load_gallery(test_gallery_path)

    return BiometricEnrollmentService(
        gallery_path=test_gallery_path,
        audit_log_path=test_audit_path,
        metadata_path=test_metadata_path,
        face_provider=provider,
    )


# ============================================================================
# Test 1: Existing Gowrav profile remains enrolled and unchanged
# ============================================================================
def test_requirement_1_gowrav_profile_preserved(isolated_service: BiometricEnrollmentService):
    """
    CRITICAL INVARIANT: The existing Gowrav (4MN24CI014) face profile must remain
    enrolled, cryptographically valid, and mathematically unchanged.
    """
    service = isolated_service
    summary = service.get_enrollment_status_summary()

    assert summary["gowrav_enrolled"] is True, "Gowrav must be recorded as enrolled"
    assert "4MN24CI014" in service.face_provider.enrolled_gallery

    gowrav_templates = service.face_provider.enrolled_gallery["4MN24CI014"]
    assert len(gowrav_templates) == 8, f"Gowrav must have exactly 8 templates, found {len(gowrav_templates)}"

    # Capture initial vectors for deep immutability check
    initial_vectors = [t.copy() for t in gowrav_templates]

    # Verify vector dimension
    for vec in initial_vectors:
        assert vec.shape == (128,), "Each SFace template must be 128-dimensional"

    # Simulate enrolling a new classmate
    classmate_usn = "4MN24CI013"
    classmate_email = "student13@example.edu"
    classmate_name = "Student 13"
    classmate_templates = [np.full(128, 0.45 + (i * 0.01), dtype=np.float32) for i in range(5)]

    commit_res = service.commit_enrollment(
        usn=classmate_usn,
        email=classmate_email,
        name=classmate_name,
        embeddings=classmate_templates,
        operator_id="admin-system",
        operator_role="ADMIN",
    )
    assert commit_res.success is True, f"Classmate enrollment failed: {commit_res.message}"

    # Verify Gowrav remains strictly intact after classmate addition
    service.face_provider.load_gallery(service.gallery_path)
    assert "4MN24CI014" in service.face_provider.enrolled_gallery
    post_templates = service.face_provider.enrolled_gallery["4MN24CI014"]
    assert len(post_templates) == 8, "Gowrav template count must not change"

    for orig, post in zip(initial_vectors, post_templates, strict=True):
        assert np.allclose(orig, post, atol=1e-6), "Gowrav embedding vector was altered!"


# ============================================================================
# Test 2: Valid current-roster student can be selected for enrollment
# ============================================================================
def test_requirement_2_valid_student_identity_verified(isolated_service: BiometricEnrollmentService):
    """
    Verifies that a student present in authoritative-cohort.json with exact USN,
    verified email, and agreeing name is approved for enrollment.
    """
    service = isolated_service
    # Test with Student 13 (4MN24CI013)
    res = service.verify_student_identity(
        usn="4MN24CI013",
        email="student13@example.edu",
        name="Student 13",
    )
    assert res.is_valid is True
    assert res.status == IdentityValidationStatus.VERIFIED
    assert res.student is not None
    assert res.student.usn == "4MN24CI013"
    assert res.student.name == "Student 13"
    assert res.student.email == "student13@example.edu"
    assert res.student.section == "5A"


# ============================================================================
# Test 3: Mismatched email is rejected
# ============================================================================
def test_requirement_3_mismatched_email_rejected(isolated_service: BiometricEnrollmentService):
    """
    Verifies that providing an incorrect or spoofed email for a valid USN fails verification.
    """
    service = isolated_service
    res = service.verify_student_identity(
        usn="4MN24CI013",
        email="impostor.email@gmail.com",  # Expected: student13@example.edu
        name="Student 13",
    )
    assert res.is_valid is False
    assert res.status == IdentityValidationStatus.EMAIL_MISMATCH
    assert "Email verification failed" in res.message


# ============================================================================
# Test 4: Mismatched name is flagged for review
# ============================================================================
def test_requirement_4_mismatched_name_flagged_for_review(isolated_service: BiometricEnrollmentService):
    """
    Verifies that providing a substantially mismatched name requires administrative review.
    """
    service = isolated_service
    res = service.verify_student_identity(
        usn="4MN24CI013",
        email="student13@example.edu",
        name="Completely Wrong Person",  # Expected: Student 13
    )
    assert res.is_valid is False
    assert res.status == IdentityValidationStatus.NAME_MISMATCH_REQUIRES_REVIEW
    assert res.requires_manual_review is True
    assert "Name discrepancy detected" in res.message


# ============================================================================
# Test 5: Unknown USN is rejected
# ============================================================================
def test_requirement_5_unknown_usn_rejected(isolated_service: BiometricEnrollmentService):
    """
    Verifies that a USN not present in the authoritative 64-student cohort is rejected.
    """
    service = isolated_service
    res = service.verify_student_identity(
        usn="4MN24CI999",
        email="4mn24ci999@example.edu",
        name="Fake Student",
    )
    assert res.is_valid is False
    assert res.status == IdentityValidationStatus.USN_NOT_FOUND
    assert "not found in the authoritative 64-student" in res.message


# ============================================================================
# Test 6: Legacy 1MS21CS... records cannot be selected as current-class students
# ============================================================================
def test_requirement_6_legacy_records_excluded(isolated_service: BiometricEnrollmentService):
    """
    Verifies that legacy test fixtures (1MS21CS001, 1MS21CS045) are strictly excluded
    from active Section 5A enrollment while preserving their existence.
    """
    service = isolated_service

    for legacy_usn in ["1MS21CS001", "1MS21CS045"]:
        res = service.verify_student_identity(
            usn=legacy_usn,
            email=f"{legacy_usn.lower()}@institution.edu.in",
            name="Test Student",
        )
        assert res.is_valid is False
        assert res.status == IdentityValidationStatus.LEGACY_STUDENT_EXCLUDED
        assert "legacy fixture record" in res.message.lower()

        # Lookup helper must also return None
        assert service.lookup_student(legacy_usn) is None


# ============================================================================
# Test 7: Duplicate enrollment is rejected safely
# ============================================================================
def test_requirement_7_duplicate_enrollment_rejected(isolated_service: BiometricEnrollmentService):
    """
    Verifies that attempting to enroll an already-enrolled student (e.g. Gowrav)
    without explicit re-enrollment authorization is rejected.
    """
    service = isolated_service
    res = service.verify_student_identity(
        usn="4MN24CI014",
        email="student014@example.edu",
        name="GOWRAV M",
        allow_reenroll=False,
    )
    assert res.is_valid is False
    assert res.status == IdentityValidationStatus.ALREADY_ENROLLED
    assert res.is_already_enrolled is True
    assert res.enrolled_poses_count == 8

    # When allow_reenroll=True, verification passes with re-enrollment flag
    res_re = service.verify_student_identity(
        usn="4MN24CI014",
        email="student014@example.edu",
        name="GOWRAV M",
        allow_reenroll=True,
    )
    assert res_re.is_valid is True
    assert res_re.status == IdentityValidationStatus.VERIFIED


# ============================================================================
# Test 8: A new student's profile does not overwrite another student's profile
# ============================================================================
def test_requirement_8_no_accidental_profile_overwrite(isolated_service: BiometricEnrollmentService):
    """
    Verifies that enrolling student B (e.g. 4MN24CI013) never replaces or overwrites student A.
    Both profiles coexist under their distinct USNs with their respective templates.
    """
    service = isolated_service
    initial_students = list(service.face_provider.enrolled_gallery.keys())

    # Enroll Classmate 1
    c1_usn = "4MN24CI013"
    c1_templates = [np.full(128, 0.40 + (i * 0.01), dtype=np.float32) for i in range(4)]
    res1 = service.commit_enrollment(
        usn=c1_usn,
        email="student13@example.edu",
        name="Student 13",
        embeddings=c1_templates,
        operator_id="admin-system",
        operator_role="ADMIN",
    )
    assert res1.success is True

    # Enroll Classmate 2
    c2_usn = "4MN24CI015"
    c2_templates = [np.full(128, -0.30 + (i * 0.01), dtype=np.float32) for i in range(4)]
    res2 = service.commit_enrollment(
        usn=c2_usn,
        email="student14@example.edu",
        name="Student 14",
        embeddings=c2_templates,
        operator_id="admin-system",
        operator_role="ADMIN",
    )
    assert res2.success is True

    # Check gallery content
    service.face_provider.load_gallery(service.gallery_path)
    gallery = service.face_provider.enrolled_gallery

    assert "4MN24CI014" in gallery, "Gowrav profile missing!"
    assert "4MN24CI013" in gallery, "Classmate 1 missing!"
    assert "4MN24CI015" in gallery, "Classmate 2 missing!"
    assert len(gallery["4MN24CI014"]) == 8, "Gowrav templates count altered!"
    assert len(gallery["4MN24CI013"]) == 4, "Classmate 1 templates count altered!"
    assert len(gallery["4MN24CI015"]) == 4, "Classmate 2 templates count altered!"


# ============================================================================
# Test 9: Adding a new profile does not break recognition of previously enrolled students
# ============================================================================
def test_requirement_9_recognition_continuity(isolated_service: BiometricEnrollmentService):
    """
    Verifies that biometric matching for Gowrav (4MN24CI014) continues to succeed
    with high confidence after two classmates are enrolled.
    """
    service = isolated_service
    gowrav_probe = service.face_provider.enrolled_gallery["4MN24CI014"][0].tolist()

    # Pre-test match check
    pre_match = service.face_provider.match_identity(gowrav_probe, threshold=0.52)
    assert pre_match.outcome == IdentityOutcome.MATCHED
    assert pre_match.student_id == "4MN24CI014"
    assert pre_match.top1_score >= 0.70

    # Enroll two new classmates
    service.commit_enrollment(
        usn="4MN24CI013",
        email="student13@example.edu",
        name="Student 13",
        embeddings=[np.full(128, 0.40 + (i * 0.01), dtype=np.float32) for i in range(4)],
        operator_id="admin-system",
        operator_role="ADMIN",
    )
    service.commit_enrollment(
        usn="4MN24CI015",
        email="student14@example.edu",
        name="Student 14",
        embeddings=[np.full(128, -0.30 + (i * 0.01), dtype=np.float32) for i in range(4)],
        operator_id="admin-system",
        operator_role="ADMIN",
    )

    # Post-enrollment match check for Gowrav
    post_match = service.face_provider.match_identity(gowrav_probe, threshold=0.52)
    assert post_match.outcome == IdentityOutcome.MATCHED, "Gowrav recognition failed after adding classmates!"
    assert post_match.student_id == "4MN24CI014"
    assert post_match.top1_score >= 0.70, f"Confidence degraded: {post_match.top1_score}"
    assert post_match.margin > 0.12, f"Separation margin degraded: {post_match.margin}"


# ============================================================================
# Test 10: Role-based authorization enforcement (STUDENT and FACULTY denied, ADMIN allowed)
# ============================================================================
def test_requirement_10a_student_operator_rejected(isolated_service: BiometricEnrollmentService):
    """
    Verifies that STUDENT role is rejected by server-side authorization.
    """
    service = isolated_service
    res = service.commit_enrollment(
        usn="4MN24CI013",
        email="student13@example.edu",
        name="Student 13",
        embeddings=[[0.2] * 128],
        operator_id="unauthorized-student-4MN24CI099",
        operator_role="STUDENT",
    )
    assert res.success is False
    assert res.error_code == EnrollmentErrorCode.UNAUTHORIZED_OPERATOR
    assert "Access Denied" in res.message
    assert "Only ADMIN can register or re-enroll" in res.message


def test_requirement_10b_faculty_operator_rejected(isolated_service: BiometricEnrollmentService):
    """
    Verifies that FACULTY role is strictly rejected from enrolling or replacing biometric profiles.
    Only ADMIN is authorized to perform face enrollment.
    """
    service = isolated_service
    res = service.commit_enrollment(
        usn="4MN24CI013",
        email="student13@example.edu",
        name="Student 13",
        embeddings=[[0.2] * 128],
        operator_id="faculty-sandhya-r",
        operator_role="FACULTY",
    )
    assert res.success is False
    assert res.error_code == EnrollmentErrorCode.UNAUTHORIZED_OPERATOR
    assert "Access Denied" in res.message
    assert "Only ADMIN can register or re-enroll" in res.message


def test_requirement_10c_admin_operator_accepted(isolated_service: BiometricEnrollmentService):
    """
    Verifies that an authorized ADMIN operator succeeds in enrolling a student profile.
    """
    service = isolated_service
    res = service.commit_enrollment(
        usn="4MN24CI013",
        email="student13@example.edu",
        name="Student 13",
        embeddings=[[0.25] * 128, [0.26] * 128],
        operator_id="admin-user-001",
        operator_role="ADMIN",
    )
    assert res.success is True
    assert res.operator_role == "ADMIN"
    assert "committed successfully" in res.message


# ============================================================================
# Test 11: Duplicate face collision detection
# ============================================================================
def test_requirement_11_duplicate_face_collision_detected(isolated_service: BiometricEnrollmentService):
    """
    Verifies that if an impostor presents Gowrav's face while enrolling under
    another student's USN (e.g. 4MN24CI001), the system detects the face collision
    and blocks enrollment to prevent biometric impersonation.
    """
    service = isolated_service
    gowrav_face = service.face_provider.enrolled_gallery["4MN24CI014"][0]

    # Impostor attempts to enroll under 4MN24CI001 using Gowrav's face
    res = service.commit_enrollment(
        usn="4MN24CI001",
        email="student02@example.edu",
        name="Student 02",
        embeddings=[gowrav_face.copy(), gowrav_face.copy()],
        operator_id="admin-system",
        operator_role="ADMIN",
    )
    assert res.success is False
    assert res.error_code == EnrollmentErrorCode.DUPLICATE_FACE_COLLISION
    assert "Duplicate face detected" in res.message
    assert res.collision_details is not None
    assert res.collision_details["colliding_student_usn"] == "4MN24CI014"
    assert res.collision_details["similarity_score"] >= 0.99


# ============================================================================
# Test 12: FastAPI REST API Admin-only authorization
# ============================================================================
def test_requirement_12_fastapi_admin_only_endpoints(isolated_service: BiometricEnrollmentService):
    """
    Verifies that FastAPI REST endpoints strictly enforce ADMIN-only authorization
    and reject FACULTY/STUDENT requests with HTTP 403 Forbidden, and missing tokens with HTTP 401.
    """
    from fastapi.testclient import TestClient
    from app.main import app
    from app.api.biometrics import set_enrollment_service
    from app.core.admin_auth import AdminAuthService, set_admin_auth_service

    # Setup mock verifier
    mock_users = {
        "admin-tok": {"user_id": "u1", "email": "admin@mit.edu", "full_name": "Admin User", "role": "ADMIN", "is_active": True},
        "faculty-tok": {"user_id": "u2", "email": "faculty@mit.edu", "full_name": "Faculty User", "role": "FACULTY", "is_active": True},
        "student-tok": {"user_id": "u3", "email": "student@mit.edu", "full_name": "Student User", "role": "STUDENT", "is_active": True},
    }
    auth_svc = AdminAuthService(token_verifier_override=lambda t: mock_users.get(t))
    set_admin_auth_service(auth_svc)

    set_enrollment_service(isolated_service)
    client = TestClient(app)

    # 1. Roster search (accessible for identity discovery)
    search_resp = client.get("/api/v1/biometrics/roster/search?usn=4MN24CI013")
    assert search_resp.status_code == 200
    assert search_resp.json()["student"]["usn"] == "4MN24CI013"

    # 2. No token -> 401
    eval_no_token = client.post(
        "/api/v1/biometrics/evaluate-sample",
        json={"frame_base64": "invalid", "pose_index": 0},
    )
    assert eval_no_token.status_code == 401

    # 3. Evaluate sample: FACULTY token rejected with 403
    eval_faculty = client.post(
        "/api/v1/biometrics/evaluate-sample",
        headers={"Authorization": "Bearer faculty-tok"},
        json={"frame_base64": "invalid", "pose_index": 0},
    )
    assert eval_faculty.status_code == 403

    # 4. Enroll: FACULTY token rejected with 403
    enroll_faculty = client.post(
        "/api/v1/biometrics/enroll",
        headers={"Authorization": "Bearer faculty-tok"},
        json={
            "usn": "4MN24CI013",
            "email": "student13@example.edu",
            "name": "Student 13",
            "embeddings": [[0.1] * 128],
            "operator_role": "ADMIN",  # Spoof attempt
        },
    )
    assert enroll_faculty.status_code == 403

    # 5. Enroll: STUDENT token rejected with 403
    enroll_student = client.post(
        "/api/v1/biometrics/enroll",
        headers={"Authorization": "Bearer student-tok"},
        json={
            "usn": "4MN24CI013",
            "email": "student13@example.edu",
            "name": "Student 13",
            "embeddings": [[0.1] * 128],
        },
    )
    assert enroll_student.status_code == 403

    # 6. Audit Log: FACULTY token rejected with 403
    audit_faculty = client.get("/api/v1/biometrics/audit-log", headers={"Authorization": "Bearer faculty-tok"})
    assert audit_faculty.status_code == 403

    # 7. Audit Log: ADMIN token accepted with 200
    audit_admin = client.get("/api/v1/biometrics/audit-log", headers={"Authorization": "Bearer admin-tok"})
    assert audit_admin.status_code == 200
    assert "total_events" in audit_admin.json()


# ============================================================================
# Test 13: Live Cloud Identity Override, Instant Reload Hook & Proxy Timeouts
# ============================================================================
def test_requirement_13_live_supabase_identity_and_instant_reload(
    isolated_service: BiometricEnrollmentService,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Verifies:
    1) Live Supabase student records override stale static emails during lookup & validation.
    2) Newly added cloud students absent from authoritative-cohort.json can enroll.
    3) _notify_live_kiosk_reload() triggers face_provider.reload_if_changed() immediately.
    """
    import io
    import urllib.request

    from app.api import biometrics as biometrics_api
    from app.api import kiosk as kiosk_api

    class _MockResponse(io.BytesIO):
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _mock_urlopen(req, timeout=2.0):
        url = req.full_url
        if "usn=eq.4MN24CI013" in url:
            payload = [
                {
                    "student_id": "stu-live-013",
                    "usn": "4MN24CI013",
                    "current_semester": 5,
                    "users": {"full_name": "Student 13 Live", "email": "faizan.updated@mit.edu", "is_active": True},
                    "departments": {"name": "CSE (AIML)"},
                }
            ]
        elif "usn=eq.4MN24CI099" in url:
            payload = [
                {
                    "student_id": "stu-new-099",
                    "usn": "4MN24CI099",
                    "current_semester": 5,
                    "users": {"full_name": "New Admin Student", "email": "new.student99@mit.edu", "is_active": True},
                    "departments": {"name": "CSE (AIML)"},
                }
            ]
        else:
            payload = []
        return _MockResponse(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", _mock_urlopen)

    # Edited email in cloud overrides static student13@example.edu
    live_lookup = isolated_service.lookup_student("4MN24CI013", operator_jwt="admin-jwt-tok")
    assert live_lookup is not None
    assert live_lookup.email == "faizan.updated@mit.edu"
    assert live_lookup.name == "Student 13 Live"

    res_updated = isolated_service.verify_student_identity(
        usn="4MN24CI013",
        email="faizan.updated@mit.edu",
        name="Student 13 Live",
        operator_jwt="admin-jwt-tok",
    )
    assert res_updated.is_valid is True

    # Newly added student in Supabase absent from static JSON
    new_lookup = isolated_service.lookup_student("4MN24CI099", operator_jwt="admin-jwt-tok")
    assert new_lookup is not None
    assert new_lookup.name == "New Admin Student"
    res_new = isolated_service.verify_student_identity(
        usn="4MN24CI099",
        email="new.student99@mit.edu",
        name="New Admin Student",
        operator_jwt="admin-jwt-tok",
    )
    assert res_new.is_valid is True

    # Immediate kiosk reload hook notifies active orchestrator without spinning up camera
    reload_calls = {"count": 0}

    class _DummyProvider:
        def reload_if_changed(self):
            reload_calls["count"] += 1
            return True

    class _DummyOrchestrator:
        face_provider = _DummyProvider()

    class _DummyManager:
        orchestrator = _DummyOrchestrator()
        _last_gallery_check_mono = 999.0

    dummy_mgr = _DummyManager()
    monkeypatch.setattr(kiosk_api, "_stream_manager", dummy_mgr)
    biometrics_api._notify_live_kiosk_reload()
    assert reload_calls["count"] == 1
    assert dummy_mgr._last_gallery_check_mono == 0.0


def test_requirement_14_web_proxy_timeout_and_live_user_priority():
    """Ensures Next.js biometrics proxy enforces 25s POST timeout and prioritizes live user email/name."""
    proxy_path = Path("web/src/app/api/v1/biometrics/[...slug]/route.ts")
    text = proxy_path.read_text(encoding="utf-8")
    assert "AbortSignal.timeout(25000)" in text
    assert "candidate.isLoopback ? 2500 : 25000" not in text
    assert "stuUser?.email || bioRow?.student_email" in text
    assert "stuUser?.full_name || bioRow?.student_name" in text
