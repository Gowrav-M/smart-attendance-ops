from abc import ABC, abstractmethod
from typing import Any, NamedTuple

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore


class FrameMetadata(NamedTuple):
    frame_index: int
    timestamp_utc: float
    width: int
    height: int
    source_name: str


class CameraSource(ABC):
    """Abstract interface for video frame acquisition (USB, RTSP, Webcam, Synthetic)."""

    @abstractmethod
    def open(self) -> bool:
        """Initializes and connects to the video capture device."""

    @abstractmethod
    def read_frame(self) -> tuple[bool, Any | None, FrameMetadata | None]:
        """
        Fetches the latest decoded video frame.
        Returns: (success_bool, frame_ndarray_or_none, metadata_or_none)
        """

    @abstractmethod
    def release(self) -> None:
        """Releases underlying OS capture handles and thread buffers."""

    @abstractmethod
    def get_health_metrics(self) -> dict:
        """Returns diagnostic metrics: fps, dropped_frames, buffer_lag_ms, is_connected."""
