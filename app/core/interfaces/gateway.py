from abc import ABC, abstractmethod
from typing import Any

from app.core.models.events import BaseEdgeTelemetryEvent, ServerIngestionResult


class ClassroomGateway(ABC):
    """Abstract interface for classroom edge node coordination and cloud sync."""

    @abstractmethod
    async def ingest_event(self, event: BaseEdgeTelemetryEvent) -> ServerIngestionResult:
        """Locally ingests, persists to durable outbox, and coordinates upstream sync."""

    @abstractmethod
    async def get_gateway_health(self) -> dict[str, Any]:
        """Returns edge gateway operational status, queue depth, and upstream latency."""
