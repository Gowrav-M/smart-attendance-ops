"""
Apple iPhone 7 Hardware Camera Source.
Ingests live 720p/1080p MJPEG stream from the physical iPhone 7
over Lightning USB (usbmuxd port forwarding) or local Wi-Fi.
"""

import socket
import time
from typing import Any
from urllib.parse import urlparse

import cv2

from app.core.interfaces.camera import CameraSource, FrameMetadata
from app.core.logging import logger


def is_stream_reachable(url: str, timeout: float = 0.25) -> bool:
    """Fast non-blocking socket probe before delegating to OpenCV."""
    try:
        parsed = urlparse(url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or (80 if parsed.scheme == "http" else 554)
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


class IPhoneCameraSource(CameraSource):
    """
    Acquires real-time video frames from Apple iPhone 7.
    Default stream endpoints:
    1. Lightning USB Tunnel (usbmuxd): http://127.0.0.1:8080/video
    2. Local Wi-Fi: http://<iphone-ip>:8080/video
    """

    def __init__(
        self,
        stream_url: str = "http://127.0.0.1:8080/video",
        fallback_urls: list[str] | None = None,
        source_name: str = "Apple iPhone 7 (A10 Fusion MJPEG)",
    ):
        self.stream_url = stream_url
        self.fallback_urls = (
            fallback_urls
            if fallback_urls is not None
            else [
                "http://192.168.31.164:8080/video",
                "http://localhost:8080/stream.mjpg",
            ]
        )
        self.source_name = source_name
        self.cap: cv2.VideoCapture | None = None
        self.is_connected: bool = False
        self.frame_count: int = 0
        self.dropped_frames: int = 0
        self.start_time: float = 0.0
        self.latency_samples: list[float] = []

    def open(self) -> bool:
        """Connects to the iPhone 7 video stream."""
        candidates = [self.stream_url] + self.fallback_urls
        for url in candidates:
            if not is_stream_reachable(url):
                logger.debug("Candidate stream %s is not reachable via TCP probe.", url)
                continue
            try:
                logger.info("Attempting connection to iPhone 7 camera stream: %s", url)
                cap = cv2.VideoCapture(url)
                if cap.isOpened():
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    # Verify frame read
                    ret, test_frame = cap.read()
                    if ret and test_frame is not None:
                        self.cap = cap
                        self.stream_url = url
                        self.is_connected = True
                        self.start_time = time.time()
                        h, w = test_frame.shape[:2]
                        logger.info(
                            "iPhone 7 camera connected successfully at %s (%dx%d)",
                            url,
                            w,
                            h,
                        )
                        return True
                    cap.release()
            except (cv2.error, RuntimeError, OSError) as e:
                logger.debug("Candidate stream %s failed: %s", url, e)

        logger.warning("Could not establish stream with iPhone 7 on any candidate URL.")
        self.is_connected = False
        return False

    def read_frame(self) -> tuple[bool, Any | None, FrameMetadata | None]:
        """Reads the latest decoded frame from the iPhone 7 stream."""
        if not self.is_connected or self.cap is None:
            return False, None, None

        t_start = time.perf_counter()
        ret, frame = self.cap.read()
        latency_ms = (time.perf_counter() - t_start) * 1000.0

        if not ret or frame is None:
            self.dropped_frames += 1
            return False, None, None

        self.frame_count += 1
        self.latency_samples.append(latency_ms)
        if len(self.latency_samples) > 60:
            self.latency_samples.pop(0)

        h, w = frame.shape[:2]
        meta = FrameMetadata(
            frame_index=self.frame_count,
            timestamp_utc=time.time(),
            width=w,
            height=h,
            source_name=self.source_name,
        )
        return True, frame, meta

    def release(self) -> None:
        """Releases the video stream capture handles."""
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        self.is_connected = False
        logger.info("iPhone 7 camera stream released.")

    def close(self) -> None:
        """Alias for release()."""
        self.release()

    def get_health_metrics(self) -> dict:
        """Returns diagnostic metrics for the iPhone 7 camera feed."""
        uptime = time.time() - self.start_time if self.start_time > 0 else 0.0
        measured_fps = (self.frame_count / uptime) if uptime > 0 else 0.0
        avg_latency = (
            sum(self.latency_samples) / len(self.latency_samples) if self.latency_samples else 0.0
        )
        return {
            "source_name": self.source_name,
            "stream_url": self.stream_url,
            "is_connected": self.is_connected,
            "total_frames": self.frame_count,
            "dropped_frames": self.dropped_frames,
            "measured_fps": round(measured_fps, 2),
            "avg_latency_ms": round(avg_latency, 2),
        }
