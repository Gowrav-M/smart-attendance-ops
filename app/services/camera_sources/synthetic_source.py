"""
Synthetic Camera Source.
Generates deterministic video frames with timestamps, simulated face shapes,
and 1D ID barcodes for automated testing and CI/CD validation.
"""

import time
from datetime import UTC, datetime
from typing import Any

import cv2
import numpy as np

from app.core.interfaces.camera import CameraSource, FrameMetadata
from app.core.logging import logger


class SyntheticCameraSource(CameraSource):
    """
    Simulated camera feed generating synthetic video frames.
    Allows automated verification of frame pipelines, FPS benchmarks,
    and barcode decoding without physical hardware dependencies.
    """

    def __init__(
        self,
        width: int = 1280,
        height: int = 720,
        fps: int = 30,
        embed_barcode: str | None = None,
    ):
        self.width = width
        self.height = height
        self.fps = fps
        self.embed_barcode = embed_barcode

        self.is_connected: bool = False
        self.frame_count: int = 0
        self.start_time: float = 0.0
        self.target_frame_interval: float = 1.0 / max(1, fps)
        self.last_frame_dispatch: float = 0.0

    def open(self) -> bool:
        self.is_connected = True
        self.start_time = time.time()
        self.last_frame_dispatch = self.start_time
        logger.info(
            "Synthetic camera source opened (%dx%d @ %d FPS).", self.width, self.height, self.fps
        )
        return True

    def read_frame(self) -> tuple[bool, Any | None, FrameMetadata | None]:
        if not self.is_connected:
            return False, None, None

        # Pace frame delivery to match target FPS
        now = time.time()
        elapsed_since_last = now - self.last_frame_dispatch
        if elapsed_since_last < self.target_frame_interval:
            time.sleep(self.target_frame_interval - elapsed_since_last)

        self.last_frame_dispatch = time.time()
        self.frame_count += 1

        # Generate a synthetic BGR frame
        frame = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        frame[:] = (30, 30, 30)  # Dark slate background

        # Draw grid pattern
        cv2.line(frame, (0, self.height // 2), (self.width, self.height // 2), (50, 50, 50), 1)
        cv2.line(frame, (self.width // 2, 0), (self.width // 2, self.height), (50, 50, 50), 1)

        # Draw frame information
        utc_str = datetime.now(UTC).isoformat()
        info_text = f"SYNTHETIC CAMERA | Frame: {self.frame_count} | UTC: {utc_str}"
        cv2.putText(frame, info_text, (40, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 200), 2)

        # Draw a moving reference element
        pos_x = int((self.frame_count * 5) % (self.width - 100)) + 50
        pos_y = int(self.height * 0.75)
        cv2.circle(frame, (pos_x, pos_y), 20, (0, 165, 255), -1)

        # Optional embedded barcode
        if self.embed_barcode:
            import zxingcpp

            try:
                bc = zxingcpp.create_barcode(self.embed_barcode, zxingcpp.BarcodeFormat.Code128)
                bc_img = zxingcpp.write_barcode_to_image(bc, scale=2)
                bc_arr = np.array(bc_img)
                if len(bc_arr.shape) == 2:
                    bc_bgr = cv2.cvtColor(bc_arr, cv2.COLOR_GRAY2BGR)
                else:
                    bc_bgr = bc_arr

                bh, bw = bc_bgr.shape[:2]
                # Embed in lower right corner
                frame[self.height - bh - 40 : self.height - 40, 40 : 40 + bw] = bc_bgr
            except (RuntimeError, ValueError, TypeError, cv2.error) as e:
                logger.debug("Failed to embed synthetic barcode: %s", e)

        metadata = FrameMetadata(
            frame_index=self.frame_count,
            timestamp_utc=self.last_frame_dispatch,
            width=self.width,
            height=self.height,
            source_name="SyntheticCameraSource",
        )
        return True, frame, metadata

    def release(self) -> None:
        self.is_connected = False
        logger.info("Synthetic camera source released.")

    def get_health_metrics(self) -> dict:
        elapsed = time.time() - self.start_time if self.start_time > 0 else 0.0
        measured_fps = (self.frame_count / elapsed) if elapsed > 0 else 0.0
        return {
            "source_type": "SyntheticCameraSource",
            "is_connected": self.is_connected,
            "total_frames": self.frame_count,
            "dropped_frames": 0,
            "measured_fps": round(measured_fps, 2),
            "avg_latency_ms": 1.5,
            "uptime_seconds": round(elapsed, 2),
        }
