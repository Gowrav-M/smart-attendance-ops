"""
Offline Outbox REST API Router.
Exposes sync queue status, dispute inspections, and manual cloud sync triggers.
"""

from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel

from app.core.admin_auth import get_admin_auth_service
from app.core.config import settings
from app.db.outbox import SQLiteOutbox
from app.services.cloud_sync_client import CloudSupabaseClient
from app.services.outbox_sync_worker import OutboxSyncWorker

router = APIRouter(prefix="/api/v1/outbox", tags=["Outbox Synchronization"])

_outbox: SQLiteOutbox | None = None
_sync_worker: OutboxSyncWorker | None = None


def get_outbox() -> SQLiteOutbox:
    global _outbox
    if _outbox is None:
        _outbox = SQLiteOutbox()
    return _outbox


def set_outbox(outbox: SQLiteOutbox) -> None:
    global _outbox
    _outbox = outbox


def get_sync_worker() -> OutboxSyncWorker:
    global _sync_worker
    if _sync_worker is None:
        box = get_outbox()
        _sync_worker = OutboxSyncWorker(
            outbox=box,
            client=CloudSupabaseClient(),
            batch_size=settings.EDGE_OUTBOX_BATCH_SIZE,
            sync_interval_seconds=settings.EDGE_SYNC_INTERVAL_SECONDS,
            max_retries=settings.EDGE_SYNC_MAX_RETRIES,
        )
    return _sync_worker


def set_sync_worker(worker: OutboxSyncWorker) -> None:
    global _sync_worker
    _sync_worker = worker


class OutboxStatusResponse(BaseModel):
    summary: dict[str, int]
    unsynced_count: int
    last_sync_utc: str | None
    last_sync_result: dict[str, Any]


class OutboxSyncResponse(BaseModel):
    success: bool
    result: dict[str, Any]


@router.get("/status", response_model=OutboxStatusResponse)
async def get_outbox_status() -> OutboxStatusResponse:
    """Returns the current state of local SQLite outbox queue."""
    box = get_outbox()
    worker = get_sync_worker()
    summary = await box.get_sync_summary()
    unsynced = await box.get_unsynced_count()
    return OutboxStatusResponse(
        summary=summary,
        unsynced_count=unsynced,
        last_sync_utc=worker.last_sync_utc,
        last_sync_result=worker.last_sync_result,
    )


@router.post("/sync", response_model=OutboxSyncResponse)
async def trigger_outbox_sync(request: Request) -> OutboxSyncResponse:
    """Triggers an immediate synchronization pass of the offline outbox to cloud backend."""
    client_host = request.client.host if request.client else ""
    is_proxied = bool(
        request.headers.get("x-forwarded-for")
        or request.headers.get("forwarded")
        or request.headers.get("x-real-ip")
    )
    if client_host not in ("127.0.0.1", "localhost", "::1", "testclient") or is_proxied:
        auth_header = request.headers.get("Authorization", "")
        token = auth_header[7:].strip() if auth_header.startswith("Bearer ") else request.cookies.get("sb-access-token", "")
        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Admin Bearer token required to trigger remote outbox sync.",
            )
        await get_admin_auth_service().verify_admin_token(token)

    worker = get_sync_worker()
    res = await worker.sync_once()
    return OutboxSyncResponse(
        success=res.get("online", False),
        result=res,
    )
