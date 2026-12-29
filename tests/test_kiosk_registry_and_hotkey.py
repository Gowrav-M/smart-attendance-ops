import json
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np

from app.services import camera_stream_manager as csm
from app.services.active_liveness_service import (
    ActiveLivenessService,
    ChallengeAction,
    LivenessSessionState,
)
from app.services.biometric_verification_orchestrator import (
    BiometricVerificationOrchestrator,
    PipelineStage,
)
from app.services.face_recognition import FaceInferenceResult, LivenessOutcome
from app.services.presentation_attack_detector import PADInferenceResult, PADOutcome


def _make_landmarks(yaw_shift: float = 0.0, pitch_shift: float = 0.0) -> list[list[float]]:
    base_y = 200.0
    nose_x = 200.0 + (yaw_shift * 80.0)
    nose_y = base_y + 28.0 + (pitch_shift * 50.0)
    return [
        [160.0, base_y],
        [240.0, base_y],
        [nose_x, nose_y],
        [170.0, base_y + 50.0],
        [230.0, base_y + 50.0],
    ]


def test_student_registry_resolves_all_cohort_and_enrolled_names():
    registry = csm.load_initial_student_registry()
    assert len(registry) >= 64
    assert registry["4MN24CI014"]["name"] == "Gowrav M"
    assert registry["4MN24CI060"]["name"]
    assert registry["4MN24CI022"]["name"]
    assert registry["4MN24CI001"]["name"]
    assert registry["4MN23CI042"]["name"]

    for usn, info in registry.items():
        if usn.startswith("4MN"):
            assert info["name"] and info["name"] != usn


