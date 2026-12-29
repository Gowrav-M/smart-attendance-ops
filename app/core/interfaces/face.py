from abc import ABC, abstractmethod
from typing import Any, NamedTuple

from app.core.models.events import LivenessOutcome

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore


class FaceInferenceResult(NamedTuple):
    bbox: list[int]  # [x, y, w, h]
    landmarks: list[list[float]]  # 5 facial landmarks
    confidence: float
    quality_score: float
    liveness_score: float
    liveness_outcome: LivenessOutcome
    embedding_vector: list[float]  # 128-d vector


class FaceRecognitionProvider(ABC):
    """Abstract interface for face detection, liveness evaluation, and feature embedding."""

    @abstractmethod
    def detect_and_embed(self, image: Any) -> list[FaceInferenceResult]:
        """Detects faces in frame and generates liveness scores and 128-d embeddings."""

    @abstractmethod
    def compute_similarity(self, embedding1: list[float], embedding2: list[float]) -> float:
        """Computes cosine similarity between two 128-d embeddings (range -1.0 to 1.0)."""
