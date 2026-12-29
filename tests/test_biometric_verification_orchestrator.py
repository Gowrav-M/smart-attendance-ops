"""
Automated Tests for Biometric Verification Orchestrator.
Verifies the 10-gate computer-vision fail-closed sequence, multi-student margin gating,
guided 15-second adaptive retry, suspected spoof lockdown, and diagnostic isolation.
"""

import time

import numpy as np

from app.core.interfaces.face import FaceInferenceResult
from app.core.models.events import LivenessOutcome
from app.services.active_liveness_service import LivenessEvaluationResult, LivenessSessionState
from app.services.biometric_verification_orchestrator import (
    BiometricVerificationOrchestrator,
    PipelineStage,
)
from app.services.face_recognition import IdentityMatchResult, IdentityOutcome
from app.services.presentation_attack_detector import PADInferenceResult, PADOutcome


def test_orchestrator_initial_awaiting_face():
    """Verifies that an empty frame returns AWAITING_FACE and is unauthorized."""
    orchestrator = BiometricVerificationOrchestrator(diagnostic_mode=True)
    frame = np.zeros((480, 640, 3), dtype=np.uint8)

    res = orchestrator.process_frame(frame, {})
    assert res.stage == PipelineStage.AWAITING_FACE
    assert res.is_authorized is False
    assert res.student_id is None


def test_orchestrator_face_match_alone_does_not_authorize(monkeypatch):
    """
    Critical Invariant: An SFace identity match ALONE must NEVER authorize attendance
    unless both MiniFASNet PAD and active randomized liveness challenge pass.
    """
    orchestrator = BiometricVerificationOrchestrator(diagnostic_mode=True)

    fake_result = FaceInferenceResult(
        bbox=[200, 150, 150, 150],
        landmarks=[[240.0, 180.0], [300.0, 180.0], [270.0, 215.0], [245.0, 245.0], [295.0, 245.0]],
        confidence=0.99,
        quality_score=0.90,
        liveness_score=0.90,
        liveness_outcome=LivenessOutcome.BONA_FIDE,
        embedding_vector=[0.1] * 128,
    )
    monkeypatch.setattr(orchestrator.face_provider, "detect_and_embed", lambda f: [fake_result])

    # Mock PAD reporting LIVE_CANDIDATE
    monkeypatch.setattr(
        orchestrator.pad_detector,
        "predict",
        lambda f, b: PADInferenceResult(
            outcome=PADOutcome.LIVE_CANDIDATE,
            liveness_score=0.92,
            print_score=0.04,
            replay_score=0.04,
            latency_ms=12.0,
            model_name="MockPAD",
            is_live=True,
        ),
    )

    # Active liveness is still evaluating Step 1 (not passed yet)
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    res = orchestrator.process_frame(frame, {"4MN24CI014": {"name": "Gowrav M"}})

    # Must NOT be authorized! Must be in LIVENESS_EVALUATING stage
    assert res.is_authorized is False
    assert res.stage == PipelineStage.LIVENESS_EVALUATING


def test_orchestrator_blocks_replay_attack_continuously(monkeypatch):
    """
    Critical Invariant: If a phone screen / replay attack is presented,
    PAD must immediately trigger SPOOF_DETECTED, lock out barcode override,
    and route strictly to faculty review.
    """
    orchestrator = BiometricVerificationOrchestrator(diagnostic_mode=True)

    fake_face = FaceInferenceResult(
        bbox=[200, 150, 150, 150],
        landmarks=[[240.0, 180.0], [300.0, 180.0], [270.0, 215.0], [245.0, 245.0], [295.0, 245.0]],
        confidence=0.99,
        quality_score=0.90,
        liveness_score=0.90,
        liveness_outcome=LivenessOutcome.BONA_FIDE,
        embedding_vector=[0.1] * 128,
    )
    monkeypatch.setattr(orchestrator.face_provider, "detect_and_embed", lambda f: [fake_face])

    # Mock PAD detecting a digital screen replay attack
    monkeypatch.setattr(
        orchestrator.pad_detector,
        "predict",
        lambda f, b: PADInferenceResult(
            outcome=PADOutcome.REPLAY_ATTACK,
            liveness_score=0.01,
            print_score=0.00,
            replay_score=0.99,
            latency_ms=10.0,
            model_name="MockPAD",
            is_live=False,
        ),
    )

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    res = orchestrator.process_frame(frame, {"4MN24CI014": {"name": "Gowrav M"}})

    assert res.is_authorized is False
    assert res.stage == PipelineStage.SPOOF_DETECTED
    assert "Presentation Attack Detected" in res.status_message
    assert res.barcode_override_allowed is False


