"""
Active Randomized Challenge-Response Liveness Service.
Generates and evaluates randomized multi-step interactive challenges (Head Yaw, Pitch, Blink)
using YuNet 5-point facial landmarks and eye gradient analysis to defend against static photos, prints, and video replays.
"""

import random
import time
from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar

import cv2
import numpy as np


class ChallengeAction(StrEnum):
    TURN_LEFT = "TURN_LEFT"  # Rotate head ~10-15 deg to subject's left
    TURN_RIGHT = "TURN_RIGHT"  # Rotate head ~10-15 deg to subject's right
    TILT_UP = "TILT_UP"  # Tilt chin upwards ~8-10 deg
    TILT_DOWN = "TILT_DOWN"  # Tilt chin downwards ~8-10 deg (gentle nod)
    # BLINK is explicitly DEFERRED in Phase 4.2 pending dedicated neural eye-mesh integration.
    BLINK_DEFERRED = "BLINK_DEFERRED"


ACTION_DESCRIPTIONS = {
    ChallengeAction.TURN_LEFT: "Turn head slightly to the LEFT <-",
    ChallengeAction.TURN_RIGHT: "Turn head slightly to the RIGHT ->",
    ChallengeAction.TILT_UP: "Tilt chin slightly UPWARDS ^",
    ChallengeAction.TILT_DOWN: "Tilt chin slightly DOWNWARDS v (gentle nod)",
}

NATURAL_ACTION_DESCRIPTIONS = {
    ChallengeAction.TURN_LEFT: "Please turn your head slightly to your left",
    ChallengeAction.TURN_RIGHT: "Please turn your head slightly to your right",
    ChallengeAction.TILT_UP: "Please look slightly upward",
    ChallengeAction.TILT_DOWN: "Please nod your head slightly downward",
}


class LivenessSessionState(StrEnum):
    AWAITING_NEUTRAL = "AWAITING_NEUTRAL"
    CHALLENGE_STEP_1 = "CHALLENGE_STEP_1"
    STEP_1_PASSED = "STEP_1_PASSED"
    CHALLENGE_STEP_2 = "CHALLENGE_STEP_2"
    LIVENESS_PASSED = "LIVENESS_PASSED"
    LIVENESS_FAILED = "LIVENESS_FAILED"
    TIMEOUT = "TIMEOUT"


@dataclass
class LivenessEvaluationResult:
    state: LivenessSessionState
    current_prompt: str
    remaining_seconds: float
    yaw_ratio: float
    pitch_ratio: float
    step1_action: ChallengeAction
    step2_action: ChallengeAction
    is_completed: bool
    is_failed: bool


