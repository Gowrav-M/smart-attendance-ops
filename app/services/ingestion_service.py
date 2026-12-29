from datetime import UTC, datetime

from app.core.models.device import DeviceRecord, DeviceStatus, DeviceType
from app.core.models.events import (
    RFIDRawScanPayload,
    ServerIngestionResult,
)
from app.core.security import (
    derive_device_hmac_key,
    verify_event_hmac_signature,
    verify_timestamp_freshness,
)
from app.services.rfid_simulator import KNOWN_FACULTY_HASH, KNOWN_STUDENT_HASH


class IngestionService:
    """
    Core Ingestion Engine.
    Handles device authentication, server-enforced simulation separation,
    idempotent deduplication, and credential resolution.
    """

    def __init__(self, master_key: str | None = None):
        self.master_key = master_key
        # In-memory registry for Phase 1 simulation & tests
        self.registered_devices: dict[str, DeviceRecord] = {}
        self.processed_event_ids: dict[str, ServerIngestionResult] = {}
        self.used_nonces: set[tuple[str, str]] = set()  # (device_hardware_uuid, nonce) replay cache
        self.recent_card_scans: dict[str, datetime] = {}  # (session_id + card_hash) -> last_seen
        self.student_identifiers: dict[str, dict] = {}  # card_hash -> student_info

        self._seed_default_registrations()

    def _seed_default_registrations(self) -> None:
        """Seeds known test devices and credentials."""
        # Simulated RFID Node
        sim_device = DeviceRecord(
            device_id="dev-sim-rfid-001",
            hardware_uuid="dev-sim-rfid-node-001",
            device_type=DeviceType.SYNTHETIC_SIMULATOR,
            status=DeviceStatus.ACTIVE,
            is_simulated=True,
            description="Mock RFID Hardware Node",
        )
        self.registered_devices[sim_device.hardware_uuid] = sim_device

        # Production Edge Laptop Gateway
        prod_device = DeviceRecord(
            device_id="dev-prod-laptop-001",
            hardware_uuid="dev-prod-laptop-gateway-001",
            device_type=DeviceType.EDGE_LAPTOP_GATEWAY,
            status=DeviceStatus.ACTIVE,
            is_simulated=False,
            description="Classroom 101 Edge Laptop",
        )
        self.registered_devices[prod_device.hardware_uuid] = prod_device

        # Seed Student & Faculty credentials
        self.student_identifiers[KNOWN_STUDENT_HASH] = {
            "student_id": "stud-uuid-alice-001",
            "roll_number": "CS2026-001",
            "role": "STUDENT",
        }
        self.student_identifiers[KNOWN_FACULTY_HASH] = {
            "faculty_id": "fac-uuid-prof-smith-001",
            "employee_code": "FAC-CS-101",
            "role": "FACULTY",
        }

    def register_device(self, device: DeviceRecord) -> None:
        self.registered_devices[device.hardware_uuid] = device

    async def ingest_rfid_event(
        self, event: RFIDRawScanPayload, require_hmac: bool = True, debounce_seconds: float = 3.0
    ) -> ServerIngestionResult:
        """
        Processes an incoming RFID telemetry event.
        Returns authoritative ServerIngestionResult.
        """
        # 1. Idempotency Check: Exact same client_event_id
        if event.client_event_id in self.processed_event_ids:
            cached = self.processed_event_ids[event.client_event_id]
            return ServerIngestionResult(
                client_event_id=event.client_event_id,
                status="DUPLICATE_IGNORED",
                is_simulated=cached.is_simulated,
                server_received_at_utc=datetime.now(UTC),
                matched_student_id=cached.matched_student_id,
                credential_role=cached.credential_role,
                error_message="Event ID already processed",
            )

        # 2. Device Identity Verification
        device = self.registered_devices.get(event.device_hardware_uuid)
        if not device:
            return ServerIngestionResult(
                client_event_id=event.client_event_id,
                status="REJECTED",
                is_simulated=True,
                error_message=f"Unregistered device: {event.device_hardware_uuid}",
            )

        if device.status != DeviceStatus.ACTIVE:
            return ServerIngestionResult(
                client_event_id=event.client_event_id,
                status="REJECTED",
                is_simulated=device.is_simulated,
                error_message=f"Device is {device.status.value}",
            )

        # 3. Timestamp Freshness Check
        fresh, skew_error = verify_timestamp_freshness(event.source_timestamp_utc)
        if not fresh:
            return ServerIngestionResult(
                client_event_id=event.client_event_id,
                status="REJECTED",
                is_simulated=device.is_simulated,
                error_message=f"Timestamp validation failed: {skew_error}",
            )

        # 4. Cryptographic HMAC Signature Verification (if required)
        if require_hmac and event.hmac_signature:
            device_key = derive_device_hmac_key(device.hardware_uuid, self.master_key)
            valid_sig = verify_event_hmac_signature(
                device_key=device_key,
                client_event_id=event.client_event_id,
                device_hardware_uuid=event.device_hardware_uuid,
                session_id=event.session_id,
                source_timestamp_iso=event.source_timestamp_iso,
                nonce=event.nonce,
                raw_payload_hash=event.rfid_uid_raw_hash,
                provided_signature=event.hmac_signature,
            )
            if not valid_sig:
                return ServerIngestionResult(
                    client_event_id=event.client_event_id,
                    status="REJECTED",
                    is_simulated=device.is_simulated,
                    error_message="Invalid HMAC signature",
                )

        # 5. Nonce Replay Check (prevent replay of same nonce with different event ID)
        nonce_key = (event.device_hardware_uuid, event.nonce)
        if nonce_key in self.used_nonces:
            return ServerIngestionResult(
                client_event_id=event.client_event_id,
                status="REJECTED",
                is_simulated=device.is_simulated,
                error_message="Nonce replay detected: nonce has already been consumed",
            )
        self.used_nonces.add(nonce_key)

        # 6. Rapid Consecutive Scan Debounce (same card within session)
        debounce_key = f"{event.session_id}:{event.rfid_uid_raw_hash}"
        now_utc = datetime.now(UTC)
        if debounce_key in self.recent_card_scans:
            last_seen = self.recent_card_scans[debounce_key]
            if (now_utc - last_seen).total_seconds() < debounce_seconds:
                return ServerIngestionResult(
                    client_event_id=event.client_event_id,
                    status="DUPLICATE_IGNORED",
                    is_simulated=device.is_simulated,
                    error_message=f"Rapid scan debounced (< {debounce_seconds}s)",
                )
        self.recent_card_scans[debounce_key] = now_utc

        # 6. Server-Side Credential Lookup (Server decides identity & role)
        credential = self.student_identifiers.get(event.rfid_uid_raw_hash)
        matched_id = None
        role = "UNKNOWN"
        if credential:
            role = credential.get("role", "STUDENT")
            matched_id = credential.get("student_id") or credential.get("faculty_id")

        # 7. Commit Success
        result = ServerIngestionResult(
            client_event_id=event.client_event_id,
            status="COMMITTED",
            is_simulated=device.is_simulated,  # Determined strictly by device registry
            matched_student_id=matched_id,
            credential_role=role,
        )
        self.processed_event_ids[event.client_event_id] = result
        return result