def test_orchestrator_guided_retry_on_unknown_person(monkeypatch):
    """
    Verifies that when an unknown person's face is detected, the system grants
    an adaptive 15-second guided retry before failing closed to barcode fallback.
    """
    orchestrator = BiometricVerificationOrchestrator(diagnostic_mode=True)

    fake_face = FaceInferenceResult(
        bbox=[200, 150, 150, 150],
        landmarks=[[240.0, 180.0], [300.0, 180.0], [270.0, 215.0], [245.0, 245.0], [295.0, 245.0]],
        confidence=0.99,
        quality_score=0.90,
        liveness_score=0.90,
        liveness_outcome=LivenessOutcome.BONA_FIDE,
        embedding_vector=[0.1] * 128,
    )
    monkeypatch.setattr(orchestrator.face_provider, "detect_and_embed", lambda f: [fake_face])

    # Mock PAD as live candidate
    monkeypatch.setattr(
        orchestrator.pad_detector,
        "predict",
        lambda f, b: PADInferenceResult(
            outcome=PADOutcome.LIVE_CANDIDATE,
            liveness_score=0.98,
            print_score=0.01,
            replay_score=0.01,
            latency_ms=10.0,
            model_name="MockPAD",
            is_live=True,
        ),
    )

    # Mock active liveness as completed
    monkeypatch.setattr(
        orchestrator.liveness_service,
        "process_frame",
        lambda l, frame=None: LivenessEvaluationResult(
            state=LivenessSessionState.LIVENESS_PASSED,
            current_prompt="Challenge Completed",
            remaining_seconds=10.0,
            yaw_ratio=0.0,
            pitch_ratio=0.5,
            step1_action="TURN_LEFT",
            step2_action="TURN_RIGHT",
            is_completed=True,
            is_failed=False,
        ),
    )

    # Mock identity matching returning UNKNOWN
    monkeypatch.setattr(
        orchestrator.face_provider,
        "match_identity",
        lambda emb, threshold=None, separation_margin=0.12: IdentityMatchResult(
            outcome=IdentityOutcome.UNKNOWN,
            student_id=None,
            top1_score=0.20,
            top2_score=0.0,
            margin=0.20,
            reason="Score 0.20 below threshold",
        ),
    )

    frame = np.zeros((480, 640, 3), dtype=np.uint8)

    # Attempt 1: Enters RETRY_GUIDED with remaining timer
    res1 = orchestrator.process_frame(frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res1.is_authorized is False
    assert res1.stage == PipelineStage.RETRY_GUIDED
    assert res1.remaining_seconds > 0.0
    assert res1.retry_guidance is not None

    # Force expiration of 15-second retry window
    orchestrator.retry_started_at = time.time() - 20.0

    # Attempt 2: After timeout, fails closed to ACCESS_DENIED with barcode option
    res2 = orchestrator.process_frame(frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res2.is_authorized is False
    assert res2.stage == PipelineStage.ACCESS_DENIED
    assert res2.barcode_override_allowed is True
    assert "Barcode" in res2.status_message


def test_orchestrator_guided_retry_on_ambiguous_similarity(monkeypatch):
    """
    Verifies that when top-1 vs top-2 separation is too narrow (AMBIGUOUS),
    orchestrator initiates a 15-second guided retry instructing student to move closer.
    """
    orchestrator = BiometricVerificationOrchestrator(diagnostic_mode=True)

    fake_face = FaceInferenceResult(
        bbox=[200, 150, 150, 150],
        landmarks=[[240.0, 180.0], [300.0, 180.0], [270.0, 215.0], [245.0, 245.0], [295.0, 245.0]],
        confidence=0.99,
        quality_score=0.90,
        liveness_score=0.90,
        liveness_outcome=LivenessOutcome.BONA_FIDE,
        embedding_vector=[0.1] * 128,
    )
    monkeypatch.setattr(orchestrator.face_provider, "detect_and_embed", lambda f: [fake_face])

    monkeypatch.setattr(
        orchestrator.pad_detector,
        "predict",
        lambda f, b: PADInferenceResult(
            outcome=PADOutcome.LIVE_CANDIDATE,
            liveness_score=0.98,
            print_score=0.01,
            replay_score=0.01,
            latency_ms=10.0,
            model_name="MockPAD",
            is_live=True,
        ),
    )

    monkeypatch.setattr(
        orchestrator.liveness_service,
        "process_frame",
        lambda l, frame=None: LivenessEvaluationResult(
            state=LivenessSessionState.LIVENESS_PASSED,
            current_prompt="Challenge Completed",
            remaining_seconds=10.0,
            yaw_ratio=0.0,
            pitch_ratio=0.5,
            step1_action="TURN_LEFT",
            step2_action="TURN_RIGHT",
            is_completed=True,
            is_failed=False,
        ),
    )

    # Ambiguous match: top-1 (0.58) and runner-up (0.54) with margin 0.04 < 0.12
    monkeypatch.setattr(
        orchestrator.face_provider,
        "match_identity",
        lambda emb, threshold=None, separation_margin=0.12: IdentityMatchResult(
            outcome=IdentityOutcome.AMBIGUOUS,
            student_id="4MN24CI014",
            top1_score=0.58,
            top2_score=0.54,
            margin=0.04,
            reason="Margin 0.04 below 0.12",
        ),
    )

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    res = orchestrator.process_frame(frame, {"4MN24CI014": {"name": "Gowrav M"}})

    assert res.is_authorized is False
    assert res.stage == PipelineStage.RETRY_GUIDED
    assert "Move closer" in res.retry_guidance
    assert res.barcode_override_allowed is True


def test_orchestrator_poor_quality_triggers_guided_retry(monkeypatch):
    """
    Verifies that when a face has low quality (< 0.25),
    orchestrator enters RETRY_GUIDED with image-stabilization hints.
    """
    orchestrator = BiometricVerificationOrchestrator(diagnostic_mode=True)

    blurry_face = FaceInferenceResult(
        bbox=[200, 150, 150, 150],
        landmarks=[[240.0, 180.0], [300.0, 180.0], [270.0, 215.0], [245.0, 245.0], [295.0, 245.0]],
        confidence=0.85,
        quality_score=0.15,  # Underexposed/blurry
        liveness_score=0.80,
        liveness_outcome=LivenessOutcome.BONA_FIDE,
        embedding_vector=[0.1] * 128,
    )
    monkeypatch.setattr(orchestrator.face_provider, "detect_and_embed", lambda f: [blurry_face])

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    res = orchestrator.process_frame(frame, {})

    assert res.is_authorized is False
    assert res.stage == PipelineStage.RETRY_GUIDED
    assert res.retry_guidance is not None


def test_orchestrator_authorizes_when_all_gates_pass(monkeypatch):
    """
    Verifies that when physical camera, continuous PAD, active liveness,
    and SFace identity matching all pass with sufficient margin, attendance is AUTHORIZED.
    """
    orchestrator = BiometricVerificationOrchestrator(diagnostic_mode=True)

    fake_face = FaceInferenceResult(
        bbox=[200, 150, 150, 150],
        landmarks=[[240.0, 180.0], [300.0, 180.0], [270.0, 215.0], [245.0, 245.0], [295.0, 245.0]],
        confidence=0.99,
        quality_score=0.90,
        liveness_score=0.90,
        liveness_outcome=LivenessOutcome.BONA_FIDE,
        embedding_vector=[0.1] * 128,
    )
    monkeypatch.setattr(orchestrator.face_provider, "detect_and_embed", lambda f: [fake_face])

    monkeypatch.setattr(
        orchestrator.pad_detector,
        "predict",
        lambda f, b: PADInferenceResult(
            outcome=PADOutcome.LIVE_CANDIDATE,
            liveness_score=0.98,
            print_score=0.01,
            replay_score=0.01,
            latency_ms=10.0,
            model_name="MockPAD",
            is_live=True,
        ),
    )

    monkeypatch.setattr(
        orchestrator.liveness_service,
        "process_frame",
        lambda l, frame=None: LivenessEvaluationResult(
            state=LivenessSessionState.LIVENESS_PASSED,
            current_prompt="Challenge Completed",
            remaining_seconds=10.0,
            yaw_ratio=0.0,
            pitch_ratio=0.5,
            step1_action="TURN_LEFT",
            step2_action="TURN_RIGHT",
            is_completed=True,
            is_failed=False,
        ),
    )

    # Clean match with high confidence (0.88) and dominant margin (0.56)
    monkeypatch.setattr(
        orchestrator.face_provider,
        "match_identity",
        lambda emb, threshold=None, separation_margin=0.12: IdentityMatchResult(
            outcome=IdentityOutcome.MATCHED,
            student_id="4MN24CI014",
            top1_score=0.88,
            top2_score=0.32,
            margin=0.56,
            reason="Confirmed match",
        ),
    )

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    res = orchestrator.process_frame(frame, {"4MN24CI014": {"name": "Gowrav M"}})

    assert res.is_authorized is True
    assert res.stage in (PipelineStage.VERIFIED_READY, PipelineStage.ATTENDANCE_AUTHORIZED)
    assert res.student_id == "4MN24CI014"
    assert res.student_name == "Gowrav M"
    assert res.similarity_score == 0.88
    assert res.verification_channel == "FACE_BIOMETRIC"


def test_orchestrator_pad_model_missing_fails_closed(monkeypatch):
    """
    Verifies that if the PAD model is missing or fails to load,
    the orchestrator returns ACCESS_DENIED and refuses authorization.
    """
    orchestrator = BiometricVerificationOrchestrator(diagnostic_mode=True)

    fake_face = FaceInferenceResult(
        bbox=[200, 150, 150, 150],
        landmarks=[[240.0, 180.0], [300.0, 180.0], [270.0, 215.0], [245.0, 245.0], [295.0, 245.0]],
        confidence=0.99,
        quality_score=0.90,
        liveness_score=0.90,
        liveness_outcome=LivenessOutcome.BONA_FIDE,
        embedding_vector=[0.1] * 128,
    )
    monkeypatch.setattr(orchestrator.face_provider, "detect_and_embed", lambda f: [fake_face])

    # Mock PAD reporting MODEL_UNAVAILABLE
    monkeypatch.setattr(
        orchestrator.pad_detector,
        "predict",
        lambda f, b: PADInferenceResult(
            outcome=PADOutcome.MODEL_UNAVAILABLE,
            liveness_score=0.0,
            print_score=0.0,
            replay_score=0.0,
            latency_ms=1.0,
            model_name="Missing",
            is_live=False,
        ),
    )

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    res = orchestrator.process_frame(frame, {"4MN24CI014": {"name": "Gowrav M"}})

    assert res.is_authorized is False
    assert res.stage == PipelineStage.ACCESS_DENIED
    assert "PAD Model Unavailable" in res.status_message
    assert res.barcode_override_allowed is False
