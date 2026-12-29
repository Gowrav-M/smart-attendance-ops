from pathlib import Path

import pytest

from app.db.outbox import SQLiteOutbox
from app.services.rfid_simulator import MockRFIDReader


@pytest.mark.asyncio
async def test_event_remains_until_explicit_acknowledgment(
    outbox: SQLiteOutbox, mock_rfid: MockRFIDReader
):
    """Test 18: Event remains in outbox as unsynchronized until explicit server acknowledgment."""
    await mock_rfid.start()
    event = mock_rfid.trigger_valid_student_scan()

    # 1. Persist event locally
    inserted = await outbox.persist_event(event)
    assert inserted is True
    assert await outbox.get_unsynced_count() == 1

    # 2. Inspect record: must have is_synced = 0
    record = await outbox.get_event_status(event.client_event_id)
    assert record is not None
    assert record["is_synced"] == 0
    assert record["synced_at_utc"] is None

    # 3. Explicit server acknowledgment
    ack_success = await outbox.acknowledge_sync(event.client_event_id, server_ack_id="ack-srv-999")
    assert ack_success is True

    # 4. Now verified as synced
    record_synced = await outbox.get_event_status(event.client_event_id)
    assert record_synced["is_synced"] == 1
    assert record_synced["server_ack_id"] == "ack-srv-999"
    assert await outbox.get_unsynced_count() == 0


@pytest.mark.asyncio
async def test_sqlite_process_restart(temp_db_path: Path, mock_rfid: MockRFIDReader):
    """Test 13: SQLite WAL database cleanly survives process restart."""
    await mock_rfid.start()
    event = mock_rfid.trigger_valid_student_scan()

    # Process 1: write event
    box1 = SQLiteOutbox(db_path=temp_db_path)
    await box1.initialize()
    await box1.persist_event(event)
    del box1  # Shutdown process 1

    # Process 2: restart
    box2 = SQLiteOutbox(db_path=temp_db_path)
    await box2.initialize()
    assert await box2.get_unsynced_count() == 1


@pytest.mark.asyncio
async def test_sqlite_outbox_recovery(temp_db_path: Path, mock_rfid: MockRFIDReader):
    """Test 14: Recovered outbox can query and retrieve intact pending batch."""
    await mock_rfid.start()
    event1 = mock_rfid.trigger_valid_student_scan()
    event2 = mock_rfid.trigger_valid_faculty_scan()

    box1 = SQLiteOutbox(db_path=temp_db_path)
    await box1.initialize()
    await box1.persist_event(event1)
    await box1.persist_event(event2)
    del box1  # Shutdown

    # Recover in process 2
    box2 = SQLiteOutbox(db_path=temp_db_path)
    await box2.initialize()
    pending = await box2.get_pending_batch(limit=10)
    assert len(pending) == 2
    client_ids = [p["client_event_id"] for p in pending]
    assert event1.client_event_id in client_ids
    assert event2.client_event_id in client_ids


@pytest.mark.asyncio
async def test_cloud_failure_and_retry(outbox: SQLiteOutbox, mock_rfid: MockRFIDReader):
    """Test 15: Upstream failures increment retry count while event remains durable."""
    await mock_rfid.start()
    event = mock_rfid.trigger_valid_student_scan()
    await outbox.persist_event(event)

    # Simulate cloud network failure
    await outbox.record_sync_failure(
        event.client_event_id, error_message="HTTP 503 Service Unavailable"
    )

    record = await outbox.get_event_status(event.client_event_id)
    assert record["retry_count"] == 1
    assert "HTTP 503" in record["last_error"]
    assert record["is_synced"] == 0  # Still unsynced!


@pytest.mark.asyncio
async def test_duplicate_cloud_acknowledgment_idempotent(
    outbox: SQLiteOutbox, mock_rfid: MockRFIDReader
):
    """Test 16: Duplicate acknowledgment messages are safe and idempotent."""
    await mock_rfid.start()
    event = mock_rfid.trigger_valid_student_scan()
    await outbox.persist_event(event)

    # First acknowledgment
    ack1 = await outbox.acknowledge_sync(event.client_event_id, server_ack_id="ack-srv-101")
    assert ack1 is True

    # Duplicate acknowledgment
    ack2 = await outbox.acknowledge_sync(event.client_event_id, server_ack_id="ack-srv-101")
    assert ack2 is True  # Succeeds idempotently

    record = await outbox.get_event_status(event.client_event_id)
    assert record["is_synced"] == 1


@pytest.mark.asyncio
async def test_unsynchronized_events_cannot_be_purged(
    outbox: SQLiteOutbox, mock_rfid: MockRFIDReader
):
    """Test Part A Item 13: Verify that unsynchronized outbox events cannot be purged."""
    await mock_rfid.start()
    event_unsynced = mock_rfid.trigger_valid_student_scan()
    event_synced = mock_rfid.trigger_valid_faculty_scan()

    await outbox.persist_event(event_unsynced)
    await outbox.persist_event(event_synced)

    # Sync only event_synced
    await outbox.acknowledge_sync(event_synced.client_event_id, server_ack_id="ack-srv-202")

    assert await outbox.get_unsynced_count() == 1

    # Attempt purge
    deleted_count = await outbox.purge_synced_events()
    assert deleted_count == 1  # Only the synced event was purged

    # Unsynced event MUST still exist in outbox
    unsynced_status = await outbox.get_event_status(event_unsynced.client_event_id)
    assert unsynced_status is not None
    assert unsynced_status["is_synced"] == 0
    assert await outbox.get_unsynced_count() == 1

    # Synced event should be gone
    synced_status = await outbox.get_event_status(event_synced.client_event_id)
    assert synced_status is None
