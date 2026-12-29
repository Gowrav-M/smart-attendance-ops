"""
Automated Tests for Active Randomized Liveness Challenge Service.
Verifies geometric yaw/pitch ratio computations, 2-step challenge progression, and timeout expiry.
"""

from app.services.active_liveness_service import (
    ActiveLivenessService,
    ChallengeAction,
    LivenessSessionState,
)


def _generate_landmarks(yaw_shift: float = 0.0, pitch_shift: float = 0.0) -> list[list[float]]:
    """Helper to synthesize 5 facial landmarks with specific head pose offsets."""
    eye_y = 100.0
    mouth_y = 180.0
    re = [80.0, eye_y]
    le = [140.0, eye_y]
    eye_mid_x = 110.0
    d_eyes = 60.0

    # Nose x shifted by yaw_shift * d_eyes
    nose_x = eye_mid_x + (yaw_shift * d_eyes)
    # Nose y shifted by pitch_shift * (mouth_y - eye_y)
    nose_y = eye_y + (0.58 + pitch_shift) * (mouth_y - eye_y)

    rm = [85.0, mouth_y]
    lm = [135.0, mouth_y]

    return [re, le, [nose_x, nose_y], rm, lm]


def test_head_pose_ratio_calculations():
    """Verifies that normalized yaw and pitch correctly reflect 3D head rotation."""
    # Neutral pose
    neutral_lm = _generate_landmarks(yaw_shift=0.0, pitch_shift=0.0)
    yaw, pitch = ActiveLivenessService.compute_head_pose_ratios(neutral_lm)
    assert abs(yaw) < 0.05
    assert 0.50 <= pitch <= 0.65

    # Left turn (yaw > 0)
    left_lm = _generate_landmarks(yaw_shift=0.15, pitch_shift=0.0)
    yaw_left, _ = ActiveLivenessService.compute_head_pose_ratios(left_lm)
    assert yaw_left > 0.10

    # Right turn (yaw < 0)
    right_lm = _generate_landmarks(yaw_shift=-0.15, pitch_shift=0.0)
    yaw_right, _ = ActiveLivenessService.compute_head_pose_ratios(right_lm)
    assert yaw_right < -0.10

    # Tilt Up (pitch < 0.50)
    up_lm = _generate_landmarks(yaw_shift=0.0, pitch_shift=-0.15)
    _, pitch_up = ActiveLivenessService.compute_head_pose_ratios(up_lm)
    assert pitch_up < 0.50

    # Tilt Down (pitch > 0.70)
    down_lm = _generate_landmarks(yaw_shift=0.0, pitch_shift=0.15)
    _, pitch_down = ActiveLivenessService.compute_head_pose_ratios(down_lm)
    assert pitch_down > 0.70


def test_two_step_chained_challenge_success():
    """Verifies complete progression through Step 1 and Step 2 to LIVENESS_PASSED."""
    service = ActiveLivenessService(timeout_seconds=5.0, hold_frames=2)
    service.step1 = ChallengeAction.TURN_LEFT
    service.step2 = ChallengeAction.TILT_UP

    # 1. Initialize with neutral face
    neutral_lm = _generate_landmarks(0.0, 0.0)
    for _ in range(2):
        res = service.process_frame(neutral_lm)
    assert service.state == LivenessSessionState.CHALLENGE_STEP_1

    # 2. Perform Step 1 (Turn Left)
    left_lm = _generate_landmarks(0.15, 0.0)
    for _ in range(2):
        res = service.process_frame(left_lm)
    assert service.state == LivenessSessionState.STEP_1_PASSED

    # Next frame transitions to Step 2
    res = service.process_frame(left_lm)
    assert service.state == LivenessSessionState.CHALLENGE_STEP_2

    # 3. Perform Step 2 (Tilt Up)
    up_lm = _generate_landmarks(0.0, -0.15)
    for _ in range(2):
        res = service.process_frame(up_lm)
    assert service.state == LivenessSessionState.LIVENESS_PASSED
    assert res.is_completed is True
    assert res.is_failed is False


def test_liveness_timeout_failure():
    """Verifies that exceeding session expiry triggers TIMEOUT state and fails closed."""
    service = ActiveLivenessService(timeout_seconds=0.01, hold_frames=2)
    # Artificial time advance
    service.session_start_time = 0.0

    neutral_lm = _generate_landmarks(0.0, 0.0)
    res = service.process_frame(neutral_lm)
    assert res.state == LivenessSessionState.TIMEOUT
    assert res.is_failed is True
    assert res.is_completed is False
