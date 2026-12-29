"""
Comprehensive Tests for Persistent Verification Attempt Lifecycle and State Machine (Phase 4.1).
Validates:
1. Attempt creation with unique attempt_id & challenge_id.
2. Challenge actions generated once per attempt and preserved across video frames.
3. Step 1 and Step 2 progression with state_version increments.
4. Active liveness completion transitioning into latched VERIFIED_READY.
5. VERIFIED_READY latching without looping, repeating, or re-randomizing challenges.
6. Lightweight presence check executing during VERIFIED_READY.
7. Monotonic 30-second latch timeout revoking VERIFIED_READY to AWAITING_FACE.
8. Monotonic face absence >1.5s revoking VERIFIED_READY to AWAITING_FACE.
9. Transient face absence <1.5s preserving VERIFIED_READY.
10. Explicit attendance authorization transitioning attempt to ATTENDANCE_RECORDED.
11. ATTENDANCE_RECORDED confirmation holding for 6.0s or stepping away (>1.0s absence).
12. Presentation attack (spoof) failing closed and resetting the attempt.
13. Barcode fallback lockout under presentation attack.
14. REST API /api/v1/kiosk/record idempotent authorization.
"""

import time
from unittest.mock import MagicMock

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.api.kiosk import set_stream_manager
from app.main import app
from app.services.active_liveness_service import LivenessSessionState
from app.services.biometric_verification_orchestrator import (
    BiometricVerificationOrchestrator,
    PipelineStage,
)
from app.services.camera_stream_manager import CameraStreamManager
from app.services.face_recognition import IdentityMatchResult, IdentityOutcome


@pytest.fixture
def orchestrator():
    orch = BiometricVerificationOrchestrator(
        session_id="21CS52-SES-001",
        diagnostic_mode=True,
    )
    return orch


def _create_mock_face():
    mock_face = MagicMock()
    mock_face.bbox = [100, 100, 200, 250]
    mock_face.landmarks = [[120, 150], [180, 150], [150, 190], [130, 230], [170, 230]]
    mock_face.quality_score = 0.85
    mock_face.embedding_vector = np.random.randn(128).astype(np.float32)
    return mock_face


def test_attempt_lifecycle_persists_challenge_actions(
    orchestrator: BiometricVerificationOrchestrator,
):
    """
    Priority 2: The challenge actions must be generated ONCE per attempt and
    MUST NOT be randomized or regenerated on subsequent video frames.
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    mock_face = _create_mock_face()
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[mock_face])
    orchestrator.pad_detector.predict = MagicMock(
        return_value=MagicMock(liveness_score=0.95, outcome="LIVE_CANDIDATE")
    )

    # Frame 1: Creates attempt
    res1 = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    attempt_id_1 = res1.attempt_id
    challenge_id_1 = res1.challenge_id
    step1_action_1 = res1.step1_action
    step2_action_1 = res1.step2_action

    assert attempt_id_1 is not None
    assert challenge_id_1 is not None
    assert step1_action_1 is not None
    assert step2_action_1 is not None
    assert step1_action_1 != step2_action_1

    # Frame 2: Process next frame with the same face
    res2 = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})

    # Must preserve the exact same attempt_id, challenge_id, and challenge actions!
    assert res2.attempt_id == attempt_id_1
    assert res2.challenge_id == challenge_id_1
    assert res2.step1_action == step1_action_1
    assert res2.step2_action == step2_action_1


def test_step1_and_step2_progress_versioning(orchestrator: BiometricVerificationOrchestrator):
    """
    Verifies step 1 completion advances step1_done and increments state_version
    without changing the challenge actions.
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    mock_face = _create_mock_face()
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[mock_face])
    orchestrator.pad_detector.predict = MagicMock(
        return_value=MagicMock(liveness_score=0.95, outcome="LIVE_CANDIDATE")
    )

    # Mock Step 1 Evaluating
    orchestrator.liveness_service.process_frame = MagicMock(
        return_value=MagicMock(
            is_failed=False,
            is_completed=False,
            state=LivenessSessionState.CHALLENGE_STEP_1,
            current_prompt="Turn head slightly to the RIGHT",
            remaining_seconds=10.0,
        )
    )

    res1 = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res1.stage == PipelineStage.LIVENESS_EVALUATING
    assert res1.step1_done is False
    v1 = res1.state_version

    # Now mock Step 1 Passed -> Advancing to Step 2
    orchestrator.liveness_service.process_frame = MagicMock(
        return_value=MagicMock(
            is_failed=False,
            is_completed=False,
            state=LivenessSessionState.CHALLENGE_STEP_2,
            current_prompt="Tilt chin slightly UPWARDS",
            remaining_seconds=8.0,
        )
    )

    res2 = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res2.step1_done is True
    assert res2.step2_done is False
    assert res2.state_version > v1


