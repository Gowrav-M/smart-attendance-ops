"""
Laptop Webcam Source using DirectShow backend on Windows.
Provides robust frame acquisition, latency metrics, and auto-reconnection.
"""

import time
from typing import Any

import cv2

from app.core.interfaces.camera import CameraSource, FrameMetadata
from app.core.logging import logger
from app.services.camera_sources.directshow_discovery import find_physical_laptop_camera_index


class LaptopWebcamSource(CameraSource):
    """
    Acquires video frames from the local built-in physical laptop webcam
    using OpenCV's DirectShow backend (`cv2.CAP_DSHOW`) for low-latency Windows capture.
    """

    def __init__(
        self,
        device_index: int | None = None,
        target_width: int = 1280,
        target_height: int = 720,
        target_fps: int = 30,
    ):
        if device_index is not None:
            self.device_index = device_index
            self.device_name = f"CameraIndex-{device_index}"
        else:
            try:
                self.device_index, self.device_name = find_physical_laptop_camera_index()
            except RuntimeError as e:
                logger.warning(
                    "Could not automatically locate physical webcam: %s. Using default 1.", e
                )
                self.device_index = 1
                self.device_name = "Integrated Camera (Default)"

        self.target_width = target_width
        self.target_height = target_height
        self.target_fps = target_fps

        self.cap: cv2.VideoCapture | None = None
        self.is_connected: bool = False
        self.frame_count: int = 0
        self.dropped_frames: int = 0
        self.start_time: float = 0.0
        self.last_frame_time: float = 0.0
        self.latency_samples: list[float] = []

    def open(self) -> bool:
        """Initializes VideoCapture with DirectShow."""
        try:
            self.cap = cv2.VideoCapture(self.device_index, cv2.CAP_DSHOW)
            if not self.cap.isOpened():
                logger.warning("DirectShow webcam index %d could not be opened.", self.device_index)
                self.is_connected = False
                return False

            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.target_width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.target_height)
            self.cap.set(cv2.CAP_PROP_FPS, self.target_fps)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Minimal buffer for lowest latency

            self.is_connected = True
            self.start_time = time.time()
            self.last_frame_time = self.start_time
            logger.info("DirectShow webcam %d initialized successfully.", self.device_index)
            return True
        except (cv2.error, RuntimeError, OSError) as e:
            logger.error("Error opening DirectShow webcam: %s", e)
            self.is_connected = False
            return False

    def read_frame(self) -> tuple[bool, Any | None, FrameMetadata | None]:
        """Reads a frame and calculates latency."""
        if not self.is_connected or self.cap is None:
            return False, None, None

        t0 = time.time()
        ret, frame = self.cap.read()
        t1 = time.time()

        if not ret or frame is None:
            self.dropped_frames += 1
            logger.warning("Webcam dropped frame (device_index=%d)", self.device_index)
            return False, None, None

        read_latency_ms = (t1 - t0) * 1000.0
        self.latency_samples.append(read_latency_ms)
        if len(self.latency_samples) > 100:
            self.latency_samples.pop(0)

        self.frame_count += 1
        self.last_frame_time = t1
        h, w = frame.shape[:2]

        metadata = FrameMetadata(
            frame_index=self.frame_count,
            timestamp_utc=t1,
            width=w,
            height=h,
            source_name=f"LaptopWebcam-{self.device_index}",
        )
        return True, frame, metadata

    def reconnect(self) -> bool:
        """Attempts reconnecting to the webcam."""
        logger.info("Attempting reconnection to webcam %d...", self.device_index)
        self.release()
        time.sleep(0.5)
        return self.open()

    def release(self) -> None:
        """Releases the camera handle."""
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        self.is_connected = False
        logger.info("Webcam %d released.", self.device_index)

    def get_health_metrics(self) -> dict:
        """Calculates FPS, latency, and connection status."""
        elapsed = time.time() - self.start_time if self.start_time > 0 else 0.0
        measured_fps = (self.frame_count / elapsed) if elapsed > 0 else 0.0
        avg_latency_ms = (
            sum(self.latency_samples) / len(self.latency_samples) if self.latency_samples else 0.0
        )

        return {
            "source_type": "DirectShow_LaptopWebcam",
            "device_index": self.device_index,
            "is_connected": self.is_connected,
            "total_frames": self.frame_count,
            "dropped_frames": self.dropped_frames,
            "measured_fps": round(measured_fps, 2),
            "avg_latency_ms": round(avg_latency_ms, 2),
            "uptime_seconds": round(elapsed, 2),
        }
