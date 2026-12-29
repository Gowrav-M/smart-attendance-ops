"""
Phase 4.2 Comprehensive Test Suite:
- ATTENDANCE_RECORDED Lifecycle (Min 3.0s, Max 6.0s, departure confirmation, WAITING_FOR_NEXT_STUDENT).
- Multi-Person Clear-Camera Alert & Departure Timer Reset.
- Hybrid Identity Continuity during VERIFIED_READY (YuNet tracking, 500ms periodic SFace, IoU/displacement trigger).
- Immediate revocation on multiple faces or identity mismatch.
- Challenge pool audit (Strict exclusion of BLINK, only head pose actions).
- Hardened /api/v1/kiosk/record endpoint independent multi-gate validation.
"""

import time
from unittest.mock import MagicMock

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.api.kiosk import set_stream_manager
from app.main import app
from app.services.active_liveness_service import ActiveLivenessService, ChallengeAction
from app.services.biometric_verification_orchestrator import (
    BiometricVerificationOrchestrator,
    PipelineStage,
    VerificationAttempt,
)
from app.services.camera_stream_manager import CameraStreamManager
from app.services.face_recognition import IdentityMatchResult, IdentityOutcome


def _create_mock_face(bbox: list[int] | None = None) -> MagicMock:
    mock_face = MagicMock()
    mock_face.bbox = bbox or [100, 100, 120, 150]
    mock_face.confidence = 0.98
    mock_face.quality_score = 0.88
    mock_face.landmarks = np.array(
        [[130, 140], [170, 140], [150, 170], [135, 200], [165, 200]],
        dtype=np.float32,
    )
    mock_face.embedding_vector = np.ones(128, dtype=np.float32)
    mock_face.aligned_chip = np.zeros((112, 112, 3), dtype=np.uint8)
    return mock_face


@pytest.fixture
def orchestrator():
    orch = BiometricVerificationOrchestrator(
        session_id="21CS52-SES-001",
        diagnostic_mode=True,
    )
    orch.pad_detector.predict = MagicMock(
        return_value=MagicMock(liveness_score=0.96, outcome="LIVE_CANDIDATE")
    )
    return orch


# ============================================================================
# 1. ATTENDANCE_RECORDED LIFECYCLE & DEPARTURE TESTS
# ============================================================================
def test_recorded_minimum_3s_display(orchestrator: BiometricVerificationOrchestrator):
    """
    Verifies that ATTENDANCE_RECORDED holds for at least 3.0s, even if the student
    leaves before 3.0s has elapsed.
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    mock_face = _create_mock_face()
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[mock_face])
    orchestrator.face_provider.match_identity = MagicMock(
        return_value=IdentityMatchResult(
            outcome=IdentityOutcome.MATCHED,
            student_id="4MN24CI014",
            top1_score=0.90,
            top2_score=0.40,
            margin=0.50,
            reason="Verified",
        )
    )
    orchestrator.liveness_service.process_frame = MagicMock(
        return_value=MagicMock(
            is_failed=False,
            is_completed=True,
            state="LIVENESS_PASSED",
            current_prompt="Liveness Passed",
            remaining_seconds=10.0,
        )
    )

    # Establish VERIFIED_READY
    orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    orchestrator.mark_attendance_recorded("4MN24CI014", "Gowrav M")

    # Student immediately steps away (zero faces detected) at t = 0.5s after recording
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[])
    res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})

    assert res.stage == PipelineStage.ATTENDANCE_RECORDED
    assert res.attendance_recorded is True
    assert orchestrator.current_attempt is not None


def test_recorded_lingering_transitions_to_waiting_for_next(
    orchestrator: BiometricVerificationOrchestrator,
):
    """
    Verifies that if student lingers past 6.0s, the system transitions to
    WAITING_FOR_NEXT_STUDENT instead of resetting directly to IDLE while student is present.
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    mock_face = _create_mock_face()
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[mock_face])
    orchestrator.face_provider.match_identity = MagicMock(
        return_value=IdentityMatchResult(
            outcome=IdentityOutcome.MATCHED,
            student_id="4MN24CI014",
            top1_score=0.90,
            top2_score=0.40,
            margin=0.50,
            reason="Verified",
        )
    )
    orchestrator.liveness_service.process_frame = MagicMock(
        return_value=MagicMock(
            is_failed=False,
            is_completed=True,
            state="LIVENESS_PASSED",
            current_prompt="Liveness Passed",
            remaining_seconds=10.0,
        )
    )

    orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    orchestrator.mark_attendance_recorded("4MN24CI014", "Gowrav M")

    # Fast-forward recorded_at_mono past 6.0s while face remains in camera view
    assert orchestrator.current_attempt is not None
    orchestrator.current_attempt.recorded_at_mono = time.monotonic() - 6.5

    res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res.stage == PipelineStage.WAITING_FOR_NEXT_STUDENT
    assert orchestrator.current_attempt.is_waiting_for_next is True


