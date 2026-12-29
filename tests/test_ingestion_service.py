import asyncio

import pytest

from app.services.ingestion_service import IngestionService
from app.services.rfid_simulator import KNOWN_STUDENT_HASH, MockRFIDReader


@pytest.mark.asyncio
async def test_duplicate_event_id_idempotency(
    mock_rfid: MockRFIDReader, ingestion_service: IngestionService
):
    """Test 4: Sending the exact same client_event_id is idempotent (DUPLICATE_IGNORED)."""
    await mock_rfid.start()
    event = mock_rfid.trigger_valid_student_scan()

    # First attempt: COMMITTED
    res1 = await ingestion_service.ingest_rfid_event(event)
    assert res1.status == "COMMITTED"

    # Second attempt with same event: DUPLICATE_IGNORED
    res2 = await ingestion_service.ingest_rfid_event(event)
    assert res2.status == "DUPLICATE_IGNORED"
    assert res2.client_event_id == event.client_event_id


@pytest.mark.asyncio
async def test_rapid_duplicate_scans_debounced(
    mock_rfid: MockRFIDReader, ingestion_service: IngestionService
):
    """Test 5: Rapid consecutive scans of the same card within debounce window are ignored."""
    await mock_rfid.start()
    # First scan
    event1 = mock_rfid.trigger_valid_student_scan()
    res1 = await ingestion_service.ingest_rfid_event(event1, debounce_seconds=3.0)
    assert res1.status == "COMMITTED"

    # Immediate second scan (different event ID, same card and session)
    event2 = mock_rfid.trigger_valid_student_scan()
    assert event1.client_event_id != event2.client_event_id

    res2 = await ingestion_service.ingest_rfid_event(event2, debounce_seconds=3.0)
    assert res2.status == "DUPLICATE_IGNORED"
    assert "Rapid scan debounced" in (res2.error_message or "")


@pytest.mark.asyncio
async def test_simulated_device_cannot_create_production_event(
    mock_rfid: MockRFIDReader, ingestion_service: IngestionService
):
    """Test 8: Server authoritatively assigns is_simulated=True based on device registration."""
    await mock_rfid.start()
    event = mock_rfid.trigger_valid_student_scan()

    result = await ingestion_service.ingest_rfid_event(event)
    assert result.status == "COMMITTED"
    # Even if client claims or desires production, registered device determines is_simulated
    assert result.is_simulated is True

    # Now verify with a registered production device
    prod_event = mock_rfid._build_signed_payload(
        uid_hash=KNOWN_STUDENT_HASH, session_id="session-prod-101"
    )
    prod_event.device_hardware_uuid = "dev-prod-laptop-gateway-001"

    prod_result = await ingestion_service.ingest_rfid_event(prod_event, require_hmac=False)
    assert prod_result.status == "COMMITTED"
    assert prod_result.is_simulated is False


@pytest.mark.asyncio
async def test_two_concurrent_ingestion_requests(
    mock_rfid: MockRFIDReader, ingestion_service: IngestionService
):
    """Test 17: Concurrent ingestion requests for the same event handle race conditions safely."""
    await mock_rfid.start()
    event = mock_rfid.trigger_valid_student_scan()

    # Dispatch two concurrent ingest tasks
    res1, res2 = await asyncio.gather(
        ingestion_service.ingest_rfid_event(event), ingestion_service.ingest_rfid_event(event)
    )

    statuses = {res1.status, res2.status}
    # One must be COMMITTED and the other must be DUPLICATE_IGNORED
    assert "COMMITTED" in statuses
    assert "DUPLICATE_IGNORED" in statuses


@pytest.mark.asyncio
async def test_nonce_replay_with_different_event_id_rejected(
    mock_rfid: MockRFIDReader, ingestion_service: IngestionService
):
    """Test Part A Item 10: Nonce replay rejection when same nonce is presented under a different event ID."""
    await mock_rfid.start()
    event1 = mock_rfid.trigger_valid_student_scan()

    res1 = await ingestion_service.ingest_rfid_event(event1)
    assert res1.status == "COMMITTED"

    # Attacker creates a fresh event ID but reuses event1's nonce
    replayed_payload = mock_rfid._build_signed_payload(
        uid_hash=KNOWN_STUDENT_HASH,
        session_id="session-different-999",
    )
    # Tamper event to reuse the old nonce
    replayed_payload.nonce = event1.nonce

    res2 = await ingestion_service.ingest_rfid_event(replayed_payload, require_hmac=False)
    assert res2.status == "REJECTED"
    assert "Nonce replay detected" in (res2.error_message or "")
