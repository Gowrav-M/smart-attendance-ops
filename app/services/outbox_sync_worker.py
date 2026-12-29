"""
Offline-First Outbox Synchronization Worker.
Safely synchronizes local SQLite outbox records to the upstream cloud backend.
Handles network outages, retries with exponential backoff, prevents duplicate delivery
via deterministic idempotency keys, and flags conflicting state as DISPUTED.
"""

import asyncio
from datetime import UTC, datetime
from typing import Any, Protocol

from app.core.logging import logger
from app.db.outbox import SQLiteOutbox


class UpstreamSyncClient(Protocol):
    """Protocol for upstream cloud synchronization client (e.g., Supabase / Cloud REST)."""

    async def is_reachable(self) -> bool: ...

    async def push_attendance_event(self, event_record: dict[str, Any]) -> dict[str, Any]:
        """
        Pushes an event to the cloud.
        Returns dict with:
          - "success": bool
          - "ack_id": str | None
          - "conflict": bool (True if cloud state conflicts with this event)
          - "conflict_reason": str | None
          - "error": str | None
        """
        ...


class MockUpstreamClient:
    """Mock upstream client for testing and offline edge execution."""

    def __init__(self, online: bool = True, conflict_ids: set[str] | None = None):
        self.online = online
        self.conflict_ids = conflict_ids or set()
        self.pushed_events: list[dict[str, Any]] = []

    async def is_reachable(self) -> bool:
        return self.online

    async def push_attendance_event(self, event_record: dict[str, Any]) -> dict[str, Any]:
        if not self.online:
            return {
                "success": False,
                "ack_id": None,
                "conflict": False,
                "error": "Network unreachable",
            }

        cid = event_record.get("client_event_id", "")
        if cid in self.conflict_ids:
            return {
                "success": False,
                "ack_id": None,
                "conflict": True,
                "conflict_reason": "Conflicting server record: faculty manual override exists.",
                "error": "Conflict with authoritative server state",
            }

        self.pushed_events.append(event_record)
        return {
            "success": True,
            "ack_id": f"srv-ack-{cid[:8]}",
            "conflict": False,
            "error": None,
        }


class OutboxSyncWorker:
    """
    Background worker that monitors the SQLite outbox and flushes pending batches
    whenever network connectivity is available.
    """

    def __init__(
        self,
        outbox: SQLiteOutbox,
        client: UpstreamSyncClient | None = None,
        batch_size: int = 50,
        sync_interval_seconds: float = 5.0,
        max_retries: int = 5,
    ):
        self.outbox = outbox
        self.client = client or MockUpstreamClient(online=False)
        self.batch_size = batch_size
        self.sync_interval_seconds = sync_interval_seconds
        self.max_retries = max_retries
        self._running = False
        self._task: asyncio.Task | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake_event: asyncio.Event | None = None
        self._sync_lock = asyncio.Lock()
        self.last_sync_utc: str | None = None
        self.last_sync_result: dict[str, Any] = {"status": "INITIALIZED"}

    async def start(self) -> None:
        """Starts background sync loop."""
        if self._running:
            return
        self._loop = asyncio.get_running_loop()
        self._wake_event = asyncio.Event()
        self._running = True
        self._task = asyncio.create_task(self._sync_loop())
        logger.info("OutboxSyncWorker started (interval: %.1fs)", self.sync_interval_seconds)

    def request_immediate_sync(self) -> None:
        """Thread-safe signal waking the background sync loop immediately after enqueue."""
        if self._loop and self._wake_event and not self._loop.is_closed():
            try:
                self._loop.call_soon_threadsafe(self._wake_event.set)
            except RuntimeError:
                pass

    async def stop(self) -> None:
        """Stops background sync loop."""
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("OutboxSyncWorker stopped.")

    async def sync_once(self) -> dict[str, Any]:
        """Executes a serialized flush of eligible pending outbox events with bounded concurrency."""
        async with self._sync_lock:
            result = {
                "timestamp": datetime.now(UTC).isoformat(),
                "online": False,
                "synced_count": 0,
                "failed_count": 0,
                "disputed_count": 0,
                "pending_remaining": 0,
            }

            reachable = await self.client.is_reachable()
            result["online"] = reachable

            if not reachable:
                result["pending_remaining"] = await self.outbox.get_unsynced_count()
                self.last_sync_result = result
                return result

            batch = await self.outbox.get_pending_batch(
                limit=self.batch_size,
                max_retries=self.max_retries,
                respect_backoff=True,
            )
            if not batch:
                result["pending_remaining"] = await self.outbox.get_unsynced_count()
                self.last_sync_result = result
                return result

            # Mark in-flight events as SYNCING
            client_ids = [item["client_event_id"] for item in batch]
            await self.outbox.mark_syncing(client_ids)

            sem = asyncio.Semaphore(4)

            async def _push_one(record: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None, Exception | None]:
                async with sem:
                    try:
                        return record, await self.client.push_attendance_event(record), None
                    except Exception as exc:
                        return record, None, exc

            outcomes = await asyncio.gather(*(_push_one(rec) for rec in batch))

            for record, resp, exc in outcomes:
                cid = record["client_event_id"]
                if exc is not None:
                    logger.error("Exception during outbox sync for %s: %s", cid, exc)
                    await self.outbox.record_sync_failure(cid, str(exc), max_retries=self.max_retries)
                    result["failed_count"] += 1
                    continue
                assert resp is not None
                if resp.get("success"):
                    ack_id = resp.get("ack_id") or f"ack-{cid[:8]}"
                    await self.outbox.acknowledge_sync(cid, ack_id)
                    result["synced_count"] += 1
                elif resp.get("conflict"):
                    reason = resp.get("conflict_reason") or "Conflict with server state"
                    await self.outbox.flag_dispute(cid, reason)
                    result["disputed_count"] += 1
                    logger.warning("Event %s flagged as DISPUTED: %s", cid, reason)
                else:
                    err = resp.get("error") or "Unknown upstream error"
                    await self.outbox.record_sync_failure(cid, err, max_retries=self.max_retries)
                    result["failed_count"] += 1

            result["pending_remaining"] = await self.outbox.get_unsynced_count()
            self.last_sync_utc = result["timestamp"]
            self.last_sync_result = result
            return result

    async def _sync_loop(self) -> None:
        while self._running:
            try:
                await self.sync_once()
            except Exception as e:
                logger.warning("Error in OutboxSyncWorker loop: %s", e)
            if self._wake_event is not None:
                try:
                    await asyncio.wait_for(self._wake_event.wait(), timeout=self.sync_interval_seconds)
                except asyncio.TimeoutError:
                    pass
                self._wake_event.clear()
            else:
                await asyncio.sleep(self.sync_interval_seconds)
