import sqlite3
import uuid
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

import aiosqlite

from app.core.config import settings
from app.core.logging import logger
from app.core.models.events import BaseEdgeTelemetryEvent


class OutboxSyncStatus(StrEnum):
    PENDING = "PENDING"
    SYNCING = "SYNCING"
    SYNCED = "SYNCED"
    FAILED = "FAILED"
    DISPUTED = "DISPUTED"
    DEAD_LETTER = "DEAD_LETTER"


class SQLiteOutbox:
    """
    Durable transactional local outbox running on SQLite in WAL mode.
    Guarantees at-least-once delivery to the cloud backend with idempotent tracking,
    explicit lifecycle state transitions (PENDING, SYNCING, SYNCED, FAILED, DISPUTED, DEAD_LETTER),
    exponential backoff, and dispute flagging on state collisions.
    """

    def __init__(self, db_path: str | Path | None = None, synchronous: str | None = None):
        self.db_path = Path(db_path or settings.sqlite_db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.synchronous = synchronous or settings.EDGE_SQLITE_SYNCHRONOUS
        self._sync_schema_initialized = False

    async def initialize(self) -> None:
        """Configures WAL mode, synchronous pragma, and initializes outbox schema."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA journal_mode = WAL;")
            await db.execute(f"PRAGMA synchronous = {self.synchronous};")
            await db.execute("PRAGMA busy_timeout = 5000;")

            await db.execute("""
                CREATE TABLE IF NOT EXISTS edge_outbox (
                    client_event_id TEXT PRIMARY KEY,
                    device_hardware_uuid TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    payload_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    source_timestamp_utc TEXT NOT NULL,
                    created_at_utc TEXT NOT NULL,
                    is_synced INTEGER NOT NULL DEFAULT 0,
                    sync_status TEXT NOT NULL DEFAULT 'PENDING',
                    idempotency_key TEXT,
                    dispute_reason TEXT,
                    synced_at_utc TEXT,
                    server_ack_id TEXT,
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT,
                    next_retry_at_utc TEXT
                );
            """)

            # Schema migration for existing tables missing new columns
            cursor = await db.execute("PRAGMA table_info(edge_outbox);")
            cols = [row[1] for row in await cursor.fetchall()]
            if "sync_status" not in cols:
                await db.execute(
                    "ALTER TABLE edge_outbox ADD COLUMN sync_status TEXT NOT NULL DEFAULT 'PENDING';"
                )
            if "idempotency_key" not in cols:
                await db.execute("ALTER TABLE edge_outbox ADD COLUMN idempotency_key TEXT;")
            if "dispute_reason" not in cols:
                await db.execute("ALTER TABLE edge_outbox ADD COLUMN dispute_reason TEXT;")
            if "next_retry_at_utc" not in cols:
                await db.execute("ALTER TABLE edge_outbox ADD COLUMN next_retry_at_utc TEXT;")

            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_outbox_unsynced 
                ON edge_outbox (is_synced, created_at_utc) 
                WHERE is_synced = 0;
            """)
            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_outbox_idempotency
                ON edge_outbox (idempotency_key);
            """)
            await db.commit()
            logger.info("SQLite Outbox initialized at %s with WAL mode.", self.db_path)

    async def persist_event(self, event: BaseEdgeTelemetryEvent) -> bool:
        """
        Durable local insert inside an explicit transaction.
        Returns True if inserted, False if client_event_id is already present (duplicate).
        """
        now_utc = datetime.now(UTC).isoformat()
        payload_type = event.__class__.__name__
        payload_json = event.model_dump_json()
        idempotency_key = f"{event.session_id}:{event.client_event_id}"

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("BEGIN IMMEDIATE;")
            cursor = await db.execute(
                """
                INSERT OR IGNORE INTO edge_outbox (
                    client_event_id,
                    device_hardware_uuid,
                    session_id,
                    payload_type,
                    payload_json,
                    source_timestamp_utc,
                    created_at_utc,
                    is_synced,
                    sync_status,
                    idempotency_key,
                    retry_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 'PENDING', ?, 0);
            """,
                (
                    event.client_event_id,
                    event.device_hardware_uuid,
                    event.session_id,
                    payload_type,
                    payload_json,
                    event.source_timestamp_iso,
                    now_utc,
                    idempotency_key,
                ),
            )
            inserted = cursor.rowcount > 0
            await db.commit()
            return inserted

    def _ensure_schema_sync(self, conn: sqlite3.Connection) -> None:
        """Ensures edge_outbox schema exists once per outbox instance for synchronous callers."""
        conn.execute(f"PRAGMA synchronous = {self.synchronous};")
        conn.execute("PRAGMA busy_timeout = 5000;")
        if self._sync_schema_initialized:
            return
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS edge_outbox (
                client_event_id TEXT PRIMARY KEY,
                device_hardware_uuid TEXT NOT NULL,
                session_id TEXT NOT NULL,
                payload_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                source_timestamp_utc TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                is_synced INTEGER NOT NULL DEFAULT 0,
                sync_status TEXT NOT NULL DEFAULT 'PENDING',
                idempotency_key TEXT,
                dispute_reason TEXT,
                synced_at_utc TEXT,
                server_ack_id TEXT,
                retry_count INTEGER NOT NULL DEFAULT 0,
                last_error TEXT,
                next_retry_at_utc TEXT
            );
        """)
        cols = [row[1] for row in conn.execute("PRAGMA table_info(edge_outbox);").fetchall()]
        if "next_retry_at_utc" not in cols:
            conn.execute("ALTER TABLE edge_outbox ADD COLUMN next_retry_at_utc TEXT;")
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_outbox_unsynced
            ON edge_outbox (is_synced, created_at_utc)
            WHERE is_synced = 0;
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_outbox_idempotency
            ON edge_outbox (idempotency_key);
        """)
        self._sync_schema_initialized = True

    def persist_attendance_record_sync(
        self,
        session_id: str,
        student_id: str,
        student_name: str,
        channel: str,
        confidence_score: float,
        source_timestamp_utc: str | None = None,
        device_hardware_uuid: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> tuple[bool, str]:
        """Synchronous durable idempotent outbox insert safe for AnyIO sync routes."""
        import json

        now_utc = datetime.now(UTC).isoformat()
        src_ts = source_timestamp_utc or now_utc
        hw_uuid = device_hardware_uuid or settings.MOCK_GATEWAY_DEVICE_UUID
        idempotency_key = str(uuid.uuid5(uuid.NAMESPACE_OID, f"{session_id}:{student_id}"))
        client_event_id = f"evt-{uuid.uuid4().hex[:12]}"
        payload = {
            "session_id": session_id,
            "student_id": student_id,
            "student_name": student_name,
            "channel": channel,
            "confidence_score": confidence_score,
            "source_timestamp_utc": src_ts,
            "idempotency_key": idempotency_key,
            "metadata": metadata or {},
        }
        payload_json = json.dumps(payload)

        with sqlite3.connect(self.db_path) as conn:
            self._ensure_schema_sync(conn)
            conn.execute("BEGIN IMMEDIATE;")
            existing = conn.execute(
                "SELECT client_event_id FROM edge_outbox WHERE idempotency_key = ? LIMIT 1;",
                (idempotency_key,),
            ).fetchone()
            if existing:
                conn.commit()
                return False, existing[0]

            cursor = conn.execute(
                """
                INSERT INTO edge_outbox (
                    client_event_id,
                    device_hardware_uuid,
                    session_id,
                    payload_type,
                    payload_json,
                    source_timestamp_utc,
                    created_at_utc,
                    is_synced,
                    sync_status,
                    idempotency_key,
                    retry_count
                ) VALUES (?, ?, ?, 'AttendanceAuthorizedEvent', ?, ?, ?, 0, 'PENDING', ?, 0);
            """,
                (
                    client_event_id,
                    hw_uuid,
                    session_id,
                    payload_json,
                    src_ts,
                    now_utc,
                    idempotency_key,
                ),
            )
            inserted = cursor.rowcount > 0
            conn.commit()
            return inserted, client_event_id

    def persist_movement_event_sync(
        self,
        session_id: str,
        student_id: str,
        student_name: str,
        movement_action: str,
        status: str,
        exit_count: int,
        is_checked_out: bool,
        check_out_time: str | None,
        stay_duration_minutes: float | None,
        movement_events: list[dict[str, Any]],
        source_timestamp_utc: str | None = None,
        device_hardware_uuid: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> tuple[bool, str]:
        """Durable idempotent outbox insert for mid-class Check-Out / Re-Entry events."""
        import json

        now_utc = datetime.now(UTC).isoformat()
        src_ts = source_timestamp_utc or now_utc
        hw_uuid = device_hardware_uuid or settings.MOCK_GATEWAY_DEVICE_UUID
        idempotency_key = str(
            uuid.uuid5(
                uuid.NAMESPACE_OID,
                f"mov:{session_id}:{student_id}:{movement_action}:{exit_count}:{src_ts}",
            )
        )
        client_event_id = f"mov-{uuid.uuid4().hex[:12]}"
        payload = {
            "session_id": session_id,
            "student_id": student_id,
            "student_name": student_name,
            "channel": "BARCODE",
            "verification_method": "BARCODE_FAILOVER",
            "status": status,
            "movement_action": movement_action,
            "exit_count": exit_count,
            "is_checked_out": is_checked_out,
            "check_out_time": check_out_time,
            "stay_duration_minutes": stay_duration_minutes,
            "movement_events": movement_events,
            "source_timestamp_utc": src_ts,
            "idempotency_key": idempotency_key,
            "metadata": metadata or {},
        }
        payload_json = json.dumps(payload)

        with sqlite3.connect(self.db_path) as conn:
            self._ensure_schema_sync(conn)
            conn.execute("BEGIN IMMEDIATE;")
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO edge_outbox (
                    client_event_id,
                    device_hardware_uuid,
                    session_id,
                    payload_type,
                    payload_json,
                    source_timestamp_utc,
                    created_at_utc,
                    is_synced,
                    sync_status,
                    idempotency_key,
                    retry_count
                ) VALUES (?, ?, ?, 'BarcodeMovementEvent', ?, ?, ?, 0, 'PENDING', ?, 0);
            """,
                (
                    client_event_id,
                    hw_uuid,
                    session_id,
                    payload_json,
                    src_ts,
                    now_utc,
                    idempotency_key,
                ),
            )
            inserted = cursor.rowcount > 0
            conn.commit()
            return inserted, client_event_id

    async def persist_attendance_record(
        self,
        session_id: str,
        student_id: str,
        student_name: str,
        channel: str,
        confidence_score: float,
        source_timestamp_utc: str | None = None,
        device_hardware_uuid: str = "lenovo-loq-kiosk-01",
        metadata: dict[str, Any] | None = None,
    ) -> tuple[bool, str]:
        """
        Durable idempotent attendance event insert.
        Idempotency key is deterministic: uuid5(NAMESPACE_OID, f"{session_id}:{student_id}")
        Guarantees duplicate attempts within the same session return (False, existing_event_id).
        """
        import json

        now_utc = datetime.now(UTC).isoformat()
        src_ts = source_timestamp_utc or now_utc
        idempotency_key = str(uuid.uuid5(uuid.NAMESPACE_OID, f"{session_id}:{student_id}"))
        client_event_id = f"evt-{uuid.uuid4().hex[:12]}"

        payload = {
            "session_id": session_id,
            "student_id": student_id,
            "student_name": student_name,
            "channel": channel,
            "confidence_score": confidence_score,
            "source_timestamp_utc": src_ts,
            "idempotency_key": idempotency_key,
            "metadata": metadata or {},
        }
        payload_json = json.dumps(payload)

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("BEGIN IMMEDIATE;")
            # Check if idempotency key already exists
            cursor = await db.execute(
                "SELECT client_event_id FROM edge_outbox WHERE idempotency_key = ? LIMIT 1;",
                (idempotency_key,),
            )
            existing = await cursor.fetchone()
            if existing:
                await db.commit()
                return False, existing[0]

            cursor = await db.execute(
                """
                INSERT INTO edge_outbox (
                    client_event_id,
                    device_hardware_uuid,
                    session_id,
                    payload_type,
                    payload_json,
                    source_timestamp_utc,
                    created_at_utc,
                    is_synced,
                    sync_status,
                    idempotency_key,
                    retry_count
                ) VALUES (?, ?, ?, 'AttendanceAuthorizedEvent', ?, ?, ?, 0, 'PENDING', ?, 0);
            """,
                (
                    client_event_id,
                    device_hardware_uuid,
                    session_id,
                    payload_json,
                    src_ts,
                    now_utc,
                    idempotency_key,
                ),
            )
            inserted = cursor.rowcount > 0
            await db.commit()
            return inserted, client_event_id

    async def get_pending_batch(
        self,
        limit: int = 50,
        max_retries: int | None = None,
        respect_backoff: bool = True,
    ) -> list[dict[str, Any]]:
        """Retrieves eligible unsynchronized events respecting backoff and retry limits."""
        now_utc = datetime.now(UTC).isoformat()
        clauses = ["is_synced = 0", "sync_status NOT IN ('DISPUTED', 'DEAD_LETTER')"]
        params: list[Any] = []
        if respect_backoff:
            clauses.append("(next_retry_at_utc IS NULL OR next_retry_at_utc <= ?)")
            params.append(now_utc)
        if max_retries is not None and max_retries > 0:
            clauses.append("retry_count < ?")
            params.append(max_retries)
        params.append(limit)
        where_sql = " AND ".join(clauses)

        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            try:
                cursor = await db.execute(
                    f"""
                    SELECT client_event_id, device_hardware_uuid, session_id,
                           payload_type, payload_json, source_timestamp_utc, retry_count,
                           sync_status, idempotency_key, dispute_reason, next_retry_at_utc
                    FROM edge_outbox
                    WHERE {where_sql}
                    ORDER BY created_at_utc ASC
                    LIMIT ?;
                """,
                    params,
                )
            except sqlite3.OperationalError:
                # Backward-compat for legacy DBs initialized without next_retry_at_utc
                cursor = await db.execute(
                    """
                    SELECT client_event_id, device_hardware_uuid, session_id,
                           payload_type, payload_json, source_timestamp_utc, retry_count,
                           sync_status, idempotency_key, dispute_reason
                    FROM edge_outbox
                    WHERE is_synced = 0 AND sync_status NOT IN ('DISPUTED', 'DEAD_LETTER')
                    ORDER BY created_at_utc ASC
                    LIMIT ?;
                """,
                    (limit,),
                )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def mark_syncing(self, client_event_ids: list[str]) -> None:
        """Transitions events to SYNCING state during an active network sync flight."""
        if not client_event_ids:
            return
        placeholders = ",".join("?" for _ in client_event_ids)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("BEGIN IMMEDIATE;")
            await db.execute(
                f"""
                UPDATE edge_outbox
                SET sync_status = 'SYNCING'
                WHERE client_event_id IN ({placeholders});
                """,
                client_event_ids,
            )
            await db.commit()

    async def acknowledge_sync(self, client_event_id: str, server_ack_id: str) -> bool:
        """
        Marks an event as synchronized ONLY after the backend explicitly returns
        its commit confirmation. Events are never deleted prematurely.
        """
        now_utc = datetime.now(UTC).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("BEGIN IMMEDIATE;")
            cursor = await db.execute(
                """
                UPDATE edge_outbox
                SET is_synced = 1,
                    sync_status = 'SYNCED',
                    synced_at_utc = ?,
                    server_ack_id = ?,
                    last_error = NULL
                WHERE client_event_id = ?;
            """,
                (now_utc, server_ack_id, client_event_id),
            )
            updated = cursor.rowcount > 0
            await db.commit()
            return updated

    async def record_sync_failure(
        self,
        client_event_id: str,
        error_message: str,
        max_retries: int | None = None,
        backoff_seconds: float | None = None,
    ) -> None:
        """Increments retry counter, computes exponential backoff, and dead-letters past max_retries."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("BEGIN IMMEDIATE;")
            cur = await db.execute(
                "SELECT retry_count FROM edge_outbox WHERE client_event_id = ? LIMIT 1;",
                (client_event_id,),
            )
            row = await cur.fetchone()
            new_retry = (row[0] if row else 0) + 1
            if max_retries is not None and max_retries > 0 and new_retry >= max_retries:
                next_status = OutboxSyncStatus.DEAD_LETTER.value
                next_retry_iso = None
            else:
                next_status = OutboxSyncStatus.FAILED.value
                delay = backoff_seconds if backoff_seconds is not None else min(300.0, float(2 ** min(new_retry, 8)))
                next_retry_iso = (datetime.now(UTC) + timedelta(seconds=delay)).isoformat()
            await db.execute(
                """
                UPDATE edge_outbox
                SET retry_count = ?,
                    sync_status = ?,
                    last_error = ?,
                    next_retry_at_utc = ?
                WHERE client_event_id = ?;
            """,
                (new_retry, next_status, error_message, next_retry_iso, client_event_id),
            )
            await db.commit()

    async def flag_dispute(self, client_event_id: str, dispute_reason: str) -> bool:
        """
        Flags an event as DISPUTED when cloud sync encounters conflicting server state
        (e.g., an in-person attendance event conflicts with a remote teacher manual override).
        Prevents silent overwrites and preserves event for faculty review.
        """
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("BEGIN IMMEDIATE;")
            cursor = await db.execute(
                """
                UPDATE edge_outbox
                SET sync_status = 'DISPUTED',
                    dispute_reason = ?
                WHERE client_event_id = ?;
            """,
                (dispute_reason, client_event_id),
            )
            updated = cursor.rowcount > 0
            await db.commit()
            return updated

    async def get_sync_summary(self) -> dict[str, int]:
        """Returns counts of events grouped by sync_status."""
        summary = {status.value: 0 for status in OutboxSyncStatus}
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute(
                    """
                    SELECT sync_status, COUNT(*)
                    FROM edge_outbox
                    GROUP BY sync_status;
                    """
                )
                rows = await cursor.fetchall()
                for status, count in rows:
                    if status in summary:
                        summary[status] = count
                return summary
        except (aiosqlite.Error, sqlite3.OperationalError) as e:
            logger.debug("Outbox table not yet initialized: %s", e)
            return summary

    async def get_unsynced_count(self) -> int:
        """Returns total number of pending unsynchronized events."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute("SELECT COUNT(*) FROM edge_outbox WHERE is_synced = 0;")
                row = await cursor.fetchone()
                return row[0] if row else 0
        except (aiosqlite.Error, sqlite3.OperationalError) as e:
            logger.debug("Outbox table not yet initialized: %s", e)
            return 0

    async def get_event_status(self, client_event_id: str) -> dict[str, Any] | None:
        """Inspects status of a specific event in the outbox."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT * FROM edge_outbox WHERE client_event_id = ?;
            """,
                (client_event_id,),
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def purge_synced_events(self, before_iso_timestamp: str | None = None) -> int:
        """
        Safely purges historical events that have ALREADY been successfully synchronized (is_synced = 1).
        CRITICAL SAFETY INVARIANT: Unsynchronized events (is_synced = 0) can NEVER be purged.
        """
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("BEGIN IMMEDIATE;")
            if before_iso_timestamp:
                cursor = await db.execute(
                    """
                    DELETE FROM edge_outbox
                    WHERE is_synced = 1 AND synced_at_utc < ?;
                """,
                    (before_iso_timestamp,),
                )
            else:
                cursor = await db.execute(
                    """
                    DELETE FROM edge_outbox
                    WHERE is_synced = 1;
                """
                )
            deleted = cursor.rowcount
            await db.commit()
            return deleted
