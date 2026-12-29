"""
Classroom Camera Stream Manager & Biometric Telemetry Broadcaster.
Owns the local physical camera (DirectShow Index 1) on the Lenovo LOQ laptop,
runs continuous computer-vision biometric verification, encodes low-latency MJPEG video,
and broadcasts 15-state structured JSON telemetry to connected WebSocket clients.
Strictly local; zero transmission of raw frames outside localhost.
"""

import asyncio
import json
import os
import sqlite3
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import cv2
import numpy as np

from app.core.logging import logger
from app.db.outbox import SQLiteOutbox
from app.services.barcode_reader import ZXingBarcodeReader
from app.services.biometric_verification_orchestrator import (
    BiometricVerificationOrchestrator,
    OrchestratedVerificationResult,
    PipelineStage,
)
from app.services.camera_sources.directshow_discovery import find_physical_laptop_camera_index
from app.services.session_lifecycle import SessionLifecycleEngine

IST = ZoneInfo("Asia/Kolkata")
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
COHORT_SEED_PATH = _PROJECT_ROOT / "data" / "seeds" / "authoritative_cohort.json"
TIMETABLE_SEED_PATH = _PROJECT_ROOT / "data" / "seeds" / "mit_5th_sem_timetable.json"
ENROLLED_METADATA_PATH = _PROJECT_ROOT / "data" / "embeddings" / "enrolled_faces_metadata.json"
ATTENDANCE_DB_PATH = _PROJECT_ROOT / "data" / "attendance.db"

DEFAULT_STUDENT_ENTRY = {
    "name": "Gowrav M",
    "department": "5th Sem CSE (AI & ML)",
    "college": "MIT Thandavapura",
}


def _format_student_name(raw_name: str | None, fallback_usn: str) -> str:
    """Normalizes ALL-CAPS institutional student names cleanly while preserving mixed-case names."""
    cleaned = " ".join(str(raw_name or "").strip().split())
    if not cleaned:
        return fallback_usn
    if cleaned.isupper():
        return ".".join(part.title() for part in cleaned.split("."))
    return cleaned