def test_waiting_next_requires_1_5s_continuous_zero_faces(
    orchestrator: BiometricVerificationOrchestrator,
):
    """
    Verifies that returning to IDLE from WAITING_FOR_NEXT_STUDENT requires
    continuous absence of faces for at least 1.5s.
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    mock_face = _create_mock_face()
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[mock_face])

    attempt = VerificationAttempt(
        attempt_id="att-test-01",
        challenge_id="chal-test-01",
        session_id="21CS52-SES-001",
        created_at_mono=time.monotonic() - 10.0,
        last_face_seen_mono=time.monotonic(),
        step1_action=ChallengeAction.TURN_LEFT,
        step2_action=ChallengeAction.TILT_UP,
        is_verified_ready=True,
        is_attendance_recorded=True,
        recorded_at_mono=time.monotonic() - 7.0,
        is_waiting_for_next=True,
        student_id="4MN24CI014",
        student_name="Gowrav M",
    )
    orchestrator.current_attempt = attempt

    # Frame 1: Face absent, departure timer begins
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[])
    res1 = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res1.stage == PipelineStage.WAITING_FOR_NEXT_STUDENT
    assert attempt.departure_start_mono is not None

    # Advance timer by only 1.0s (less than 1.5s required)
    attempt.departure_start_mono = time.monotonic() - 1.0
    res2 = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res2.stage == PipelineStage.WAITING_FOR_NEXT_STUDENT

    # Face reappears briefly at t = 1.2s -> Departure timer must reset!
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[mock_face])
    res3 = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res3.stage == PipelineStage.WAITING_FOR_NEXT_STUDENT
    assert attempt.departure_start_mono is None

    # Face leaves again, now let 1.6s elapse continuously
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[])
    orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    attempt.departure_start_mono = time.monotonic() - 1.6

    res4 = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res4.stage == PipelineStage.AWAITING_FACE
    assert orchestrator.current_attempt is None


def test_waiting_next_multiple_people_warning_and_timer_reset(
    orchestrator: BiometricVerificationOrchestrator,
):
    """
    Verifies that multiple faces detected during WAITING_FOR_NEXT_STUDENT trigger
    the camera-clear warning and immediately reset the departure timer.
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    face1 = _create_mock_face([100, 100, 80, 100])
    face2 = _create_mock_face([300, 100, 80, 100])

    attempt = VerificationAttempt(
        attempt_id="att-test-multi",
        challenge_id="chal-test-multi",
        session_id="21CS52-SES-001",
        created_at_mono=time.monotonic() - 10.0,
        last_face_seen_mono=time.monotonic(),
        step1_action=ChallengeAction.TURN_LEFT,
        step2_action=ChallengeAction.TILT_UP,
        is_verified_ready=True,
        is_attendance_recorded=True,
        recorded_at_mono=time.monotonic() - 7.0,
        is_waiting_for_next=True,
        departure_start_mono=time.monotonic() - 1.2,
        student_id="4MN24CI014",
        student_name="Gowrav M",
    )
    orchestrator.current_attempt = attempt

    # Present multiple faces
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[face1, face2])
    res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})

    assert res.stage == PipelineStage.WAITING_FOR_NEXT_STUDENT
    assert "Multiple people detected" in res.status_message
    assert attempt.departure_start_mono is None  # Paused / reset