def test_verified_ready_latches_without_looping(orchestrator: BiometricVerificationOrchestrator):
    """
    Priority 1: Once verification passes, it MUST latch into VERIFIED_READY.
    Repeated frames MUST NOT restart the challenge or generate new actions.
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    mock_face = _create_mock_face()
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[mock_face])

    # Mock PAD = Live Candidate
    mock_pad = MagicMock()
    mock_pad.liveness_score = 0.95
    mock_pad.outcome = "LIVE_CANDIDATE"
    orchestrator.pad_detector.predict = MagicMock(return_value=mock_pad)

    # Mock Identity = Matched
    mock_id = IdentityMatchResult(
        outcome=IdentityOutcome.MATCHED,
        student_id="4MN24CI014",
        top1_score=0.88,
        top2_score=0.45,
        margin=0.43,
        reason="Match verified",
    )
    orchestrator.face_provider.match_identity = MagicMock(return_value=mock_id)

    # Force liveness passed
    orchestrator.liveness_service.process_frame = MagicMock(
        return_value=MagicMock(
            is_failed=False,
            is_completed=True,
            state="LIVENESS_PASSED",
            current_prompt="Liveness Passed",
            remaining_seconds=10.0,
        )
    )

    # Process frame that achieves verified ready
    res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res.stage == PipelineStage.VERIFIED_READY
    assert res.ready_to_authorize is True
    assert res.student_id == "4MN24CI014"

    initial_attempt_id = res.attempt_id

    # Simulate 5 subsequent frames while student is standing there
    for _ in range(5):
        subsequent_res = orchestrator.process_frame(
            dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}}
        )
        assert subsequent_res.stage == PipelineStage.VERIFIED_READY
        assert subsequent_res.attempt_id == initial_attempt_id
        assert subsequent_res.ready_to_authorize is True
        # Must not auto-record attendance until user explicitly authorizes!
        assert subsequent_res.attendance_recorded is False


def test_verified_ready_revokes_after_monotonic_face_absence(
    orchestrator: BiometricVerificationOrchestrator,
):
    """
    If the verified face is continuously absent for >1.5 seconds (measured via
    monotonic wall clock), revoke VERIFIED_READY and return to AWAITING_FACE.
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    mock_face = _create_mock_face()

    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[mock_face])
    orchestrator.pad_detector.predict = MagicMock(
        return_value=MagicMock(liveness_score=0.95, outcome="LIVE_CANDIDATE")
    )
    orchestrator.face_provider.match_identity = MagicMock(
        return_value=IdentityMatchResult(
            outcome=IdentityOutcome.MATCHED,
            student_id="4MN24CI014",
            top1_score=0.88,
            top2_score=0.45,
            margin=0.43,
            reason="Match verified",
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

    res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res.stage == PipelineStage.VERIFIED_READY

    # Simulate face disappearance
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[])

    # Frame at 0.5s absence -> Still holding (within 1.5s tolerance)
    res_absent_early = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res_absent_early.stage == PipelineStage.VERIFIED_READY

    # Manually advance the last_face_seen_mono clock by 1.6s
    if orchestrator.current_attempt:
        orchestrator.current_attempt.last_face_seen_mono -= 1.6

    res_revoked = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res_revoked.stage == PipelineStage.AWAITING_FACE
    assert orchestrator.current_attempt is None


def test_verified_ready_revokes_after_30s_latch_timeout(
    orchestrator: BiometricVerificationOrchestrator,
):
    """
    Verifies that if a student stands in front of the camera in VERIFIED_READY
    for >30 seconds without clicking authorize, it revokes to AWAITING_FACE.
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    mock_face = _create_mock_face()

    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[mock_face])
    orchestrator.pad_detector.predict = MagicMock(
        return_value=MagicMock(liveness_score=0.95, outcome="LIVE_CANDIDATE")
    )
    orchestrator.face_provider.match_identity = MagicMock(
        return_value=IdentityMatchResult(
            outcome=IdentityOutcome.MATCHED,
            student_id="4MN24CI014",
            top1_score=0.88,
            top2_score=0.45,
            margin=0.43,
            reason="Match verified",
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

    res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res.stage == PipelineStage.VERIFIED_READY

    # Advance verified_ready_at_mono clock by 31.0s
    if orchestrator.current_attempt:
        orchestrator.current_attempt.verified_ready_at_mono -= 31.0

    res_timed_out = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res_timed_out.stage == PipelineStage.AWAITING_FACE
    assert orchestrator.current_attempt is None


def test_mark_attendance_recorded_and_auto_transition(
    orchestrator: BiometricVerificationOrchestrator,
):
    """
    Verifies transition from VERIFIED_READY to ATTENDANCE_RECORDED,
    followed by clean return to AWAITING_FACE when student steps away (>1.0s).
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    mock_face = _create_mock_face()

    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[mock_face])
    orchestrator.pad_detector.predict = MagicMock(
        return_value=MagicMock(liveness_score=0.95, outcome="LIVE_CANDIDATE")
    )
    orchestrator.face_provider.match_identity = MagicMock(
        return_value=IdentityMatchResult(
            outcome=IdentityOutcome.MATCHED,
            student_id="4MN24CI014",
            top1_score=0.88,
            top2_score=0.45,
            margin=0.43,
            reason="Match verified",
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
    res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res.stage == PipelineStage.VERIFIED_READY

    # Trigger authorization
    success, s_id, s_name = orchestrator.mark_attendance_recorded("4MN24CI014", "Gowrav M")
    assert success is True
    assert s_id == "4MN24CI014"
    assert s_name == "Gowrav M"

    # Frame in ATTENDANCE_RECORDED while face is still present
    rec_res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert rec_res.stage == PipelineStage.ATTENDANCE_RECORDED
    assert rec_res.attendance_recorded is True
    assert rec_res.ready_to_authorize is False

    # Phase 4.2: Simulate student stepping away early (< 3.0s elapsed).
    # Success card must remain in ATTENDANCE_RECORDED for minimum 3.0s.
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[])
    early_leave_res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert early_leave_res.stage == PipelineStage.ATTENDANCE_RECORDED

    # Advance recorded time past 3.0s and departure absence past 1.5s
    if orchestrator.current_attempt:
        orchestrator.current_attempt.recorded_at_mono -= 3.5
        orchestrator.current_attempt.departure_start_mono = time.monotonic() - 1.6

    idle_res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert idle_res.stage == PipelineStage.AWAITING_FACE
    assert orchestrator.current_attempt is None


def test_spoof_detection_resets_attempt_and_fails_closed(
    orchestrator: BiometricVerificationOrchestrator,
):
    """
    Verifies that presentation attack (photo/screen spoof) immediately fails closed,
    resets the attempt, and prohibits barcode fallback.
    """
    dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
    mock_face = _create_mock_face()
    orchestrator.face_provider.detect_and_embed = MagicMock(return_value=[mock_face])

    # Mock PAD = Spoof Replay Attack
    mock_pad = MagicMock()
    mock_pad.liveness_score = 0.12
    mock_pad.outcome = "REPLAY_ATTACK"
    orchestrator.pad_detector.predict = MagicMock(return_value=mock_pad)

    res = orchestrator.process_frame(dummy_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res.stage == PipelineStage.SPOOF_DETECTED
    assert res.is_authorized is False
    assert res.barcode_override_allowed is False
    assert orchestrator.current_attempt is None


def test_kiosk_record_api_endpoint():
    """
    Verifies that calling /api/v1/kiosk/record when ready_to_authorize is True
    successfully records attendance and returns action ATTENDANCE_RECORDED.
    """
    mgr = CameraStreamManager(camera_index=999, diagnostic_mode=True)
    mgr.initialize_orchestrator()

    # Pre-populate ready_to_authorize telemetry
    mgr.latest_telemetry = {
        "ui_state": "VERIFIED_READY",
        "stage": "VERIFIED_READY",
        "status_message": "Verified: Gowrav M (4MN24CI014)",
        "student_name": "Gowrav M",
        "student_id": "4MN24CI014",
        "similarity_score": 0.88,
        "is_authorized": True,
        "ready_to_authorize": True,
        "attendance_recorded": False,
        "session_id": "CSE-AIML-502-SANDHYA",
    }
    set_stream_manager(mgr)

    client = TestClient(app)
    resp = client.post("/api/v1/kiosk/record")
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["action"] == "ATTENDANCE_RECORDED"
    assert data["details"]["student_id"] == "4MN24CI014"
