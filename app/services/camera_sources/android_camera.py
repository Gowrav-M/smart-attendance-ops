"""
Android Phone Camera Source.
Supports HTTP MJPEG, RTSP, and DirectShow-bridged streams (DroidCam / scrcpy).
"""

import time
from typing import Any

import cv2

from app.core.interfaces.camera import CameraSource, FrameMetadata
from app.core.logging import logger


class AndroidCameraSource(CameraSource):
    """
    Acquires video frames from an Android smartphone.
    Can ingest from:
    1. HTTP MJPEG stream (e.g. http://192.168.1.50:8080/video)
    2. RTSP stream (e.g. rtsp://192.168.1.50:8554/live)
    3. DirectShow virtual webcam bridged via USB (e.g. DroidCam/scrcpy virtual device)
    """

    def __init__(
        self,
        stream_url: str | int = "http://127.0.0.1:8080/video",
        reconnect_interval_sec: float = 2.0,
    ):
        self.stream_url = stream_url
        self.reconnect_interval_sec = reconnect_interval_sec
        self.cap: cv2.VideoCapture | None = None
        self.is_connected: bool = False
        self.frame_count: int = 0
        self.dropped_frames: int = 0
        self.start_time: float = 0.0
        self.latency_samples: list[float] = []

    def open(self) -> bool:
        """Initializes connection to the Android stream."""
        try:
            logger.info("Opening Android camera stream: %s", self.stream_url)
            self.cap = cv2.VideoCapture(self.stream_url)
            if not self.cap.isOpened():
                logger.warning("Could not connect to Android stream %s", self.stream_url)
                self.is_connected = False
                return False

            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self.is_connected = True
            self.start_time = time.time()
            logger.info("Android camera stream connected.")
            return True
        except (cv2.error, RuntimeError, OSError) as e:
            logger.error("Exception connecting to Android camera: %s", e)
            self.is_connected = False
            return False

    def read_frame(self) -> tuple[bool, Any | None, FrameMetadata | None]:
        """Reads frame from Android camera stream."""
        if not self.is_connected or self.cap is None:
            return False, None, None

        t0 = time.time()
        ret, frame = self.cap.read()
        t1 = time.time()

        if not ret or frame is None:
            self.dropped_frames += 1
            logger.warning("Android stream dropped or failed to decode frame.")
            return False, None, None

        latency_ms = (t1 - t0) * 1000.0
        self.latency_samples.append(latency_ms)
        if len(self.latency_samples) > 100:
            self.latency_samples.pop(0)

        self.frame_count += 1
        h, w = frame.shape[:2]

        metadata = FrameMetadata(
            frame_index=self.frame_count,
            timestamp_utc=t1,
            width=w,
            height=h,
            source_name=f"AndroidPhone-{self.stream_url}",
        )
        return True, frame, metadata

    def reconnect(self) -> bool:
        """Attempts reconnecting to the stream."""
        self.release()
        time.sleep(self.reconnect_interval_sec)
        return self.open()

    def release(self) -> None:
        """Releases stream capture resources."""
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        self.is_connected = False

    def get_health_metrics(self) -> dict:
        elapsed = time.time() - self.start_time if self.start_time > 0 else 0.0
        measured_fps = (self.frame_count / elapsed) if elapsed > 0 else 0.0
        avg_latency_ms = (
            sum(self.latency_samples) / len(self.latency_samples) if self.latency_samples else 0.0
        )

        return {
            "source_type": "AndroidPhone_Stream",
            "stream_url": str(self.stream_url),
            "is_connected": self.is_connected,
            "total_frames": self.frame_count,
            "dropped_frames": self.dropped_frames,
            "measured_fps": round(measured_fps, 2),
            "avg_latency_ms": round(avg_latency_ms, 2),
            "uptime_seconds": round(elapsed, 2),
        }