# ============================================================================
# 2. HYBRID IDENTITY CONTINUITY TESTS (VERIFIED_READY)
# ============================================================================
def test_bbox_metrics_normalized_displacement_and_iou():
    """Verifies IoU and normalized centroid displacement calculations."""
    box_a = [100, 100, 100, 100]
    # Identical box
    iou_same, d_norm_same = BiometricVerificationOrchestrator.compute_bbox_metrics(box_a, box_a)
    assert iou_same == pytest.approx(1.0)
    assert d_norm_same == pytest.approx(0.0)

    # Displaced by 10% width and 10% height
    box_b = [110, 110, 100, 100]
    iou_shift, d_norm_shift = BiometricVerificationOrchestrator.compute_bbox_metrics(box_a, box_b)
    assert iou_shift < 1.0
    assert d_norm_shift == pytest.approx(np.sqrt(0.1**2 + 0.1**2), abs=1e-3)


def test_verified_ready_multiple_faces_revokes_immediately(
    orchestrator: BiometricVerificationOrchestrator,
):
    """
    Decision 1: If multiple faces are detected during VERIFIED_READY, immediately
    revoke authorization latch and invalidate attempt.
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    face1 = _create_mock_face([100, 100, 80, 100])
    face2 = _create_mock_face([300, 100, 80, 100])

    attempt = VerificationAttempt(
        attempt_id="att-vr-multi",
        challenge_id="chal-vr-multi",
        session_id="21CS52-SES-001",
        created_at_mono=time.monotonic() - 5.0,
        last_face_seen_mono=time.monotonic(),
        step1_action=ChallengeAction.TURN_LEFT,
        step2_action=ChallengeAction.TILT_UP,
        is_verified_ready=True,
        verified_ready_at_mono=time.monotonic(),
        student_id="4MN24CI014",
        student_name="Gowrav M",
        face_bbox=[100, 100, 80, 100],
    )
    orchestrator.current_attempt = attempt

    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[face1, face2])
    res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})

    # Latch must be immediately revoked
    assert res.stage == PipelineStage.AWAITING_FACE
    assert "revoked" in res.status_message.lower()
    assert orchestrator.current_attempt is None


def test_verified_ready_identity_mismatch_revokes_immediately(
    orchestrator: BiometricVerificationOrchestrator,
):
    """
    Decision 1: If identity re-verification yields a different student or ambiguity,
    immediately revoke the authorization latch.
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    face = _create_mock_face([100, 100, 80, 100])

    attempt = VerificationAttempt(
        attempt_id="att-vr-mismatch",
        challenge_id="chal-vr-mismatch",
        session_id="21CS52-SES-001",
        created_at_mono=time.monotonic() - 5.0,
        last_face_seen_mono=time.monotonic(),
        step1_action=ChallengeAction.TURN_LEFT,
        step2_action=ChallengeAction.TILT_UP,
        is_verified_ready=True,
        verified_ready_at_mono=time.monotonic(),
        last_sface_check_mono=time.monotonic() - 0.6,  # > 500ms -> SFace triggers
        student_id="4MN24CI014",
        student_name="Gowrav M",
        face_bbox=[100, 100, 80, 100],
    )
    orchestrator.current_attempt = attempt

    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[face])
    # Different person walks up
    orchestrator.face_provider.match_identity = MagicMock(
        return_value=IdentityMatchResult(
            outcome=IdentityOutcome.MATCHED,
            student_id="4MN24CI999",  # Different student!
            top1_score=0.92,
            top2_score=0.40,
            margin=0.52,
            reason="Different student",
        )
    )

    res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res.stage == PipelineStage.AWAITING_FACE
    assert "revoked" in res.status_message.lower()
    assert orchestrator.current_attempt is None


