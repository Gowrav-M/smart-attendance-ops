import pytest

from app.services.ingestion_service import IngestionService
from app.services.rfid_simulator import (
    KNOWN_FACULTY_HASH,
    KNOWN_STUDENT_HASH,
    UNKNOWN_CARD_HASH,
    MockRFIDReader,
)


@pytest.mark.asyncio
async def test_valid_student_rfid_event(
    mock_rfid: MockRFIDReader, ingestion_service: IngestionService
):
    """Test 1: Valid student RFID event successfully ingested and mapped."""
    await mock_rfid.start()
    event = mock_rfid.trigger_valid_student_scan()
    assert event.rfid_uid_raw_hash == KNOWN_STUDENT_HASH

    result = await ingestion_service.ingest_rfid_event(event)
    assert result.status == "COMMITTED"
    assert result.credential_role == "STUDENT"
    assert result.matched_student_id == "stud-uuid-alice-001"
    assert result.is_simulated is True  # Server-enforced


@pytest.mark.asyncio
async def test_valid_faculty_rfid_event(
    mock_rfid: MockRFIDReader, ingestion_service: IngestionService
):
    """Test 2: Valid faculty RFID event successfully ingested and mapped."""
    await mock_rfid.start()
    event = mock_rfid.trigger_valid_faculty_scan()
    assert event.rfid_uid_raw_hash == KNOWN_FACULTY_HASH

    result = await ingestion_service.ingest_rfid_event(event)
    assert result.status == "COMMITTED"
    assert result.credential_role == "FACULTY"
    assert result.matched_student_id == "fac-uuid-prof-smith-001"
    assert result.is_simulated is True


@pytest.mark.asyncio
async def test_unknown_rfid_event(mock_rfid: MockRFIDReader, ingestion_service: IngestionService):
    """Test 3: Unknown RFID card ingested as COMMITTED but with role UNKNOWN."""
    await mock_rfid.start()
    event = mock_rfid.trigger_unknown_card_scan()
    assert event.rfid_uid_raw_hash == UNKNOWN_CARD_HASH

    result = await ingestion_service.ingest_rfid_event(event)
    assert result.status == "COMMITTED"
    assert result.credential_role == "UNKNOWN"
    assert result.matched_student_id is None


@pytest.mark.asyncio
async def test_device_disconnect_and_buffering(mock_rfid: MockRFIDReader):
    """Test 9: Disconnected device buffers events rather than dropping them."""
    await mock_rfid.start()
    mock_rfid.simulate_disconnect()
    assert mock_rfid.is_connected is False

    # Triggering scan while disconnected buffers it
    mock_rfid.trigger_valid_student_scan()
    status = mock_rfid.get_status()
    assert status["is_connected"] is False
    assert status["buffered_offline_events"] == 1
    assert status["queue_depth"] == 0


@pytest.mark.asyncio
async def test_device_reconnection(mock_rfid: MockRFIDReader):
    """Test 10: Disconnected device successfully reconnects."""
    await mock_rfid.start()
    mock_rfid.simulate_disconnect()
    assert mock_rfid.is_connected is False

    mock_rfid.simulate_reconnect()
    assert mock_rfid.is_connected is True


@pytest.mark.asyncio
async def test_delayed_event_replay(mock_rfid: MockRFIDReader):
    """Test 11: Delayed events buffered during offline state are replayed upon reconnect with original timestamps."""
    await mock_rfid.start()
    mock_rfid.simulate_disconnect()

    # Trigger 2 delayed scans while offline
    event1 = mock_rfid.trigger_delayed_scan(delay_seconds=45)
    event2 = mock_rfid.trigger_delayed_scan(delay_seconds=15)
    assert mock_rfid.get_status()["buffered_offline_events"] == 2

    # Reconnect and verify replay order
    mock_rfid.simulate_reconnect()
    assert mock_rfid.get_status()["queue_depth"] == 2

    replayed1 = await mock_rfid.event_queue.get()
    replayed2 = await mock_rfid.event_queue.get()
    assert replayed1.client_event_id == event1.client_event_id
    assert replayed2.client_event_id == event2.client_event_id
    # Timestamps are preserved as original
    assert replayed1.source_timestamp_utc == event1.source_timestamp_utc


@pytest.mark.asyncio
async def test_corrupt_event_rejection(
    mock_rfid: MockRFIDReader, ingestion_service: IngestionService
):
    """Test 12: Corrupt or tampered event signature is rejected by IngestionService."""
    await mock_rfid.start()
    # Build payload with tampered signature
    corrupt_event = mock_rfid._build_signed_payload(
        uid_hash=KNOWN_STUDENT_HASH, tamper_signature=True
    )

    result = await ingestion_service.ingest_rfid_event(corrupt_event, require_hmac=True)
    assert result.status == "REJECTED"
    assert "Invalid HMAC signature" in (result.error_message or "")