def test_merge_enrolled_metadata_hot_loads_new_students(tmp_path: Path, monkeypatch):
    meta_file = tmp_path / "enrolled_faces_metadata.json"
    meta_file.write_text(
        json.dumps(
            {
                "4MN24CI099": {
                    "student_name": "PRIYA SHARMA",
                    "pose_count": 6,
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(csm, "ENROLLED_METADATA_PATH", meta_file)

    reg: dict[str, dict[str, str]] = {}
    csm._merge_enrolled_metadata(reg)
    assert reg["4MN24CI099"]["name"] == "Priya Sharma"


def test_single_step_slight_yaw_liveness_completes_without_up_down():
    service = ActiveLivenessService(
        timeout_seconds=12.0,
        hold_frames=1,
        mirror_mode=False,
        single_step=True,
    )
    for _ in range(50):
        act = ActiveLivenessService.generate_single_step_yaw_challenge()
        assert act in (ChallengeAction.TURN_LEFT, ChallengeAction.TURN_RIGHT)

    service.configure_session(ChallengeAction.TURN_LEFT, ChallengeAction.TURN_RIGHT)
    # 1 neutral frame calibrates baseline immediately
    res_cal = service.process_frame(_make_landmarks(0.0, 0.0))
    assert res_cal.state == LivenessSessionState.CHALLENGE_STEP_1

    # 1 slight left turn completes directly to LIVENESS_PASSED
    res_done = service.process_frame(_make_landmarks(0.08, 0.0))
    assert res_done.state == LivenessSessionState.LIVENESS_PASSED
    assert res_done.is_completed is True


def test_orchestrator_rejects_uncertain_pad_instead_of_passing():
    orch = BiometricVerificationOrchestrator(diagnostic_mode=True)
    fake_face = FaceInferenceResult(
        bbox=[120, 120, 150, 150],
        landmarks=_make_landmarks(0.0, 0.0),
        confidence=0.99,
        quality_score=0.90,
        liveness_score=0.50,
        liveness_outcome=LivenessOutcome.BONA_FIDE,
        embedding_vector=[0.1] * 128,
    )
    orch.face_provider.detect_and_embed = MagicMock(return_value=[fake_face])
    orch.pad_detector.predict = MagicMock(
        return_value=PADInferenceResult(
            outcome=PADOutcome.UNCERTAIN,
            liveness_score=0.49,
            print_score=0.25,
            replay_score=0.26,
            latency_ms=8.0,
            model_name="MockPAD",
            is_live=False,
        )
    )

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    res = orch.process_frame(frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert orch.pad_verified is False
    assert res.stage == PipelineStage.RETRY_GUIDED
    assert res.is_authorized is False


def test_kiosk_static_assets_use_dynamic_names_enter_hotkey_and_auto_confirm():
    root = Path(__file__).resolve().parents[1]
    index_html = (root / "app/static/kiosk/index.html").read_text(encoding="utf-8")
    status_badge_js = (root / "app/static/kiosk/js/components/status_badge.js").read_text(encoding="utf-8")
    app_js = (root / "app/static/kiosk/js/app.js").read_text(encoding="utf-8")
    camera_js = (root / "app/static/kiosk/js/components/camera.js").read_text(encoding="utf-8")

    assert '"Gowrav M"' not in status_badge_js
    assert 'id="verifiedStudentName" class="verified-name">---<' in index_html
    assert 'id="barcodeInput" placeholder="e.g. 4MN24CI014">' in index_html

    assert "{ capture: true }" in app_js
    assert "NumpadEnter" in app_js
    assert "this.btnAuthorize.focus(" in app_js
    assert "this._autoRecordTimer" in app_js
    assert 'telemetry.liveness_step === "1/1"' in camera_js


def test_orchestrator_concurrent_reset_does_not_crash_process_frame():
    import threading

    orch = BiometricVerificationOrchestrator(diagnostic_mode=True)
    fake_face = FaceInferenceResult(
        bbox=[120, 120, 150, 150],
        landmarks=_make_landmarks(0.0, 0.0),
        confidence=0.99,
        quality_score=0.90,
        liveness_score=0.95,
        liveness_outcome=LivenessOutcome.BONA_FIDE,
        embedding_vector=[0.1] * 128,
    )
    orch.face_provider.detect_and_embed = MagicMock(return_value=[fake_face])
    orch.pad_detector.predict = MagicMock(
        return_value=PADInferenceResult(
            outcome=PADOutcome.LIVE_CANDIDATE,
            liveness_score=0.96,
            print_score=0.01,
            replay_score=0.01,
            latency_ms=4.0,
            model_name="MockPAD",
            is_live=True,
        )
    )
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    errors: list[Exception] = []

    def worker_frames():
        try:
            for _ in range(40):
                orch.process_frame(frame, {"4MN24CI014": {"name": "Gowrav M"}})
        except Exception as exc:
            errors.append(exc)

    def worker_resets():
        try:
            for _ in range(40):
                orch.reset_verification_session()
                orch.mark_attendance_recorded("4MN24CI014", "Gowrav M")
        except Exception as exc:
            errors.append(exc)

    t1 = threading.Thread(target=worker_frames)
    t2 = threading.Thread(target=worker_resets)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert errors == []


def test_recorded_cooldown_is_6_seconds_for_next_person():
    import time

    orch = BiometricVerificationOrchestrator(diagnostic_mode=True)
    assert orch.MAX_RECORDED_DISPLAY_SECONDS == 6.0
    assert orch.MIN_RECORDED_DISPLAY_SECONDS == 3.0

    fake_face = FaceInferenceResult(
        bbox=[120, 120, 150, 150],
        landmarks=_make_landmarks(0.0, 0.0),
        confidence=0.99,
        quality_score=0.90,
        liveness_score=0.95,
        liveness_outcome=LivenessOutcome.BONA_FIDE,
        embedding_vector=[0.1] * 128,
    )
    orch.face_provider.detect_and_embed = MagicMock(return_value=[fake_face])
    orch.pad_detector.predict = MagicMock(
        return_value=PADInferenceResult(
            outcome=PADOutcome.LIVE_CANDIDATE,
            liveness_score=0.96,
            print_score=0.01,
            replay_score=0.01,
            latency_ms=4.0,
            model_name="MockPAD",
            is_live=True,
        )
    )
    orch.face_provider.match_identity = MagicMock(
        return_value=MagicMock(
            outcome=orch.face_provider.match_identity.__annotations__.get("return") or __import__(
                "app.services.face_recognition", fromlist=["IdentityOutcome"]
            ).IdentityOutcome.MATCHED,
            student_id="4MN24CI014",
            top1_score=0.90,
            reason="Match",
        )
    )
    orch.liveness_service.process_frame = MagicMock(
        return_value=MagicMock(
            is_failed=False,
            is_completed=True,
            state="LIVENESS_PASSED",
            current_prompt="Done",
            remaining_seconds=10.0,
        )
    )

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    res_ready = orch.process_frame(frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res_ready.stage == PipelineStage.VERIFIED_READY

    ok, _, _ = orch.mark_attendance_recorded("4MN24CI014", "Gowrav M")
    assert ok is True

    # At 4.5s (< 6.0s), same person in frame stays in ATTENDANCE_RECORDED and is not re-asked
    orch.current_attempt.recorded_at_mono = time.monotonic() - 4.5
    res_hold = orch.process_frame(frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res_hold.stage == PipelineStage.ATTENDANCE_RECORDED

    # Past 6.0s cooldown, transitions cleanly back to AWAITING_FACE
    orch.current_attempt.recorded_at_mono = time.monotonic() - 6.2
    res_next = orch.process_frame(frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert res_next.stage == PipelineStage.AWAITING_FACE


def test_attendance_recorder_prevents_multiple_records_same_student(tmp_path: Path):
    import sqlite3
    from app.services.attendance_recorder import AttendanceRecorder

    db_file = tmp_path / "att.db"
    ledger_file = tmp_path / "ledger.json"
    rec = AttendanceRecorder(db_path=db_file, ledger_path=ledger_file, debounce_seconds=0.0)

    first = rec.record_attendance(
        student_id="4MN24CI060",
        student_name="Student 58",
        channel="FACE_BIOMETRIC",
        confidence_score=0.91,
        session_id="CSE-AIML-502-SANDHYA@2026-12-05-P3",
        subject_code="BCS 501",
        lecture_date="2026-12-05",
    )
    assert first is not None

    # Repeat authentication in the exact same session -> blocked
    dup_same = rec.record_attendance(
        student_id="4MN24CI060",
        student_name="Student 58",
        channel="FACE_BIOMETRIC",
        confidence_score=0.92,
        session_id="CSE-AIML-502-SANDHYA@2026-12-05-P3",
        subject_code="BCS 501",
        lecture_date="2026-12-05",
    )
    assert dup_same is None

    # Repeat authentication after manual subject switch for same subject & day -> also blocked
    dup_manual = rec.record_attendance(
        student_id="4MN24CI060",
        student_name="Student 58",
        channel="FACE_BIOMETRIC",
        confidence_score=0.93,
        session_id="CSE-5A-BCS501-20261205",
        subject_code="BCS501",
        lecture_date="2026-12-05",
    )
    assert dup_manual is None

    with sqlite3.connect(db_file) as conn:
        cnt = conn.execute(
            "SELECT COUNT(*) FROM attendance_records WHERE student_id = '4MN24CI060'"
        ).fetchone()[0]
    assert cnt == 1


def test_tightened_pad_threshold_blocks_borderline_replay():
    from app.services.presentation_attack_detector import PresentationAttackDetector

    detector = PresentationAttackDetector()
    assert detector.liveness_threshold == 0.62
    assert detector.attack_threshold == 0.42

    class MockSession:
        def __init__(self, logits):
            self.logits = logits

        def get_inputs(self):
            return [type("In", (), {"name": "data"})()]

        def run(self, out_names, feed_dict):
            return [np.array([self.logits], dtype=np.float32)]

    # Softmax logits yielding ~[0.05, 0.45, 0.50] -> replay 0.50 >= 0.42 must trigger REPLAY_ATTACK
    detector.session_v2 = MockSession([0.0, 2.20, 2.30])
    detector.session_v1se = MockSession([0.0, 2.20, 2.30])
    res = detector.predict(np.zeros((240, 240, 3), dtype=np.uint8), [60, 60, 80, 80])
    assert res.outcome == PADOutcome.REPLAY_ATTACK
    assert res.is_live is False


def test_zero_turn_multi_frame_pad_blocks_frozen_and_passes_live_in_3_frames():
    from app.services.face_recognition import IdentityOutcome

    # 1. Static / completely frozen frames over 3 frames must be blocked (not passed as live)
    orch_static = BiometricVerificationOrchestrator(diagnostic_mode=False)
    assert orch_static.use_active_liveness is False
    assert orch_static.required_pad_frames == 3
    assert orch_static.required_spoof_frames == 3

    fake_face = FaceInferenceResult(
        bbox=[120, 120, 150, 150],
        landmarks=_make_landmarks(0.0, 0.0),
        confidence=0.99,
        quality_score=0.90,
        liveness_score=0.92,
        liveness_outcome=LivenessOutcome.BONA_FIDE,
        embedding_vector=[0.1] * 128,
    )
    orch_static.face_provider.detect_and_embed = MagicMock(return_value=[fake_face])
    orch_static.pad_detector.predict = MagicMock(
        return_value=PADInferenceResult(
            outcome=PADOutcome.LIVE_CANDIDATE,
            liveness_score=0.90,
            print_score=0.05,
            replay_score=0.05,
            latency_ms=5.0,
            model_name="MockPAD",
            is_live=True,
        )
    )
    frozen_frame = np.full((480, 640, 3), 120, dtype=np.uint8)
    for _ in range(2):
        r = orch_static.process_frame(frozen_frame, {"4MN24CI014": {"name": "Gowrav M"}})
        assert r.stage == PipelineStage.PAD_EVALUATING
    r3 = orch_static.process_frame(frozen_frame, {"4MN24CI014": {"name": "Gowrav M"}})
    assert r3.stage == PipelineStage.RETRY_GUIDED
    assert "Static" in r3.status_message

    # 2. Single noisy attack frame does NOT cause 20s lockout; 3 consecutive attack frames trigger 4s lockout
    orch_noisy = BiometricVerificationOrchestrator(diagnostic_mode=False)
    orch_noisy.face_provider.detect_and_embed = MagicMock(return_value=[fake_face])
    orch_noisy.pad_detector.predict = MagicMock(
        return_value=PADInferenceResult(
            outcome=PADOutcome.REPLAY_ATTACK,
            liveness_score=0.10,
            print_score=0.05,
            replay_score=0.85,
            latency_ms=5.0,
            model_name="MockPAD",
            is_live=False,
        )
    )
    r_a1 = orch_noisy.process_frame(frozen_frame, {"4MN24CI060": {"name": "Student 58"}})
    assert r_a1.stage == PipelineStage.PAD_EVALUATING
    r_a2 = orch_noisy.process_frame(frozen_frame, {"4MN24CI060": {"name": "Student 58"}})
    assert r_a2.stage == PipelineStage.PAD_EVALUATING
    r_a3 = orch_noisy.process_frame(frozen_frame, {"4MN24CI060": {"name": "Student 58"}})
    assert r_a3.stage == PipelineStage.SPOOF_DETECTED
    assert r_a3.remaining_seconds <= 4.0

    # 3. Natural slightly-varying webcam frames pass cleanly in 3 frames with ZERO head-turn prompts
    orch_live = BiometricVerificationOrchestrator(diagnostic_mode=False)
    orch_live.face_provider.detect_and_embed = MagicMock(return_value=[fake_face])
    orch_live.pad_detector.predict = MagicMock(
        return_value=PADInferenceResult(
            outcome=PADOutcome.LIVE_CANDIDATE,
            liveness_score=0.92,
            print_score=0.04,
            replay_score=0.04,
            latency_ms=5.0,
            model_name="MockPAD",
            is_live=True,
        )
    )
    orch_live.face_provider.match_identity = MagicMock(
        return_value=MagicMock(
            outcome=IdentityOutcome.MATCHED,
            student_id="4MN24CI060",
            top1_score=0.89,
            reason="Match",
        )
    )
    for i in range(2):
        f_i = np.full((480, 640, 3), 120 + (i * 3), dtype=np.uint8)
        r = orch_live.process_frame(f_i, {"4MN24CI060": {"name": "Student 58"}})
        assert r.stage == PipelineStage.PAD_EVALUATING
    f_final = np.full((480, 640, 3), 132, dtype=np.uint8)
    r_ready = orch_live.process_frame(f_final, {"4MN24CI060": {"name": "Student 58"}})
    assert r_ready.stage == PipelineStage.VERIFIED_READY
    assert r_ready.student_id == "4MN24CI060"
    assert r_ready.student_name == "Student 58"