class ActiveLivenessService:
    """
    Manages active challenge-response sessions with randomized 2-step sequences.
    Evaluates dynamic 3D landmark parallax relative to the subject's personal resting baseline.
    Strictly restricted in Phase 4.2 to 4 validated head-pose actions.
    """

    CHALLENGE_ACTIONS: ClassVar[list[ChallengeAction]] = [
        ChallengeAction.TURN_LEFT,
        ChallengeAction.TURN_RIGHT,
        ChallengeAction.TILT_UP,
        ChallengeAction.TILT_DOWN,
    ]
    FAST_YAW_ACTIONS: ClassVar[list[ChallengeAction]] = [
        ChallengeAction.TURN_LEFT,
        ChallengeAction.TURN_RIGHT,
    ]

    def __init__(
        self,
        timeout_seconds: float = 18.0,
        hold_frames: int = 2,
        mirror_mode: bool = False,
        single_step: bool = False,
    ):
        self.timeout_seconds = timeout_seconds
        self.hold_frames = hold_frames
        self.mirror_mode = mirror_mode
        self.single_step = single_step
        self.required_neutral_frames = 1 if single_step else 2

        self.session_start_time: float = 0.0
        self.state: LivenessSessionState = LivenessSessionState.AWAITING_NEUTRAL
        self.step1: ChallengeAction = ChallengeAction.TURN_LEFT
        self.step2: ChallengeAction = ChallengeAction.TURN_RIGHT
        self.consecutive_matches: int = 0
        self.last_yaw: float = 0.0
        self.last_pitch: float = 0.58

        # Dynamic personal baseline calibration
        self.baseline_yaw: float | None = None
        self.baseline_pitch: float | None = None
        self.baseline_eye_grad: float | None = None

        # Blink state machine
        self.blink_closed_seen: bool = False
        self.step_transition_grace_frames: int = 0

        self.reset_session()

    def configure_session(
        self, step1: ChallengeAction, step2: ChallengeAction | None = None
    ) -> None:
        """Configures fixed challenge actions for a persistent verification attempt."""
        self.step1 = step1
        self.step2 = step2 if step2 is not None else (
            ChallengeAction.TURN_RIGHT
            if step1 == ChallengeAction.TURN_LEFT
            else ChallengeAction.TURN_LEFT
        )
        self.session_start_time = time.time()
        self.state = LivenessSessionState.AWAITING_NEUTRAL
        self.consecutive_matches = 0
        self.baseline_yaw = None
        self.baseline_pitch = None
        self.baseline_eye_grad = None
        self.blink_closed_seen = False
        self.step_transition_grace_frames = 0

    @classmethod
    def generate_two_step_challenge(cls) -> tuple[ChallengeAction, ChallengeAction]:
        """Samples two distinct randomized actions from the approved head-pose action pool."""
        selected = random.sample(cls.CHALLENGE_ACTIONS, 2)
        return selected[0], selected[1]

    @classmethod
    def generate_single_step_yaw_challenge(cls) -> ChallengeAction:
        """Samples one quick horizontal yaw gesture (slight TURN_LEFT or TURN_RIGHT)."""
        return random.choice(cls.FAST_YAW_ACTIONS)

    def reset_session(self) -> None:
        """Generates a fresh challenge sequence (1-step slight yaw when single_step=True, else 2-step)."""
        if self.single_step:
            self.step1 = self.generate_single_step_yaw_challenge()
            self.step2 = (
                ChallengeAction.TURN_RIGHT
                if self.step1 == ChallengeAction.TURN_LEFT
                else ChallengeAction.TURN_LEFT
            )
        else:
            self.step1, self.step2 = self.generate_two_step_challenge()

        self.session_start_time = time.time()
        self.state = LivenessSessionState.AWAITING_NEUTRAL
        self.consecutive_matches = 0
        self.baseline_yaw = None
        self.baseline_pitch = None
        self.baseline_eye_grad = None
        self.blink_closed_seen = False
        self.step_transition_grace_frames = 0

    @staticmethod
    def compute_head_pose_ratios(
        landmarks: list[list[float]], mirror_mode: bool = False
    ) -> tuple[float, float]:
        """
        Computes normalized Yaw and Pitch ratios from YuNet 5 facial landmarks:
        [0]: Right eye, [1]: Left eye, [2]: Nose tip, [3]: Right mouth, [4]: Left mouth.

        In mirror mode, inverts the horizontal displacement so turning to the subject's left
        consistently yields positive yaw (> 0) in both display modes.
        """
        if len(landmarks) < 5:
            return 0.0, 0.58

        re = np.array(landmarks[0])  # Subject's right eye (viewer's left)
        le = np.array(landmarks[1])  # Subject's left eye (viewer's right)
        nose = np.array(landmarks[2])
        rm = np.array(landmarks[3])
        lm = np.array(landmarks[4])

        eye_mid = (re + le) / 2.0
        mouth_mid = (rm + lm) / 2.0
        inter_ocular_dist = max(1.0, float(np.linalg.norm(le - re)))
        face_vertical_span = max(1.0, float(mouth_mid[1] - eye_mid[1]))

        # Yaw: In mirror mode, turning left moves reflection to smaller X -> negate to keep yaw > 0
        sign = -1.0 if mirror_mode else 1.0
        yaw_ratio = sign * (float(nose[0] - eye_mid[0]) / inter_ocular_dist)

        # Pitch: Vertical ratio of nose between eyes and mouth
        pitch_ratio = float(nose[1] - eye_mid[1]) / face_vertical_span

        return round(yaw_ratio, 4), round(pitch_ratio, 4)

    @staticmethod
    def compute_eye_gradient(frame: np.ndarray | None, landmarks: list[list[float]]) -> float:
        """Computes vertical Sobel edge variance across both eyes to detect eye closure/blinking."""
        if frame is None or len(landmarks) < 2:
            return 1200.0

        variances = []
        h, w = frame.shape[:2]
        for pt in [landmarks[0], landmarks[1]]:
            px, py = int(pt[0]), int(pt[1])
            crop = frame[max(0, py - 14) : min(h, py + 14), max(0, px - 14) : min(w, px + 14)]
            if crop.size > 0:
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if len(crop.shape) == 3 else crop
                sob = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
                variances.append(float(np.var(sob)))
        return float(np.mean(variances)) if variances else 1200.0

    def _matches_action(
        self,
        action: ChallengeAction,
        yaw: float,
        pitch: float,
        eye_grad: float = 1200.0,
    ) -> tuple[bool, bool]:
        """
        Verifies if current landmark ratios match the expected action relative
        to the subject's calibrated personal baseline.
        Returns: (is_matched, is_opposite_violation)
        """
        # Compute relative deltas from calibrated resting baseline
        b_yaw = self.baseline_yaw if self.baseline_yaw is not None else 0.0
        b_pitch = self.baseline_pitch if self.baseline_pitch is not None else 0.58

        delta_yaw = yaw - b_yaw
        delta_pitch = pitch - b_pitch

        if action == ChallengeAction.TURN_LEFT:
            # Slight turn towards subject's left (delta_yaw >= +0.025, violation margin -0.120)
            return (delta_yaw >= 0.025), (delta_yaw <= -0.120)
        elif action == ChallengeAction.TURN_RIGHT:
            # Slight turn towards subject's right (delta_yaw <= -0.025, violation margin +0.120)
            return (delta_yaw <= -0.025), (delta_yaw >= 0.120)
        elif action == ChallengeAction.TILT_UP:
            # Chin lift reduces eye-nose vertical distance (delta_pitch <= -0.030, violation +0.100)
            return (delta_pitch <= -0.030), (delta_pitch >= 0.100)
        elif action == ChallengeAction.TILT_DOWN:
            # Chin nod increases eye-nose vertical distance (delta_pitch >= +0.030, violation -0.100)
            return (delta_pitch >= 0.030), (delta_pitch <= -0.100)

        # BLINK_DEFERRED or unhandled
        return False, False

    def process_frame(
        self,
        landmarks: list[list[float]] | None,
        frame: np.ndarray | None = None,
    ) -> LivenessEvaluationResult:
        """
        Evaluates current live frame landmarks against the active challenge timeline.
        """
        now = time.time()
        elapsed = now - self.session_start_time
        remaining = max(0.0, self.timeout_seconds - elapsed)

        # Check for timeout
        if remaining <= 0.0 and self.state not in [
            LivenessSessionState.LIVENESS_PASSED,
            LivenessSessionState.LIVENESS_FAILED,
        ]:
            self.state = LivenessSessionState.TIMEOUT
            return LivenessEvaluationResult(
                state=self.state,
                current_prompt="Challenge Expired: Verification Timed Out",
                remaining_seconds=0.0,
                yaw_ratio=self.last_yaw,
                pitch_ratio=self.last_pitch,
                step1_action=self.step1,
                step2_action=self.step2,
                is_completed=False,
                is_failed=True,
            )

        if landmarks is None or len(landmarks) < 5:
            return LivenessEvaluationResult(
                state=self.state,
                current_prompt="Position face within frame",
                remaining_seconds=round(remaining, 1),
                yaw_ratio=self.last_yaw,
                pitch_ratio=self.last_pitch,
                step1_action=self.step1,
                step2_action=self.step2,
                is_completed=(self.state == LivenessSessionState.LIVENESS_PASSED),
                is_failed=(
                    self.state
                    in [LivenessSessionState.LIVENESS_FAILED, LivenessSessionState.TIMEOUT]
                ),
            )

        yaw, pitch = self.compute_head_pose_ratios(landmarks, mirror_mode=self.mirror_mode)
        eye_grad = self.compute_eye_gradient(frame, landmarks)
        self.last_yaw = yaw
        self.last_pitch = pitch

        # State 1: Awaiting initial neutral position & calibrating personal baseline
        if self.state == LivenessSessionState.AWAITING_NEUTRAL:
            yaw_bound = 0.25 if self.single_step else 0.20
            pitch_low, pitch_high = (0.40, 0.78) if self.single_step else (0.45, 0.72)
            if abs(yaw) < yaw_bound and (pitch_low <= pitch <= pitch_high):
                self.consecutive_matches += 1
                if self.consecutive_matches >= self.required_neutral_frames:
                    self.baseline_yaw = yaw
                    self.baseline_pitch = pitch
                    self.baseline_eye_grad = eye_grad
                    self.state = LivenessSessionState.CHALLENGE_STEP_1
                    # Give full timeout starting from when Step 1 begins
                    self.session_start_time = time.time()
                    self.consecutive_matches = 0
                    self.blink_closed_seen = False
            else:
                self.consecutive_matches = 0
            current_prompt = "Look straight ahead to calibrate posture..."

        # State 2: Evaluating Step 1
        elif self.state == LivenessSessionState.CHALLENGE_STEP_1:
            matched, violation = self._matches_action(self.step1, yaw, pitch, eye_grad)
            step_label = "Quick Check" if self.single_step else "Step 1/2"
            current_prompt = f"{step_label}: {ACTION_DESCRIPTIONS[self.step1]}"
            if matched:
                self.consecutive_matches += 1
                if self.consecutive_matches >= self.hold_frames:
                    self.state = (
                        LivenessSessionState.LIVENESS_PASSED
                        if self.single_step
                        else LivenessSessionState.STEP_1_PASSED
                    )
                    if self.single_step:
                        current_prompt = "Active Liveness Verified: Challenge Completed!"
                    self.consecutive_matches = 0
                    self.blink_closed_seen = False
            else:
                if violation:
                    self.consecutive_matches = 0

        # State 3: Step 1 passed transition
        elif self.state == LivenessSessionState.STEP_1_PASSED:
            self.state = LivenessSessionState.CHALLENGE_STEP_2
            self.consecutive_matches = 0
            self.blink_closed_seen = False
            self.step_transition_grace_frames = 24  # ~800ms grace period to allow student to adjust head
            current_prompt = f"Step 2/2: {ACTION_DESCRIPTIONS[self.step2]}"

        # State 4: Evaluating Step 2
        elif self.state == LivenessSessionState.CHALLENGE_STEP_2:
            matched, violation = self._matches_action(self.step2, yaw, pitch, eye_grad)
            current_prompt = f"Step 2/2: {ACTION_DESCRIPTIONS[self.step2]}"
            if self.step_transition_grace_frames > 0:
                self.step_transition_grace_frames -= 1
                violation = False  # Suppress opposite violation while moving between poses

            if matched:
                self.consecutive_matches += 1
                if self.consecutive_matches >= self.hold_frames:
                    self.state = LivenessSessionState.LIVENESS_PASSED
                    current_prompt = "Active Liveness Verified: Challenge Completed!"
            else:
                if violation:
                    self.consecutive_matches = 0

        elif self.state == LivenessSessionState.LIVENESS_PASSED:
            current_prompt = "Active Liveness Verified: Challenge Completed!"
        else:
            current_prompt = "Liveness Verification Terminated"

        is_done = self.state == LivenessSessionState.LIVENESS_PASSED
        is_fail = self.state in [LivenessSessionState.LIVENESS_FAILED, LivenessSessionState.TIMEOUT]

        return LivenessEvaluationResult(
            state=self.state,
            current_prompt=current_prompt,
            remaining_seconds=round(remaining, 1),
            yaw_ratio=yaw,
            pitch_ratio=pitch,
            step1_action=self.step1,
            step2_action=self.step2,
            is_completed=is_done,
            is_failed=is_fail,
        )
