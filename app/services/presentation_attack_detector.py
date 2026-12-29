"""
Presentation Attack Detection (PAD) Service using Pretrained MiniFASNet.
Implements multi-scale neural anti-spoofing to defend against 2D print (paper/photo)
and 2D replay (screen/monitor/tablet) presentation attacks.
Upstream Provenance: minivision-ai/Silent-Face-Anti-Spoofing (Apache-2.0 License).
"""

import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.core.logging import logger

try:
    import onnxruntime as ort
except ImportError:
    ort = None  # type: ignore


class PADOutcome(StrEnum):
    LIVE_CANDIDATE = "LIVE_CANDIDATE"
    SPOOF_ATTACK = "SPOOF_ATTACK"
    PRINT_ATTACK = "PRINT_ATTACK"
    REPLAY_ATTACK = "REPLAY_ATTACK"
    UNCERTAIN = "UNCERTAIN"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"


@dataclass(frozen=True)
class PADInferenceResult:
    outcome: PADOutcome
    liveness_score: float  # Score of genuine live human face [0.0 - 1.0]
    print_score: float  # Score of paper/print attack [0.0 - 1.0]
    replay_score: float  # Score of digital screen replay attack [0.0 - 1.0]
    latency_ms: float
    model_name: str
    is_live: bool

    @property
    def is_attack(self) -> bool:
        return self.outcome in (
            PADOutcome.SPOOF_ATTACK,
            PADOutcome.PRINT_ATTACK,
            PADOutcome.REPLAY_ATTACK,
        )