def _merge_enrolled_metadata(registry: dict[str, dict[str, str]]) -> None:
    """Merges student names from local enrolled_faces_metadata.json into the registry."""
    if not ENROLLED_METADATA_PATH.exists():
        return
    try:
        meta = json.loads(ENROLLED_METADATA_PATH.read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            return
        for raw_usn, entry in meta.items():
            usn = str(raw_usn or "").upper().strip()
            if not usn or usn.startswith("1MS21CS") or not isinstance(entry, dict):
                continue
            raw_name = entry.get("student_name") or entry.get("full_name") or entry.get("name")
            existing = registry.get(usn, {})
            resolved = _format_student_name(raw_name, existing.get("name") or usn)
            registry[usn] = {
                "name": resolved,
                "department": existing.get("department") or "5th Sem CSE (AI & ML)",
                "college": existing.get("college") or "MIT Thandavapura",
            }
    except Exception as exc:
        logger.warning("Failed to merge enrolled_faces_metadata.json into registry: %s", exc)


def load_initial_student_registry() -> dict[str, dict[str, str]]:
    """Loads active Section 5A cohort students from seed JSON, local SQLite DB, and enrolled metadata."""
    registry: dict[str, dict[str, str]] = {"4MN24CI014": dict(DEFAULT_STUDENT_ENTRY)}
    if COHORT_SEED_PATH.exists():
        try:
            with open(COHORT_SEED_PATH, encoding="utf-8") as f:
                data = json.load(f)
            for item in data.get("students", []):
                usn = str(item.get("usn") or "").upper().strip()
                raw_name = str(item.get("name") or item.get("full_name") or "").strip()
                if usn and not usn.startswith("1MS21CS"):
                    registry[usn] = {
                        "name": _format_student_name(raw_name, usn),
                        "department": item.get("department") or "5th Sem CSE (AI & ML)",
                        "college": "MIT Thandavapura",
                    }
        except Exception as exc:
            logger.warning("Failed to load cohort seed registry: %s", exc)

    if ATTENDANCE_DB_PATH.exists():
        try:
            with sqlite3.connect(ATTENDANCE_DB_PATH) as conn:
                tables = {
                    r[0]
                    for r in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                if "aggregate_attendance_summaries" in tables:
                    for usn_raw, name_raw in conn.execute(
                        """
                        SELECT DISTINCT UPPER(TRIM(student_id)), TRIM(student_name)
                        FROM aggregate_attendance_summaries
                        WHERE student_id LIKE '4MN%' AND student_name IS NOT NULL AND TRIM(student_name) != ''
                        """
                    ).fetchall():
                        if usn_raw and usn_raw not in registry:
                            registry[usn_raw] = {
                                "name": _format_student_name(name_raw, usn_raw),
                                "department": "5th Sem CSE (AI & ML)",
                                "college": "MIT Thandavapura",
                            }
        except Exception as exc:
            logger.debug("SQLite cohort roster lookup skipped: %s", exc)

    _merge_enrolled_metadata(registry)
    return registry


STUDENT_REGISTRY = load_initial_student_registry()


def _enqueue_ws_latest(queue: asyncio.Queue, telemetry: dict[str, Any]) -> None:
    """Loop-thread callback that drops stale queued frames before enqueuing latest telemetry."""
    try:
        while queue.qsize() >= 2:
            queue.get_nowait()
    except asyncio.QueueEmpty:
        pass
    try:
        queue.put_nowait(telemetry)
    except asyncio.QueueFull:
        pass


class CameraStreamManager:
    """
    Manages physical camera acquisition, frame processing via BiometricVerificationOrchestrator,
    MJPEG streaming buffer generation, and real-time WebSocket telemetry distribution.
    """

    def __init__(
        self,
        camera_index: int | None = None,
        session_id: str = "CSE-AIML-502-SANDHYA",
        diagnostic_mode: bool = False,
        mirror_camera: bool = True,
        outbox: SQLiteOutbox | None = None,
        session_engine: SessionLifecycleEngine | None = None,
    ):
        self.camera_index = camera_index
        self.session_id = session_id
        self.manual_subject_code: str | None = None
        self.manual_session_id: str | None = None
        self.manual_session_meta: dict[str, Any] | None = None
        self.force_standby: bool = False
        self._active_kiosk_context: dict[str, Any] | None = None
        self.diagnostic_mode = diagnostic_mode
        self.mirror_camera = mirror_camera
        self.session_status: str = "IN_PROGRESS"
        self.outbox = outbox or SQLiteOutbox()
        self.session_engine = session_engine or SessionLifecycleEngine()

        self.orchestrator: BiometricVerificationOrchestrator | None = None
        self._running = False
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

        self.latest_jpeg: bytes | None = None
        self.latest_telemetry: dict[str, Any] = {}
        self.ws_clients: set[asyncio.Queue] = set()
        self._ws_loops: dict[asyncio.Queue, asyncio.AbstractEventLoop] = {}
        self._ws_lock = threading.Lock()
        self._last_frame_request_mono: float = 0.0
        self._latest_raw_frame: np.ndarray | None = None
        self._last_gallery_check_mono: float = 0.0
        self._last_registry_refresh_mono: float = 0.0
        self._last_session_check_mono: float = 0.0
        self.barcode_reader = ZXingBarcodeReader()
        self._last_barcode_frame_mono: float = 0.0
        self._last_barcode_payload: str | None = None
        self._last_barcode_trigger_mono: float = 0.0
        self._last_movement_banner: dict[str, Any] | None = None
        self._last_movement_banner_until_mono: float = 0.0

        self.fps: float = 30.0
        self.camera_available: bool = False
        self.camera_name: str = "Uninitialized"

    def _determine_ui_state(self, result: OrchestratedVerificationResult) -> str:
        """Maps orchestrator pipeline stage and signals to the 15 required UI states."""
        if not self.camera_available:
            return "CAMERA_UNAVAILABLE"

        stage = result.stage
        if stage == PipelineStage.AWAITING_FACE:
            return "IDLE"
        if stage == PipelineStage.FACE_DETECTED:
            return "FACE_DETECTED"
        if stage == PipelineStage.PAD_EVALUATING:
            return "AUTHENTICATING"
        if stage == PipelineStage.LIVENESS_EVALUATING:
            return "LIVENESS_CHALLENGE"
        if stage == PipelineStage.VERIFIED_READY:
            return "VERIFIED_READY"
        if stage == PipelineStage.ATTENDANCE_RECORDED:
            return "ATTENDANCE_RECORDED"
        if stage == PipelineStage.WAITING_FOR_NEXT_STUDENT:
            return "WAITING_FOR_NEXT_STUDENT"
        if stage == PipelineStage.SPOOF_DETECTED:
            return "SPOOF_SUSPECTED"
        if stage == PipelineStage.RETRY_GUIDED:
            # Differentiate ambiguous face match vs poor lighting/blur
            if result.status_message and "Ambiguous" in result.status_message:
                return "AMBIGUOUS"
            if result.status_message and (
                "lighting" in result.status_message.lower()
                or "blur" in result.status_message.lower()
            ):
                return "POOR_QUALITY"
            if result.student_name == "Unknown Person" or result.student_id is None:
                return "UNKNOWN_FACE"
            return "AMBIGUOUS"
        if stage == PipelineStage.ATTENDANCE_AUTHORIZED:
            return "VERIFIED"
        if stage == PipelineStage.ACCESS_DENIED:
            if not result.barcode_override_allowed:
                return "FACULTY_REVIEW"
            return "BARCODE_FALLBACK"

        return "IDLE"

    def initialize_orchestrator(self) -> None:
        """Initializes the multi-gate computer vision orchestrator."""
        self.orchestrator = BiometricVerificationOrchestrator(
            session_id=self.session_id,
            diagnostic_mode=self.diagnostic_mode,
            mirror_mode=self.mirror_camera,
        )

    def start(self) -> None:
        """Starts background video capture and telemetry thread."""
        if self._running:
            return
        if self.orchestrator is None:
            self.initialize_orchestrator()

        self._running = True
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()
        logger.info("CameraStreamManager started in background.")

    def stop(self) -> None:
        """Stops background video capture thread."""
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self.camera_available = False
        logger.info("CameraStreamManager stopped.")

    def _open_camera(self) -> cv2.VideoCapture | None:
        """Attempts to open the physical laptop camera via DirectShow."""
        idx = self.camera_index
        name = "Camera"
        if idx is None:
            try:
                idx, name = find_physical_laptop_camera_index()
            except RuntimeError as e:
                logger.warning("Physical camera discovery error: %s", e)
                idx = 1
                name = "DirectShow Camera 1"

        self.camera_name = name
        logger.info("Opening physical camera stream: '%s' at Index %d", name, idx)
        cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
        if not cap.isOpened():
            # Fallback to default index 0 if index 1 failed
            cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
            if not cap.isOpened():
                logger.error("Could not open physical webcam on index %d or 0.", idx)
                return None

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def _generate_synthetic_standby_frame(self, msg: str = "CAMERA STANDBY") -> np.ndarray:
        """Generates a synthetic frame when physical camera is unavailable."""
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        frame[:] = (15, 23, 42)  # Dark slate background
        cv2.putText(
            frame,
            "MAHARAJA INSTITUTE OF TECHNOLOGY THANDAVAPURA",
            (240, 280),
            cv2.FONT_HERSHEY_DUPLEX,
            0.8,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            msg,
            (440, 360),
            cv2.FONT_HERSHEY_DUPLEX,
            0.7,
            (0, 180, 255),
            1,
            cv2.LINE_AA,
        )
        return frame

    def _capture_loop(self) -> None:
        """Continuous camera capture, vision processing, and telemetry serialization."""
        cap = self._open_camera()
        self.camera_available = cap is not None and cap.isOpened()

        cycle_times: list[float] = []
        black_frame_count: int = 0

        while self._running:
            t0 = time.perf_counter()
            try:
                if cap is None or not cap.isOpened():
                    self.camera_available = False
                    frame = self._generate_synthetic_standby_frame("CAMERA DISCONNECTED OR UNAVAILABLE")
                    time.sleep(0.1)
                    # Attempt to reopen camera periodically
                    cap = self._open_camera()
                    self.camera_available = cap is not None and cap.isOpened()
                    black_frame_count = 0
                else:
                    ret, raw_frame = cap.read()
                    if not ret or raw_frame is None:
                        self.camera_available = False
                        frame = self._generate_synthetic_standby_frame("WAITING FOR VIDEO HARDWARE...")
                        time.sleep(0.05)
                    elif float(np.mean(raw_frame)) < 1.0:
                        # DirectShow starved / corrupted zero-brightness stream watchdog
                        black_frame_count += 1
                        if black_frame_count >= 15:
                            logger.warning(
                                "Detected 15 consecutive black frames from camera. Recycling DirectShow capture handle..."
                            )
                            cap.release()
                            cap = None
                            black_frame_count = 0
                            time.sleep(0.2)
                            continue
                        frame = raw_frame
                    else:
                        black_frame_count = 0
                        self.camera_available = True
                        # Natural Selfie Mirror Mode (keeps left/right motion aligned on screen & liveness)
                        frame = cv2.flip(raw_frame, 1) if self.mirror_camera else raw_frame

                # Hot-reload encrypted biometric templates and refresh cloud roster/session on bounded cadence
                mono_now = time.monotonic()
                if self.orchestrator and (mono_now - self._last_gallery_check_mono) >= 2.0:
                    self._last_gallery_check_mono = mono_now
                    self.orchestrator.face_provider.reload_if_changed()
                    _merge_enrolled_metadata(STUDENT_REGISTRY)

                if not self.diagnostic_mode and (mono_now - self._last_registry_refresh_mono) >= 120.0:
                    self._last_registry_refresh_mono = mono_now
                    self._refresh_student_registry_from_cloud()

                if not self.diagnostic_mode and (mono_now - self._last_session_check_mono) >= 10.0:
                    self._last_session_check_mono = mono_now
                    self.sync_active_session_id()

                if not self.camera_available:
                    raw_frame = None
                # Process frame through orchestrator
                if self.orchestrator and self.camera_available:
                    result = self.orchestrator.process_frame(frame, STUDENT_REGISTRY)
                else:
                    result = OrchestratedVerificationResult(
                        stage=PipelineStage.AWAITING_FACE,
                        status_message="Camera unavailable" if not self.camera_available else "Standby",
                        student_id=None,
                        student_name=None,
                        similarity_score=0.0,
                        pad_liveness_score=0.0,
                        pad_outcome="NONE",
                        liveness_prompt="Align face within frame",
                        liveness_step="0/0",
                        remaining_seconds=0.0,
                        face_bbox=None,
                        is_authorized=False,
                        total_cycle_ms=0.0,
                    )

                # Calculate FPS
                dt = (time.perf_counter() - t0) * 1000.0
                cycle_times.append(dt)
                if len(cycle_times) > 30:
                    cycle_times.pop(0)
                self.fps = 1000.0 / (sum(cycle_times) / len(cycle_times)) if cycle_times else 30.0

                # Passive automatic ID-card barcode scanner (throttled to 0.50s and paused during active face verification or Standby)
                is_standby_now = bool((self._active_kiosk_context or {}).get("is_standby", False))
                if (
                    not self.diagnostic_mode
                    and not is_standby_now
                    and self.camera_available
                    and raw_frame is not None
                    and (mono_now - self._last_barcode_frame_mono) >= 0.50
                    and result.stage not in (
                        PipelineStage.SPOOF_DETECTED,
                        PipelineStage.PAD_EVALUATING,
                        PipelineStage.VERIFIED_READY,
                    )
                ):
                    self._last_barcode_frame_mono = mono_now
                    try:
                        decoded_bc = self.barcode_reader.decode(raw_frame)
                    except Exception as dec_exc:
                        logger.debug("Passive barcode decode error: %s", dec_exc)
                        decoded_bc = None
                    if decoded_bc:
                        bc_payload, bc_format = decoded_bc
                        norm_bc = bc_payload.strip().upper()
                        if (
                            norm_bc != self._last_barcode_payload
                            or (mono_now - self._last_barcode_trigger_mono) >= 3.0
                        ):
                            self._last_barcode_payload = norm_bc
                            self._last_barcode_trigger_mono = mono_now
                            try:
                                from app.api.kiosk import process_barcode_scan

                                face_usn = result.student_id if result.faces_count == 1 else None
                                face_sim = float(result.similarity_score or 0.0) if face_usn else 0.0
                                scan_resp = process_barcode_scan(
                                    self,
                                    barcode_payload=bc_payload,
                                    face_matched_usn=face_usn,
                                    face_similarity=face_sim,
                                )
                                details = scan_resp.details or {}
                                self._last_movement_banner = {
                                    "action": scan_resp.action,
                                    "success": scan_resp.success,
                                    "message": scan_resp.message,
                                    "student_id": details.get("student_id"),
                                    "student_name": details.get("student_name"),
                                    "exit_count": details.get("exit_count"),
                                    "is_checked_out": details.get("is_checked_out"),
                                    "stay_duration_minutes": details.get("stay_duration_minutes"),
                                    "barcode_format": bc_format,
                                    "timestamp": time.time(),
                                }
                                self._last_movement_banner_until_mono = mono_now + 5.0
                            except Exception as bc_exc:
                                err_detail = getattr(bc_exc, "detail", str(bc_exc))
                                self._last_movement_banner = {
                                    "action": "BARCODE_REJECTED",
                                    "success": False,
                                    "message": str(err_detail),
                                    "barcode_format": bc_format,
                                    "timestamp": time.time(),
                                }
                                self._last_movement_banner_until_mono = mono_now + 4.0

                # Encode preview JPEG only when actively consumed (prevents idle CPU burn at 30 FPS)
                jpeg_bytes: bytes | None = None
                if (mono_now - self._last_frame_request_mono) < 3.0 or self.latest_jpeg is None:
                    preview_frame = cv2.resize(frame, (960, 540))
                    _, buf = cv2.imencode(".jpg", preview_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
                    jpeg_bytes = buf.tobytes()

                ui_state = self._determine_ui_state(result)
                active_movement = (
                    self._last_movement_banner
                    if self._last_movement_banner and mono_now <= self._last_movement_banner_until_mono
                    else None
                )
                if active_movement and active_movement.get("action") in (
                    "CHECKED_OUT",
                    "RE_ENTERED",
                    "AUTO_ABSENT_MAX_EXITS",
                ):
                    ui_state = str(active_movement["action"])

                active_ctx = self._active_kiosk_context or {}
                telemetry = {
                    "ui_state": ui_state,
                    "stage": result.stage.value,
                    "student_name": result.student_name,
                    "student_id": result.student_id,
                    "similarity_score": round(result.similarity_score, 3),
                    "pad_liveness_score": round(result.pad_liveness_score, 3),
                    "pad_outcome": result.pad_outcome,
                    "liveness_prompt": result.liveness_prompt,
                    "liveness_step": result.liveness_step,
                    "remaining_seconds": round(result.remaining_seconds, 1),
                    "face_bbox": result.face_bbox,
                    "face_landmarks": (
                        getattr(getattr(self.orchestrator, "face_provider", None), "last_detected_landmarks", None)
                        if result.face_bbox
                        else None
                    ),
                    "frame_width": int(frame.shape[1]),
                    "frame_height": int(frame.shape[0]),
                    "retry_guidance": result.retry_guidance,
                    "barcode_allowed": result.barcode_override_allowed and not bool(active_ctx.get("is_standby", False)),
                    "is_authorized": result.is_authorized,
                    "attempt_id": result.attempt_id,
                    "challenge_id": result.challenge_id,
                    "state_version": result.state_version,
                    "event_seq": result.event_seq,
                    "faces_count": result.faces_count,
                    "is_waiting_for_next": result.stage == PipelineStage.WAITING_FOR_NEXT_STUDENT,
                    "step1_action": str(result.step1_action) if result.step1_action else None,
                    "step2_action": str(result.step2_action) if result.step2_action else None,
                    "step1_done": result.step1_done,
                    "step2_done": result.step2_done,
                    "ready_to_authorize": result.ready_to_authorize,
                    "attendance_recorded": result.attendance_recorded,
                    "fps": round(self.fps, 1),
                    "cycle_ms": round(result.total_cycle_ms, 1),
                    "camera_name": self.camera_name,
                    "camera_available": self.camera_available,
                    "mirror_camera": self.mirror_camera,
                    "session_id": self.session_id,
                    "is_standby": bool(active_ctx.get("is_standby", False)),
                    "is_override": bool(active_ctx.get("is_override", False)),
                    "active_subject_code": active_ctx.get("subject_code"),
                    "active_subject_name": active_ctx.get("subject_name"),
                    "active_faculty_name": active_ctx.get("faculty_name"),
                    "barcode_movement": active_movement,
                    "status_message": active_movement["message"] if active_movement else result.status_message,
                    "timestamp_utc": time.time(),
                }

                with self._lock:
                    self._latest_raw_frame = frame
                    if jpeg_bytes is not None:
                        self.latest_jpeg = jpeg_bytes
                    self.latest_telemetry = telemetry

                # Thread-safe broadcast to active WebSocket queues on their owning event loops
                with self._ws_lock:
                    targets = list(self._ws_loops.items())
                for q, loop in targets:
                    if loop.is_closed():
                        self.unregister_ws_client(q)
                        continue
                    try:
                        loop.call_soon_threadsafe(_enqueue_ws_latest, q, telemetry)
                    except RuntimeError as q_err:
                        logger.debug("Telemetry queue loop unavailable: %s", q_err)
                        self.unregister_ws_client(q)
            except Exception as loop_exc:
                logger.exception("Recoverable error in capture loop: %s", loop_exc)
                time.sleep(0.05)

            # Maintain natural framerate cap (approx 30 FPS)
            elapsed = time.perf_counter() - t0
            sleep_needed = max(0.001, (1.0 / 30.0) - elapsed)
            time.sleep(sleep_needed)

        if cap is not None:
            cap.release()

    def _refresh_student_registry_from_cloud(self) -> None:
        """Refreshes active Section 5A cohort roster from Supabase when reachable."""
        _merge_enrolled_metadata(STUDENT_REGISTRY)
        supa_url = os.getenv("NEXT_PUBLIC_SUPABASE_URL", "").strip()
        supa_key = (os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY") or "").strip()
        if not supa_url or not supa_key:
            for env_candidate in (_PROJECT_ROOT / ".env", _PROJECT_ROOT / ".env.local", _PROJECT_ROOT / "web" / ".env.local"):
                if env_candidate.exists():
                    for line in env_candidate.read_text(encoding="utf-8", errors="ignore").splitlines():
                        s = line.strip()
                        if not s or s.startswith("#") or "=" not in s:
                            continue
                        k, v = s.split("=", 1)
                        k = k.strip()
                        v = v.strip().strip('"').strip("'")
                        if k == "NEXT_PUBLIC_SUPABASE_URL" and not supa_url:
                            supa_url = v
                        elif k in ("SUPABASE_SERVICE_ROLE_KEY", "NEXT_PUBLIC_SUPABASE_ANON_KEY") and not supa_key:
                            supa_key = v
        if not supa_url or not supa_key:
            return
        try:
            req = urllib.request.Request(
                f"{supa_url.rstrip('/')}/rest/v1/active_cohort_students?select=usn,full_name,department_name",
                headers={"apikey": supa_key, "Authorization": f"Bearer {supa_key}"},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                rows = json.loads(resp.read().decode("utf-8"))
            for row in rows:
                usn = str(row.get("usn") or "").upper().strip()
                if usn:
                    STUDENT_REGISTRY[usn] = {
                        "name": _format_student_name(
                            row.get("full_name"),
                            STUDENT_REGISTRY.get(usn, {}).get("name") or usn,
                        ),
                        "department": row.get("department_name") or "5th Sem CSE (AI & ML)",
                        "college": "MIT Thandavapura",
                    }
        except Exception:
            pass

    def sync_active_session_id(self) -> None:
        """Tracks active Supabase dated session, weekly weekday timetable, Standby, or manual override dynamically."""
        if getattr(self, "diagnostic_mode", False):
            return
        try:
            from app.api.kiosk import _resolve_live_kiosk_context

            ctx = _resolve_live_kiosk_context(self)
            self._active_kiosk_context = ctx
            new_sid = str(ctx.get("effective_session_id") or "").strip()
            if new_sid:
                self.session_id = new_sid
                if self.orchestrator:
                    self.orchestrator.session_id = new_sid
        except Exception:
            pass

    def _sync_active_session_id(self) -> None:
        """Backward-compatible alias for sync_active_session_id."""
        self.sync_active_session_id()

    def get_latest_frame(self) -> bytes | None:
        """Returns the latest encoded JPEG frame bytes, encoding lazily on demand."""
        self._last_frame_request_mono = time.monotonic()
        with self._lock:
            if self.latest_jpeg is not None:
                return self.latest_jpeg
            raw = self._latest_raw_frame
        if raw is None:
            return None
        preview_frame = cv2.resize(raw, (960, 540))
        _, buf = cv2.imencode(".jpg", preview_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
        jpeg_bytes = buf.tobytes()
        with self._lock:
            self.latest_jpeg = jpeg_bytes
        return jpeg_bytes

    def get_latest_telemetry(self) -> dict[str, Any]:
        """Returns the latest telemetry dictionary snapshot."""
        with self._lock:
            return self.latest_telemetry.copy()

    def reset_verification(self) -> None:
        """Resets the active verification challenge and clears any active spoof lockout."""
        if self.orchestrator:
            self.orchestrator._spoof_lockout_until_mono = 0.0
            self.orchestrator.reset_verification_session()
        with self._lock:
            if self.latest_telemetry:
                self.latest_telemetry["ui_state"] = "IDLE"
                self.latest_telemetry["barcode_allowed"] = True

    def register_ws_client(self, q: asyncio.Queue, loop: asyncio.AbstractEventLoop | None = None) -> None:
        """Registers a WebSocket subscriber queue and captures its owning event loop."""
        try:
            owner_loop = loop or asyncio.get_running_loop()
        except RuntimeError:
            owner_loop = None
        with self._ws_lock:
            self.ws_clients.add(q)
            if owner_loop is not None:
                self._ws_loops[q] = owner_loop

    def unregister_ws_client(self, q: asyncio.Queue) -> None:
        """Unregisters a WebSocket subscriber queue."""
        with self._ws_lock:
            self.ws_clients.discard(q)
            self._ws_loops.pop(q, None)
