import tempfile
from pathlib import Path

import pytest

from app.db.outbox import OutboxSyncStatus, SQLiteOutbox
from app.services.outbox_sync_worker import MockUpstreamClient, OutboxSyncWorker


@pytest.fixture
async def temp_outbox():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test_outbox.db"
        box = SQLiteOutbox(db_path=db_path)
        await box.initialize()
        yield box


@pytest.mark.asyncio
async def test_idempotent_attendance_event_persistence(temp_outbox: SQLiteOutbox):
    # First insertion succeeds
    inserted1, event_id1 = await temp_outbox.persist_attendance_record(
        session_id="CSE-501-TEST",
        student_id="4MN24CI014",
        student_name="Gowrav M",
        channel="FACE_BIOMETRIC",
        confidence_score=0.92,
    )
    assert inserted1 is True
    assert event_id1.startswith("evt-")

    # Duplicate insertion for same session + student is blocked idempotently
    inserted2, event_id2 = await temp_outbox.persist_attendance_record(
        session_id="CSE-501-TEST",
        student_id="4MN24CI014",
        student_name="Gowrav M",
        channel="FACE_BIOMETRIC",
        confidence_score=0.95,
    )
    assert inserted2 is False
    assert event_id2 == event_id1

    # Check status
    status = await temp_outbox.get_event_status(event_id1)
    assert status["sync_status"] == OutboxSyncStatus.PENDING
    assert status["is_synced"] == 0


@pytest.mark.asyncio
async def test_outbox_sync_worker_offline_preserves_pending(temp_outbox: SQLiteOutbox):
    await temp_outbox.persist_attendance_record(
        session_id="CSE-501-TEST",
        student_id="4MN24CI014",
        student_name="Gowrav M",
        channel="FACE_BIOMETRIC",
        confidence_score=0.90,
    )

    client = MockUpstreamClient(online=False)
    worker = OutboxSyncWorker(outbox=temp_outbox, client=client)

    result = await worker.sync_once()
    assert result["online"] is False
    assert result["synced_count"] == 0
    assert result["pending_remaining"] == 1

    summary = await temp_outbox.get_sync_summary()
    assert summary[OutboxSyncStatus.PENDING] == 1


@pytest.mark.asyncio
async def test_outbox_sync_worker_online_success(temp_outbox: SQLiteOutbox):
    _, event_id = await temp_outbox.persist_attendance_record(
        session_id="CSE-501-TEST",
        student_id="4MN24CI014",
        student_name="Gowrav M",
        channel="FACE_BIOMETRIC",
        confidence_score=0.88,
    )

    client = MockUpstreamClient(online=True)
    worker = OutboxSyncWorker(outbox=temp_outbox, client=client)

    result = await worker.sync_once()
    assert result["online"] is True
    assert result["synced_count"] == 1
    assert result["pending_remaining"] == 0

    record = await temp_outbox.get_event_status(event_id)
    assert record["sync_status"] == OutboxSyncStatus.SYNCED
    assert record["is_synced"] == 1
    assert record["server_ack_id"].startswith("srv-ack-")


@pytest.mark.asyncio
async def test_outbox_sync_worker_flags_disputes(temp_outbox: SQLiteOutbox):
    _, event_id = await temp_outbox.persist_attendance_record(
        session_id="CSE-501-TEST",
        student_id="4MN24CI014",
        student_name="Gowrav M",
        channel="FACE_BIOMETRIC",
        confidence_score=0.85,
    )

    # Cloud backend has a conflict for this event
    client = MockUpstreamClient(online=True, conflict_ids={event_id})
    worker = OutboxSyncWorker(outbox=temp_outbox, client=client)

    result = await worker.sync_once()
    assert result["disputed_count"] == 1

    record = await temp_outbox.get_event_status(event_id)
    assert record["sync_status"] == OutboxSyncStatus.DISPUTED
    assert record["is_synced"] == 0
    assert "faculty manual override" in record["dispute_reason"]
