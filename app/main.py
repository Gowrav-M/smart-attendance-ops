"""
Smart Attendance Edge Gateway & Classroom Kiosk Server.
Main application entry point orchestrating local physical camera capture,
15-state biometric authorization, outbox synchronization, and local browser kiosk hosting.
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.auth import router as auth_router
from app.api.biometrics import router as biometrics_router
from app.api.hermes import router as hermes_router
from app.api.kiosk import get_stream_manager
from app.api.kiosk import router as kiosk_router
from app.api.outbox import get_outbox, get_sync_worker
from app.api.outbox import router as outbox_router
from app.core.logging import logger

STATIC_DIR = Path(__file__).resolve().parent / "static"
KIOSK_INDEX = STATIC_DIR / "kiosk" / "index.html"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle: boots durable outbox, camera manager, and sync worker."""
    logger.info("Initializing Smart Attendance Edge Gateway...")

    # 1. Initialize SQLite Outbox
    outbox = get_outbox()
    await outbox.initialize()

    # 2. Start Background Outbox Sync Worker
    worker = get_sync_worker()
    await worker.start()

    # 3. Boot Local Camera Stream Manager
    camera_mgr = get_stream_manager()

    yield

    # Teardown
    logger.info("Shutting down Smart Attendance Edge Gateway...")
    await worker.stop()
    if hasattr(worker.client, "aclose"):
        await worker.client.aclose()
    camera_mgr.stop()


app = FastAPI(
    title="Smart Attendance Edge Gateway",
    description="Local classroom attendance edge server with multi-gate biometric authorization",
    version="1.0.0",
    lifespan=lifespan,
)

# Strict CORS: only permit localhost and local private network origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

# Mount Routers
app.include_router(kiosk_router)
app.include_router(outbox_router)
app.include_router(auth_router)
app.include_router(biometrics_router)
app.include_router(hermes_router)

# Mount Static Assets
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def root_redirect():
    """Redirects base URL to the classroom kiosk."""
    return RedirectResponse(url="/kiosk")


@app.get("/kiosk", include_in_schema=False)
def serve_kiosk_ui():
    """Serves the modular classroom kiosk single-page interface."""
    if KIOSK_INDEX.exists():
        return FileResponse(str(KIOSK_INDEX), media_type="text/html")
    return {"error": "Kiosk static bundle not found"}


@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint for edge monitoring."""
    camera_mgr = get_stream_manager()
    outbox = get_outbox()
    unsynced = await outbox.get_unsynced_count()
    return {
        "status": "HEALTHY",
        "camera_available": camera_mgr.camera_available,
        "camera_name": camera_mgr.camera_name,
        "session_id": camera_mgr.session_id,
        "outbox_unsynced_count": unsynced,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=False)