class PresentationAttackDetector:
    """
    Production-grade passive Presentation Attack Detection (PAD) service.
    Runs multi-scale ensemble inference using MiniFASNetV2 (scale 2.7) and MiniFASNetV1SE (scale 4.0)
    via ONNX Runtime to protect biometric edge kiosks against photo and screen spoofing.
    """

    DEFAULT_V2_PATH = Path("models/2.7_80x80_MiniFASNetV2.onnx")
    DEFAULT_V1SE_PATH = Path("models/4_0_0_80x80_MiniFASNetV1SE.onnx")

    def __init__(
        self,
        model_v2_path: Path | str | None = None,
        model_v1se_path: Path | str | None = None,
        liveness_threshold: float = 0.62,
        uncertain_low: float = 0.42,
        attack_threshold: float = 0.42,
    ):
        self.model_v2_path = Path(model_v2_path or self.DEFAULT_V2_PATH)
        self.model_v1se_path = Path(model_v1se_path or self.DEFAULT_V1SE_PATH)
        self.liveness_threshold = liveness_threshold
        self.uncertain_low = uncertain_low
        self.attack_threshold = attack_threshold

        self.session_v2: Any | None = None
        self.session_v1se: Any | None = None
        self._init_models()

    def _init_models(self) -> None:
        """Initializes ONNX Runtime inference sessions."""
        if ort is None:
            logger.error("onnxruntime package is not available in environment.")
            return

        # MiniFASNetV2 (Scale 2.7)
        if self.model_v2_path.exists():
            try:
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 2
                self.session_v2 = ort.InferenceSession(
                    str(self.model_v2_path), sess_options=opts, providers=["CPUExecutionProvider"]
                )
                logger.info("Loaded MiniFASNetV2 ONNX model from %s", self.model_v2_path)
            except (RuntimeError, ValueError, OSError):
                logger.error("Failed to load MiniFASNetV2 model at %s", self.model_v2_path)
                self.session_v2 = None
        else:
            logger.warning("MiniFASNetV2 model not found at %s", self.model_v2_path)

        # MiniFASNetV1SE (Scale 4.0)
        if self.model_v1se_path.exists():
            try:
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 2
                self.session_v1se = ort.InferenceSession(
                    str(self.model_v1se_path),
                    sess_options=opts,
                    providers=["CPUExecutionProvider"],
                )
                logger.info("Loaded MiniFASNetV1SE ONNX model from %s", self.model_v1se_path)
            except (RuntimeError, ValueError, OSError):
                logger.error("Failed to load MiniFASNetV1SE model at %s", self.model_v1se_path)
                self.session_v1se = None
        else:
            logger.warning("MiniFASNetV1SE model not found at %s", self.model_v1se_path)

    @staticmethod
    def _get_new_box(
        src_w: int, src_h: int, bbox: list[int], scale: float
    ) -> tuple[int, int, int, int]:
        """
        Original CropImage box expansion algorithm from minivision-ai/Silent-Face-Anti-Spoofing.
        Scales face bounding box while handling image boundary clipping.
        """
        x, y, box_w, box_h = bbox[0], bbox[1], bbox[2], bbox[3]
        scale = min((src_h - 1) / max(1, box_h), min((src_w - 1) / max(1, box_w), scale))

        new_width = box_w * scale
        new_height = box_h * scale
        center_x = box_w / 2.0 + x
        center_y = box_h / 2.0 + y

        left_top_x = center_x - new_width / 2.0
        left_top_y = center_y - new_height / 2.0
        right_bottom_x = center_x + new_width / 2.0
        right_bottom_y = center_y + new_height / 2.0

        if left_top_x < 0:
            right_bottom_x -= left_top_x
            left_top_x = 0
        if left_top_y < 0:
            right_bottom_y -= left_top_y
            left_top_y = 0
        if right_bottom_x > src_w - 1:
            left_top_x -= right_bottom_x - src_w + 1
            right_bottom_x = src_w - 1
        if right_bottom_y > src_h - 1:
            left_top_y -= right_bottom_y - src_h + 1
            right_bottom_y = src_h - 1

        return int(left_top_x), int(left_top_y), int(right_bottom_x), int(right_bottom_y)

    def crop_patch(
        self, image: np.ndarray, bbox: list[int], scale: float, out_w: int = 80, out_h: int = 80
    ) -> np.ndarray:
        """Extracts scaled face patch and resizes to model input dimension."""
        src_h, src_w = image.shape[:2]
        x1, y1, x2, y2 = self._get_new_box(src_w, src_h, bbox, scale)
        patch = image[y1 : y2 + 1, x1 : x2 + 1]
        if patch.size == 0:
            return np.zeros((out_h, out_w, 3), dtype=np.uint8)
        return cv2.resize(patch, (out_w, out_h))

    @staticmethod
    def _softmax(logits: np.ndarray) -> np.ndarray:
        """Numerically stable softmax."""
        exp = np.exp(logits - np.max(logits, axis=-1, keepdims=True))
        return exp / np.sum(exp, axis=-1, keepdims=True)

    def predict(self, frame: np.ndarray, face_bbox: list[int]) -> PADInferenceResult:
        """
        Executes passive presentation attack detection on detected face.

        Args:
            frame: Raw BGR camera frame.
            face_bbox: [x, y, w, h] face bounding box.

        Returns:
            PADInferenceResult with genuine class distribution and outcome.
        """
        t0 = time.perf_counter()

        # Fail closed if models are unavailable
        if self.session_v2 is None and self.session_v1se is None:
            return PADInferenceResult(
                outcome=PADOutcome.MODEL_UNAVAILABLE,
                liveness_score=0.0,
                print_score=0.0,
                replay_score=0.0,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                model_name="None (Models Missing)",
                is_live=False,
            )

        model_probs: list[np.ndarray] = []
        models_used: list[str] = []

        try:
            # Model 1: MiniFASNetV2 (Scale 2.7)
            # Note: Upstream MiniFASNet models ingest raw float [0.0..255.0] BGR tensors without / 255 division.
            if self.session_v2 is not None:
                patch_v2 = self.crop_patch(frame, face_bbox, scale=2.7, out_w=80, out_h=80)
                tensor_v2 = patch_v2.astype(np.float32).transpose(2, 0, 1)[None, ...]
                input_name_v2 = self.session_v2.get_inputs()[0].name
                logits_v2 = self.session_v2.run(None, {input_name_v2: tensor_v2})[0]
                probs_v2 = self._softmax(logits_v2)[0]
                model_probs.append(probs_v2)
                models_used.append("MiniFASNetV2-2.7")

            # Model 2: MiniFASNetV1SE (Scale 4.0)
            if self.session_v1se is not None:
                patch_v1se = self.crop_patch(frame, face_bbox, scale=4.0, out_w=80, out_h=80)
                tensor_v1se = patch_v1se.astype(np.float32).transpose(2, 0, 1)[None, ...]
                input_name_v1se = self.session_v1se.get_inputs()[0].name
                logits_v1se = self.session_v1se.run(None, {input_name_v1se: tensor_v1se})[0]
                probs_v1se = self._softmax(logits_v1se)[0]
                model_probs.append(probs_v1se)
                models_used.append("MiniFASNetV1SE-4.0")

        except (RuntimeError, ValueError, OSError, cv2.error) as e:
            logger.error("PAD model inference exception: %s", e)
            return PADInferenceResult(
                outcome=PADOutcome.MODEL_UNAVAILABLE,
                liveness_score=0.0,
                print_score=0.0,
                replay_score=0.0,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                model_name="InferenceError",
                is_live=False,
            )

        if not model_probs:
            return PADInferenceResult(
                outcome=PADOutcome.MODEL_UNAVAILABLE,
                liveness_score=0.0,
                print_score=0.0,
                replay_score=0.0,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                model_name="EmptyInference",
                is_live=False,
            )

        # Multi-scale fail-closed decision logic:
        # If ANY scale observes an attack (>= attack_threshold), the attack MUST govern.
        # A wide-scale crop (e.g. 4.0x capturing room background) must NEVER dilute a screen detected at 2.7x.
        max_replay = max(float(p[2]) for p in model_probs)
        max_print = max(float(p[0]) for p in model_probs)
        min_live = min(float(p[1]) for p in model_probs)
        avg_live = float(np.mean([p[1] for p in model_probs]))

        if max_replay >= self.attack_threshold:
            outcome = PADOutcome.REPLAY_ATTACK
            is_live = False
            liveness_score = min_live
        elif max_print >= self.attack_threshold:
            outcome = PADOutcome.PRINT_ATTACK
            is_live = False
            liveness_score = min_live
        elif min_live >= self.liveness_threshold:
            outcome = PADOutcome.LIVE_CANDIDATE
            is_live = True
            liveness_score = avg_live
        elif avg_live >= self.uncertain_low:
            outcome = PADOutcome.UNCERTAIN
            is_live = False
            liveness_score = avg_live
        else:
            outcome = (
                PADOutcome.REPLAY_ATTACK if max_replay > max_print else PADOutcome.PRINT_ATTACK
            )
            is_live = False
            liveness_score = min_live

        dt_ms = (time.perf_counter() - t0) * 1000.0
        return PADInferenceResult(
            outcome=outcome,
            liveness_score=round(liveness_score, 4),
            print_score=round(max_print, 4),
            replay_score=round(max_replay, 4),
            latency_ms=round(dt_ms, 2),
            model_name="+".join(models_used),
            is_live=is_live,
        )
