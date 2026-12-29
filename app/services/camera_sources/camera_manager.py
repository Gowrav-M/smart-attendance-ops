"""
Camera Source Manager & Failover Engine.
Orchestrates primary and fallback video feeds with automatic health monitoring and reconnection.
"""

from typing import Any

from app.core.interfaces.camera import CameraSource, FrameMetadata
from app.core.logging import logger


class CameraManager:
    """
    Supervises active video capture, monitors health metrics (FPS, latency),
    and handles automatic failover between primary and secondary camera sources.
    """

    def __init__(
        self,
        primary_source: CameraSource,
        fallback_source: CameraSource | None = None,
        max_consecutive_failures: int = 5,
    ):
        self.primary_source = primary_source
        self.fallback_source = fallback_source
        self.max_consecutive_failures = max_consecutive_failures

        self.active_source: CameraSource = primary_source
        self.is_using_fallback: bool = False
        self.consecutive_failures: int = 0

    def start(self) -> bool:
        """Starts the camera subsystem, attempting primary first."""
        if self.primary_source.open():
            self.active_source = self.primary_source
            self.is_using_fallback = False
            self.consecutive_failures = 0
            logger.info(
                "CameraManager started with primary source: %s", type(self.primary_source).__name__
            )
            return True

        if self.fallback_source and self.fallback_source.open():
            self.active_source = self.fallback_source
            self.is_using_fallback = True
            self.consecutive_failures = 0
            logger.warning(
                "CameraManager failed over to fallback source: %s",
                type(self.fallback_source).__name__,
            )
            return True

        logger.error("CameraManager: Both primary and fallback sources failed to open.")
        return False

    def read_frame(self) -> tuple[bool, Any | None, FrameMetadata | None]:
        """
        Reads frame from current active source with failure detection
        and automatic fallback.
        """
        success, frame, metadata = self.active_source.read_frame()

        if success:
            self.consecutive_failures = 0
            return True, frame, metadata

        self.consecutive_failures += 1
        logger.warning(
            "Frame acquisition failure #%d on source %s",
            self.consecutive_failures,
            type(self.active_source).__name__,
        )

        # Trigger failover if failure threshold exceeded
        if self.consecutive_failures >= self.max_consecutive_failures:
            self._trigger_failover()

        return False, None, None

    def _trigger_failover(self) -> None:
        """Switches between primary and fallback sources."""
        if not self.is_using_fallback and self.fallback_source:
            logger.warning("Threshold reached. Switching from primary to fallback camera source...")
            self.primary_source.release()
            if self.fallback_source.open():
                self.active_source = self.fallback_source
                self.is_using_fallback = True
                self.consecutive_failures = 0
                logger.info("Failover to %s successful.", type(self.fallback_source).__name__)
            else:
                logger.error("Failover source failed to open!")
        elif self.is_using_fallback:
            logger.info("Attempting recovery to primary camera source...")
            if self.primary_source.open():
                self.fallback_source.release() if self.fallback_source else None
                self.active_source = self.primary_source
                self.is_using_fallback = False
                self.consecutive_failures = 0
                logger.info("Recovered to primary source.")

    def get_health(self) -> dict:
        """Returns consolidated health metrics."""
        source_metrics = self.active_source.get_health_metrics()
        return {
            "active_source": type(self.active_source).__name__,
            "is_using_fallback": self.is_using_fallback,
            "consecutive_failures": self.consecutive_failures,
            "metrics": source_metrics,
        }

    def stop(self) -> None:
        """Releases all active sources."""
        self.primary_source.release()
        if self.fallback_source:
            self.fallback_source.release()
        logger.info("CameraManager stopped.")
