import asyncio
import hashlib
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

from app.core.interfaces.rfid import RFIDReader
from app.core.models.events import RFIDRawScanPayload
from app.core.security import compute_event_hmac_signature, derive_device_hmac_key

# Standard known simulation cards
KNOWN_STUDENT_RAW_UID = "A1B2C3D4"
KNOWN_FACULTY_RAW_UID = "F1E2D3C4"
UNKNOWN_RAW_UID = "99887766"

KNOWN_STUDENT_HASH = hashlib.sha256(KNOWN_STUDENT_RAW_UID.encode("utf-8")).hexdigest()
KNOWN_FACULTY_HASH = hashlib.sha256(KNOWN_FACULTY_RAW_UID.encode("utf-8")).hexdigest()
UNKNOWN_CARD_HASH = hashlib.sha256(UNKNOWN_RAW_UID.encode("utf-8")).hexdigest()


class MockRFIDReader(RFIDReader):
    """
    Simulation implementation of RFIDReader.
    Emits deterministic events for automated tests and local software development.
    """

    def __init__(
        self,
        device_hardware_uuid: str = "dev-sim-rfid-node-001",
        default_session_id: str = "session-test-room-101",
        master_key: str | None = None,
    ):
        self.device_hardware_uuid = device_hardware_uuid
        self.default_session_id = default_session_id
        self.device_key = derive_device_hmac_key(device_hardware_uuid, master_key)
        self.is_connected = False
        self.event_queue: asyncio.Queue[RFIDRawScanPayload] = asyncio.Queue()
        self._delayed_buffer: list[RFIDRawScanPayload] = []

    async def start(self) -> bool:
        self.is_connected = True
        return True

    async def stop(self) -> None:
        self.is_connected = False

    def simulate_disconnect(self) -> None:
        """Simulates physical reader detachment or network cable disconnect."""
        self.is_connected = False

    def simulate_reconnect(self) -> None:
        """Simulates reader reconnecting and replaying buffered offline scans."""
        self.is_connected = True
        # Flush delayed buffer into active event queue
        while self._delayed_buffer:
            item = self._delayed_buffer.pop(0)
            self.event_queue.put_nowait(item)

    def _build_signed_payload(
        self,
        uid_hash: str,
        session_id: str | None = None,
        source_timestamp: datetime | None = None,
        client_event_id: str | None = None,
        tamper_signature: bool = False,
    ) -> RFIDRawScanPayload:
        ts = source_timestamp or datetime.now(UTC)
        event = RFIDRawScanPayload(
            client_event_id=client_event_id
            or RFIDRawScanPayload.model_fields["client_event_id"].default_factory(),
            device_hardware_uuid=self.device_hardware_uuid,
            session_id=session_id or self.default_session_id,
            source_timestamp_utc=ts,
            rfid_uid_raw_hash=uid_hash,
        )
        sig = compute_event_hmac_signature(
            device_key=self.device_key,
            client_event_id=event.client_event_id,
            device_hardware_uuid=event.device_hardware_uuid,
            session_id=event.session_id,
            source_timestamp_iso=event.source_timestamp_iso,
            nonce=event.nonce,
            raw_payload_hash=event.rfid_uid_raw_hash,
        )
        if tamper_signature:
            sig = "0" * 64
        event.hmac_signature = sig
        return event

    def trigger_valid_student_scan(
        self, session_id: str | None = None, client_event_id: str | None = None
    ) -> RFIDRawScanPayload:
        payload = self._build_signed_payload(
            uid_hash=KNOWN_STUDENT_HASH, session_id=session_id, client_event_id=client_event_id
        )
        if self.is_connected:
            self.event_queue.put_nowait(payload)
        else:
            self._delayed_buffer.append(payload)
        return payload

    def trigger_valid_faculty_scan(self, session_id: str | None = None) -> RFIDRawScanPayload:
        payload = self._build_signed_payload(uid_hash=KNOWN_FACULTY_HASH, session_id=session_id)
        if self.is_connected:
            self.event_queue.put_nowait(payload)
        else:
            self._delayed_buffer.append(payload)
        return payload

    def trigger_unknown_card_scan(self, session_id: str | None = None) -> RFIDRawScanPayload:
        payload = self._build_signed_payload(uid_hash=UNKNOWN_CARD_HASH, session_id=session_id)
        if self.is_connected:
            self.event_queue.put_nowait(payload)
        else:
            self._delayed_buffer.append(payload)
        return payload

    def trigger_delayed_scan(
        self, delay_seconds: int = 60, session_id: str | None = None
    ) -> RFIDRawScanPayload:
        """Simulates an event with an older source timestamp (buffered on device during offline time)."""
        old_time = datetime.now(UTC) - timedelta(seconds=delay_seconds)
        payload = self._build_signed_payload(
            uid_hash=KNOWN_STUDENT_HASH, session_id=session_id, source_timestamp=old_time
        )
        if self.is_connected:
            self.event_queue.put_nowait(payload)
        else:
            self._delayed_buffer.append(payload)
        return payload

    async def stream_scans(self) -> AsyncGenerator[RFIDRawScanPayload, None]:
        while True:
            if not self.is_connected:
                await asyncio.sleep(0.1)
                continue
            payload = await self.event_queue.get()
            yield payload

    def get_status(self) -> dict:
        return {
            "device_hardware_uuid": self.device_hardware_uuid,
            "is_connected": self.is_connected,
            "queue_depth": self.event_queue.qsize(),
            "buffered_offline_events": len(self._delayed_buffer),
        }
