from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.core.models.events import RFIDRawScanPayload
from app.core.security import (
    compute_event_hmac_signature,
    derive_device_hmac_key,
    verify_event_hmac_signature,
)


def test_malformed_payload_rejected():
    """Test 6: Malformed payload must be rejected by Pydantic validation."""
    # Invalid non-hexadecimal character in SHA-256 string
    with pytest.raises(ValidationError):
        RFIDRawScanPayload(
            device_hardware_uuid="dev-sim-rfid-node-001",
            session_id="session-101",
            source_timestamp_utc=datetime.now(UTC),
            rfid_uid_raw_hash="not-a-valid-hex-hash-too-short",
        )


def test_incorrect_timestamp_timezone_rejected():
    """Test 7: Naive timestamps without UTC timezone must be rejected."""
    naive_dt = datetime.now()  # No tzinfo
    with pytest.raises(ValidationError):
        RFIDRawScanPayload(
            device_hardware_uuid="dev-sim-rfid-node-001",
            session_id="session-101",
            source_timestamp_utc=naive_dt,
            rfid_uid_raw_hash="a" * 64,
        )


def test_cryptographic_hmac_verification():
    """Verifies HMAC signature generation and constant-time verification."""
    device_uuid = "dev-sim-rfid-node-001"
    key = derive_device_hmac_key(device_uuid)

    event = RFIDRawScanPayload(
        device_hardware_uuid=device_uuid,
        session_id="session-101",
        source_timestamp_utc=datetime.now(UTC),
        rfid_uid_raw_hash="b" * 64,
    )
    sig = compute_event_hmac_signature(
        device_key=key,
        client_event_id=event.client_event_id,
        device_hardware_uuid=event.device_hardware_uuid,
        session_id=event.session_id,
        source_timestamp_iso=event.source_timestamp_iso,
        nonce=event.nonce,
        raw_payload_hash=event.rfid_uid_raw_hash,
    )

    # Valid signature
    assert (
        verify_event_hmac_signature(
            device_key=key,
            client_event_id=event.client_event_id,
            device_hardware_uuid=event.device_hardware_uuid,
            session_id=event.session_id,
            source_timestamp_iso=event.source_timestamp_iso,
            nonce=event.nonce,
            raw_payload_hash=event.rfid_uid_raw_hash,
            provided_signature=sig,
        )
        is True
    )

    # Tampered signature
    assert (
        verify_event_hmac_signature(
            device_key=key,
            client_event_id=event.client_event_id,
            device_hardware_uuid=event.device_hardware_uuid,
            session_id=event.session_id,
            source_timestamp_iso=event.source_timestamp_iso,
            nonce=event.nonce,
            raw_payload_hash=event.rfid_uid_raw_hash,
            provided_signature="0" * 64,
        )
        is False
    )
