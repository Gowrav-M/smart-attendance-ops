"""
Automated Tests for MiniFASNet Presentation Attack Detection (PAD) Service.
Verifies multi-scale inference, class distribution, fail-closed security, and crop bounds.
"""

from pathlib import Path

import numpy as np

from app.services.presentation_attack_detector import (
    PADOutcome,
    PresentationAttackDetector,
)


def test_pad_crop_bounds_handling():
    """Verifies that _get_new_box properly clamps to image boundaries without raising exceptions."""
    src_w, src_h = 640, 480

    # Face near top-left corner
    bbox_corner = [5, 5, 50, 50]
    x1, y1, x2, y2 = PresentationAttackDetector._get_new_box(src_w, src_h, bbox_corner, scale=2.7)
    assert x1 >= 0
    assert y1 >= 0
    assert x2 < src_w
    assert y2 < src_h

    # Face near bottom-right corner
    bbox_br = [600, 440, 35, 35]
    x1, y1, x2, y2 = PresentationAttackDetector._get_new_box(src_w, src_h, bbox_br, scale=2.7)
    assert x1 >= 0
    assert y1 >= 0
    assert x2 < src_w
    assert y2 < src_h


def test_pad_inference_on_synthetic_frame():
    """Verifies that MiniFASNet executes neural inference and outputs valid class distributions."""
    detector = PresentationAttackDetector()
    assert detector.session_v2 is not None, "MiniFASNetV2 session failed to initialize"

    # Synthetic candidate frame (640x480) with centered face box
    frame = np.random.randint(50, 200, (480, 640, 3), dtype=np.uint8)
    bbox = [240, 160, 160, 160]

    result = detector.predict(frame, bbox)
    assert result.outcome in list(PADOutcome)
    assert 0.0 <= result.liveness_score <= 1.0
    assert 0.0 <= result.print_score <= 1.0
    assert 0.0 <= result.replay_score <= 1.0
    assert result.latency_ms > 0.0
    assert "MiniFASNet" in result.model_name


def test_pad_fail_closed_when_models_missing(tmp_path: Path):
    """Verifies fail-closed behavior: missing models must return MODEL_UNAVAILABLE with zero liveness."""
    dummy_v2 = tmp_path / "non_existent_v2.onnx"
    dummy_v1se = tmp_path / "non_existent_v1se.onnx"

    detector = PresentationAttackDetector(model_v2_path=dummy_v2, model_v1se_path=dummy_v1se)
    assert detector.session_v2 is None
    assert detector.session_v1se is None

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    bbox = [100, 100, 100, 100]

    result = detector.predict(frame, bbox)
    assert result.outcome == PADOutcome.MODEL_UNAVAILABLE
    assert result.liveness_score == 0.0
    assert result.is_live is False


def test_pad_max_spoof_rule_blocks_replay_attack_even_if_wide_crop_is_live(monkeypatch):
    """
    Critical Invariant: In multi-scale PAD, if scale 2.7 detects a phone screen / replay attack
    with high confidence (e.g. 0.99), a wide 4.0 crop capturing real room background (e.g. 0.97 live)
    must NEVER dilute the attack. The attack must govern and block access.
    """
    detector = PresentationAttackDetector()

    # Mock session runs:
    # V2 (scale 2.7): [Print, Live, Replay] = [0.0002, 0.0095, 0.9903]
    # V1SE (scale 4.0): [Print, Live, Replay] = [0.0000, 0.9715, 0.0284]
    class MockSession:
        def __init__(self, logits):
            self.logits = logits

        def get_inputs(self):
            class Input:
                name = "data"

            return [Input()]

        def run(self, out_names, feed_dict):
            return [np.array([self.logits], dtype=np.float32)]

    # Logits that yield approx [0.0, -4.6, 0.0] -> Softmax gives [0.0002, 0.0095, 0.9903]
    logits_v2 = np.array([-8.0, -4.64, 0.0], dtype=np.float32)
    # Logits that yield approx [0.0, 3.5, 0.0] -> Softmax gives [0.0000, 0.9715, 0.0284]
    logits_v1se = np.array([-10.0, 3.53, 0.0], dtype=np.float32)

    detector.session_v2 = MockSession(logits_v2)
    detector.session_v1se = MockSession(logits_v1se)

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    bbox = [200, 150, 100, 100]

    res = detector.predict(frame, bbox)

    # Must be classified as REPLAY_ATTACK and blocked!
    assert res.outcome == PADOutcome.REPLAY_ATTACK
    assert res.is_live is False
    assert res.replay_score >= 0.90
    assert res.liveness_score < 0.10