def test_verified_ready_bbox_movement_triggers_continuity_recheck(
    orchestrator: BiometricVerificationOrchestrator,
):
    """
    Verifies that significant movement (IoU < 0.80 or d_norm > 0.20) triggers
    immediate SFace re-verification even if 500ms has not yet elapsed.
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    # Face suddenly shifts by 40 pixels (40% of 100px width -> d_norm = 0.40 > 0.20)
    shifted_face = _create_mock_face([140, 100, 100, 100])

    attempt = VerificationAttempt(
        attempt_id="att-vr-move",
        challenge_id="chal-vr-move",
        session_id="21CS52-SES-001",
        created_at_mono=time.monotonic() - 5.0,
        last_face_seen_mono=time.monotonic(),
        step1_action=ChallengeAction.TURN_LEFT,
        step2_action=ChallengeAction.TILT_UP,
        is_verified_ready=True,
        verified_ready_at_mono=time.monotonic(),
        last_sface_check_mono=time.monotonic() - 0.2,  # Only 200ms ago (< 500ms)
        student_id="4MN24CI014",
        student_name="Gowrav M",
        face_bbox=[100, 100, 100, 100],
    )
    orchestrator.current_attempt = attempt

    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[shifted_face])
    sface_mock = MagicMock(
        return_value=IdentityMatchResult(
            outcome=IdentityOutcome.MATCHED,
            student_id="4MN24CI014",
            top1_score=0.89,
            top2_score=0.42,
            margin=0.47,
            reason="Re-verified on motion",
        )
    )
    orchestrator.face_provider.match_identity = sface_mock

    res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res.stage == PipelineStage.VERIFIED_READY
    # Motion triggered SFace re-verification!
    sface_mock.assert_called_once()


# ============================================================================
# 3. ACTIVE LIVENESS CHALLENGE POOL AUDIT TESTS
# ============================================================================
def test_liveness_pool_excludes_blink():
    """
    Decision 3: BLINK is retired from active challenge generation.
    Only the 4 validated head-pose actions are permitted in the active pool.
    """
    service = ActiveLivenessService()
    pool = service.CHALLENGE_ACTIONS

    # Must contain exactly the 4 validated actions
    expected = {
        ChallengeAction.TURN_LEFT,
        ChallengeAction.TURN_RIGHT,
        ChallengeAction.TILT_UP,
        ChallengeAction.TILT_DOWN,
    }
    assert set(pool) == expected
    assert ChallengeAction.BLINK_DEFERRED not in pool

    # Sample 100 challenges; none should ever be BLINK
    for _ in range(100):
        step1, step2 = service.generate_two_step_challenge()
        assert step1 in expected
        assert step2 in expected
        assert step1 != step2


# ============================================================================
# 4. HARDENED AUTHORIZATION ENDPOINT (/api/v1/kiosk/record) TESTS
# ============================================================================
def test_record_endpoint_session_status_validation():
    """Verifies that /record fails closed if academic session is not IN_PROGRESS."""
    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=True)
    mgr.session_status = "COMPLETED"  # Class has ended
    set_stream_manager(mgr)

    client = TestClient(app)
    resp = client.post("/api/v1/kiosk/record")
    assert resp.status_code == 400
    assert "must be IN_PROGRESS" in resp.json()["detail"]


def test_record_endpoint_face_absence_loss_of_continuity():
    """Verifies that /record rejects if face has been absent for > 1.5s."""
    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=True)
    mgr.initialize_orchestrator()
    mgr.session_status = "IN_PROGRESS"

    attempt = VerificationAttempt(
        attempt_id="att-rec-absent",
        challenge_id="chal-rec-absent",
        session_id="CSE-AIML-502-SANDHYA",
        created_at_mono=time.monotonic() - 5.0,
        last_face_seen_mono=time.monotonic() - 1.8,  # > 1.5s absence
        step1_action=ChallengeAction.TURN_LEFT,
        step2_action=ChallengeAction.TILT_UP,
        is_verified_ready=True,
        verified_ready_at_mono=time.monotonic() - 2.0,
        student_id="4MN24CI014",
        student_name="Gowrav M",
    )
    assert mgr.orchestrator is not None
    mgr.orchestrator.current_attempt = attempt
    set_stream_manager(mgr)

    client = TestClient(app)
    resp = client.post("/api/v1/kiosk/record")
    assert resp.status_code == 400
    assert "Identity continuity lost" in resp.json()["detail"]


def test_record_endpoint_latch_expiry():
    """Verifies that /record rejects if authorization latch has expired (> 30.0s)."""
    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=True)
    mgr.initialize_orchestrator()
    mgr.session_status = "IN_PROGRESS"

    attempt = VerificationAttempt(
        attempt_id="att-rec-exp",
        challenge_id="chal-rec-exp",
        session_id="CSE-AIML-502-SANDHYA",
        created_at_mono=time.monotonic() - 40.0,
        last_face_seen_mono=time.monotonic() - 0.2,
        step1_action=ChallengeAction.TURN_LEFT,
        step2_action=ChallengeAction.TILT_UP,
        is_verified_ready=True,
        verified_ready_at_mono=time.monotonic() - 31.0,  # > 30.0s latch expired
        student_id="4MN24CI014",
        student_name="Gowrav M",
    )
    assert mgr.orchestrator is not None
    mgr.orchestrator.current_attempt = attempt
    set_stream_manager(mgr)

    client = TestClient(app)
    resp = client.post("/api/v1/kiosk/record")
    assert resp.status_code == 400
    assert "latch expired" in resp.json()["detail"].lower()


def test_record_endpoint_parameter_mismatch_rejections():
    """Verifies that /record rejects mismatched attempt_id, challenge_id, student_id, or session_id."""
    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=True)
    mgr.initialize_orchestrator()
    mgr.session_status = "IN_PROGRESS"

    attempt = VerificationAttempt(
        attempt_id="att-valid-123",
        challenge_id="chal-valid-456",
        session_id="CSE-AIML-502-SANDHYA",
        created_at_mono=time.monotonic() - 5.0,
        last_face_seen_mono=time.monotonic() - 0.1,
        step1_action=ChallengeAction.TURN_LEFT,
        step2_action=ChallengeAction.TILT_UP,
        is_verified_ready=True,
        verified_ready_at_mono=time.monotonic() - 2.0,
        student_id="4MN24CI014",
        student_name="Gowrav M",
    )
    assert mgr.orchestrator is not None
    mgr.orchestrator.current_attempt = attempt
    set_stream_manager(mgr)

    client = TestClient(app)

    # 1. Attempt ID mismatch
    bad_att = client.post(
        "/api/v1/kiosk/record",
        json={
            "attempt_id": "att-wrong",
            "challenge_id": "chal-valid-456",
            "student_id": "4MN24CI014",
        },
    )
    assert bad_att.status_code == 400
    assert "Attempt ID mismatch" in bad_att.json()["detail"]

    # 2. Challenge ID mismatch
    bad_chal = client.post(
        "/api/v1/kiosk/record",
        json={
            "attempt_id": "att-valid-123",
            "challenge_id": "chal-wrong",
            "student_id": "4MN24CI014",
        },
    )
    assert bad_chal.status_code == 400
    assert "Challenge ID mismatch" in bad_chal.json()["detail"]

    # 3. Student ID mismatch
    bad_stud = client.post(
        "/api/v1/kiosk/record",
        json={
            "attempt_id": "att-valid-123",
            "challenge_id": "chal-valid-456",
            "student_id": "4MN24CI999",
        },
    )
    assert bad_stud.status_code == 400
    assert "Student ID mismatch" in bad_stud.json()["detail"]

    # 4. Session ID mismatch
    bad_ses = client.post(
        "/api/v1/kiosk/record",
        json={"attempt_id": "att-valid-123", "session_id": "WRONG-SESSION"},
    )
    assert bad_ses.status_code == 400
    assert "Session ID mismatch" in bad_ses.json()["detail"]


def test_record_endpoint_authorized_success():
    """Verifies that /record succeeds with valid matching credentials and state."""
    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=True)
    mgr.initialize_orchestrator()
    mgr.session_status = "IN_PROGRESS"

    attempt = VerificationAttempt(
        attempt_id="att-auth-999",
        challenge_id="chal-auth-888",
        session_id="CSE-AIML-502-SANDHYA",
        created_at_mono=time.monotonic() - 5.0,
        last_face_seen_mono=time.monotonic() - 0.1,
        step1_action=ChallengeAction.TURN_LEFT,
        step2_action=ChallengeAction.TILT_UP,
        is_verified_ready=True,
        verified_ready_at_mono=time.monotonic() - 1.0,
        student_id="4MN24CI014",
        student_name="Gowrav M",
        similarity_score=0.91,
    )
    assert mgr.orchestrator is not None
    mgr.orchestrator.current_attempt = attempt
    set_stream_manager(mgr)

    client = TestClient(app)
    req_body = {
        "attempt_id": "att-auth-999",
        "challenge_id": "chal-auth-888",
        "student_id": "4MN24CI014",
        "session_id": "CSE-AIML-502-SANDHYA",
    }
    resp = client.post("/api/v1/kiosk/record", json=req_body)
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["action"] == "ATTENDANCE_RECORDED"
    assert data["details"]["student_id"] == "4MN24CI014"
    assert attempt.is_attendance_recorded is True
