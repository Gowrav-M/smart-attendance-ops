from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator

from app.core.models.events import RFIDRawScanPayload


class RFIDReader(ABC):
    """Abstract interface for RFID card readers (Physical MFRC522 or Mock)."""

    @abstractmethod
    async def start(self) -> bool:
        """Starts the reader connection and listener loop."""

    @abstractmethod
    async def stop(self) -> None:
        """Stops the reader and releases transport resources."""

    @abstractmethod
    async def stream_scans(self) -> AsyncGenerator[RFIDRawScanPayload, None]:
        """Asynchronously streams card scan events as they occur."""

    @abstractmethod
    def get_status(self) -> dict:
        """Returns connection and health status."""
