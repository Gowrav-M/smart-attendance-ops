from abc import ABC, abstractmethod


class NotificationProvider(ABC):
    """Abstract interface for multi-channel student/faculty communications."""

    @abstractmethod
    async def send_notification(
        self, recipient_id: str, channel: str, title: str, body: str, metadata: dict | None = None
    ) -> bool:
        """Dispatches an alert or advisory message to a specific recipient."""
