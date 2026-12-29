"""
Local Agent Bridge Service for Hermes Agent on Windows Laptop
Connects the Smart Attendance website (Vercel) to the real Hermes Agent runtime on Windows.

Features:
- Spawns and streams genuine `hermes.exe chat --format stream-json --in <workspace>`
- Session continuity via `--resume <session_id>`
- General-purpose workspace execution in `D:\\SmartAttendanceAgent\\workspace`
- Smart Attendance repository execution in `D:\\mini-project` when development tasks require it
- Secure pairing token authentication & CORS allowlist
- File uploads to `workspace\\uploads` & secure artifact downloads
- Real-time laptop webcam integration (OpenCV frame capture, snapshot, and MJPEG preview)
- Screen sharing frame ingestion for Hermes vision analysis
"""

import os
import re
import sys
import hmac
import hashlib
import json
import time
import shutil
import base64
import asyncio
import secrets
import threading
from pathlib import Path
from typing import Optional, Dict, Any, List

import cv2
import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, Form, Depends, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel

# --- Configuration & Paths ---
WORKSPACE_ROOT = Path("D:/SmartAttendanceAgent/workspace").resolve()
CONFIG_DIR = Path("D:/SmartAttendanceAgent/config").resolve()
LOGS_DIR = Path("D:/SmartAttendanceAgent/logs").resolve()
PROJECT_ROOT = Path("D:/mini-project").resolve()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.logging import logger
from app.core.admin_auth import AuthenticatedAdmin, require_authenticated_admin
from app.services.camera_sources.directshow_discovery import (
    find_physical_laptop_camera_index,
)
from app.services.hermes.biometric_chat_recognizer import (
    is_biometric_chat_role_allowed,
    recognize_students_in_image,
)
from app.services.hermes.runtime_bridge import HERMES_HOME, resolve_hermes_cli_exe

HERMES_EXE = resolve_hermes_cli_exe(HERMES_HOME)
HERMES_CACHE_SCRATCH = (HERMES_HOME / "cache" / "scratch").resolve()
AUTH_FILE = CONFIG_DIR / "bridge_auth.json"

# Ensure directories exist
for p in [WORKSPACE_ROOT, CONFIG_DIR, LOGS_DIR, WORKSPACE_ROOT / "uploads", WORKSPACE_ROOT / "images", WORKSPACE_ROOT / "generated_pdfs", WORKSPACE_ROOT / "reports"]:
    p.mkdir(parents=True, exist_ok=True)

# Generate or load pairing token
def load_or_create_auth() -> Dict[str, str]:
    if AUTH_FILE.exists():
        try:
            with open(AUTH_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if data.get("pairing_token"):
                    return data
        except Exception:
            pass
    token = f"hermes_pair_{secrets.token_hex(16)}"
    data = {
        "pairing_token": token,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": "localhost:8765"
    }
    with open(AUTH_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return data

AUTH_DATA = load_or_create_auth()
PAIRING_TOKEN = AUTH_DATA["pairing_token"]
_BRIDGE_SUBPROCESS_SEMAPHORE: asyncio.Semaphore | None = None

# --- FastAPI App ---
app = FastAPI(
    title="Hermes Local Agent Bridge",
    description="Real-time bridge connecting Smart Attendance Vercel frontend to local Windows Hermes Agent",
    version="1.0.0"
)

ALLOWED_ORIGINS = [
    "https://attendance.gowrav.tech",
    "https://smart-attendance-ops-one.vercel.app",
    "https://smart-attendance-8qfo83gtv-gowravm360-6936s-projects.vercel.app",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
    "http://localhost:8765",
    "http://127.0.0.1:8765",
]
ALLOWED_ORIGIN_REGEX = r"^https://smart-attendance[a-z0-9-]*\.vercel\.app$"


def _is_allowed_origin(origin: str) -> bool:
    if not origin:
        return False
    return origin in ALLOWED_ORIGINS or bool(re.fullmatch(ALLOWED_ORIGIN_REGEX, origin))


# CORS configuration: explicit origin list + Vercel preview regex (never '*' with allow_credentials=True)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=ALLOWED_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_private_network_access_header(request: Request, call_next):
    """Permits HTTPS production web clients (Vercel) to interact with local hardware bridge on loopback."""
    req_origin = request.headers.get("origin", "")
    safe_origin = req_origin if _is_allowed_origin(req_origin) else ALLOWED_ORIGINS[0]
    if request.method == "OPTIONS" and request.headers.get("access-control-request-private-network") == "true":
        resp = Response(status_code=200)
        resp.headers["Access-Control-Allow-Origin"] = safe_origin
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        resp.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type, X-Bridge-Token, ngrok-skip-browser-warning"
        resp.headers["Access-Control-Allow-Credentials"] = "true"
        resp.headers["Access-Control-Allow-Private-Network"] = "true"
        return resp
    response = await call_next(request)
    if request.headers.get("access-control-request-private-network") == "true":
        response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response


def _is_trusted_direct_loopback(client_host: str, headers: Any) -> bool:
    """Allows unauthenticated loopback ONLY when not forwarded through ngrok/proxy headers."""
    if client_host not in ("127.0.0.1", "localhost", "::1"):
        return False
    return not bool(
        headers.get("x-forwarded-for")
        or headers.get("forwarded")
        or headers.get("x-real-ip")
        or headers.get("x-forwarded-host")
    )


def _is_valid_bridge_credential(raw_token: str | None) -> bool:
    """Validates either static server pairing token or short-lived HMAC ws_ticket."""
    if not raw_token:
        return False
    clean = raw_token.strip()
    if hmac.compare_digest(clean, PAIRING_TOKEN):
        return True
    # Ephemeral ticket format issued by Next.js server: v1.<exp_unix>.<role>.<hex_hmac>
    parts = clean.split(".")
    if len(parts) == 4 and parts[0] == "v1":
        _, exp_raw, role_raw, sig_hex = parts
        try:
            exp_ts = int(exp_raw)
        except ValueError:
            return False
        if exp_ts < int(time.time()):
            return False
        msg = f"ws_ticket:{exp_ts}:{role_raw}".encode("utf-8")
        expected = hmac.new(PAIRING_TOKEN.encode("utf-8"), msg, hashlib.sha256).hexdigest().lower()
        return hmac.compare_digest(sig_hex.lower(), expected)
    return False


# --- Authentication Helpers ---
def verify_token(request: Request, token: Optional[str] = Query(None)) -> bool:
    provided_token = token or request.headers.get("X-Bridge-Token")
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        provided_token = auth_header[7:].strip()

    if provided_token:
        if not _is_valid_bridge_credential(provided_token):
            raise HTTPException(status_code=401, detail="Unauthorized: Invalid pairing token or ticket.")
        return True

    client_host = request.client.host if request.client else ""
    if _is_trusted_direct_loopback(client_host, request.headers):
        return True
    raise HTTPException(status_code=401, detail="Unauthorized: Pairing token required.")

# --- Centralized Laptop Camera Controller ---
class LaptopCameraManager:
    """
    Centralized controller for the physical integrated camera on the Windows laptop.
    Maintains a single shared capture loop so both live streaming and snapshots
    originate strictly from the laptop's physical webcam without hardware lock contention.
    """
    def __init__(self, target_index: int = 0, mirror_camera: bool = True):
        try:
            phys_idx, phys_name = find_physical_laptop_camera_index()
            self.target_index = phys_idx
            self.device_name = phys_name
        except Exception:
            self.target_index = target_index
            self.device_name = f"Integrated Laptop Webcam (Camera {target_index})"
        self.mirror_camera = mirror_camera
        self._cap = None
        self._lock = threading.Lock()
        self._latest_frame = None
        self._latest_jpeg = None
        self._latest_b64 = None
        self._running = False
        self._thread = None

    def _orient_frame(self, frame: np.ndarray) -> np.ndarray:
        """Applies consistent horizontal selfie-mirror orientation for raw webcam captures."""
        return cv2.flip(frame, 1) if self.mirror_camera else frame

    def start(self):
        with self._lock:
            if self._running:
                return
            self._running = True
            self._thread = threading.Thread(target=self._capture_loop, daemon=True)
            self._thread.start()

    def _open_camera(self):
        # Open the physical hardware camera index identified by DirectShow discovery
        candidate_indices = [self.target_index]
        for idx in candidate_indices:
            try:
                cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
                if cap.isOpened():
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                    ret, frame = cap.read()
                    if ret and frame is not None:
                        return cap
                    cap.release()
            except Exception as e:
                logger.warning(f"Failed candidate camera {idx}: {e}")
        return None

    def _capture_loop(self):
        while self._running:
            # 1. First priority: Cooperatively share frames from local Kiosk to avoid DirectShow hardware contention
            kiosk_frame_grabbed = False
            try:
                import urllib.request
                req = urllib.request.Request("http://127.0.0.1:8000/api/v1/kiosk/frame")
                with urllib.request.urlopen(req, timeout=0.25) as resp:
                    if resp.status == 200:
                        jpeg_bytes = resp.read()
                        if jpeg_bytes and len(jpeg_bytes) > 1000:
                            nparr = np.frombuffer(jpeg_bytes, np.uint8)
                            frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                            if frame is not None:
                                b64_str = f"data:image/jpeg;base64,{base64.b64encode(jpeg_bytes).decode('utf-8')}"
                                with self._lock:
                                    self._latest_frame = frame
                                    self._latest_jpeg = jpeg_bytes
                                    self._latest_b64 = b64_str
                                kiosk_frame_grabbed = True
            except Exception:
                pass

            if kiosk_frame_grabbed:
                # If kiosk is actively streaming physical camera, release any local exclusive capture lock
                if self._cap is not None:
                    try:
                        self._cap.release()
                    except Exception:
                        pass
                    self._cap = None
                time.sleep(0.06)  # ~16 FPS
                continue

            # 2. Standalone fallback: Only if Kiosk port 8000 is completely down/absent
            kiosk_port_active = False
            try:
                import socket
                with socket.create_connection(("127.0.0.1", 8000), timeout=0.1):
                    kiosk_port_active = True
            except Exception:
                kiosk_port_active = False

            if kiosk_port_active:
                # Kiosk on 8000 owns DirectShow exclusively; do not contest the hardware device
                if self._cap is not None:
                    try:
                        self._cap.release()
                    except Exception:
                        pass
                    self._cap = None
                time.sleep(0.2)
                continue

            # If Kiosk is genuinely offline, open physical camera directly
            if self._cap is None or not self._cap.isOpened():
                self._cap = self._open_camera()
                if self._cap is None:
                    time.sleep(1.0)
                    continue

            ret, frame = self._cap.read()
            if not ret or frame is None:
                time.sleep(0.05)
                continue

            frame = self._orient_frame(frame)
            _, buf = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
            jpeg_bytes = buf.tobytes()
            b64_str = f"data:image/jpeg;base64,{base64.b64encode(jpeg_bytes).decode('utf-8')}"

            with self._lock:
                self._latest_frame = frame.copy()
                self._latest_jpeg = jpeg_bytes
                self._latest_b64 = b64_str

            time.sleep(0.05)  # ~20 FPS

        if self._cap and self._cap.isOpened():
            self._cap.release()
            self._cap = None

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            is_active = self._cap is not None and self._cap.isOpened()
            has_frame = self._latest_frame is not None
            w = self._latest_frame.shape[1] if has_frame else 640
            h = self._latest_frame.shape[0] if has_frame else 480
        return {
            "connected": is_active or has_frame,
            "device_index": self.target_index,
            "resolution": f"{w}x{h}",
            "device_name": getattr(self, "device_name", f"Integrated Camera [{self.target_index}]"),
            "streaming_supported": True,
            "is_host": True
        }

    def get_latest_frame_jpeg(self) -> Optional[bytes]:
        with self._lock:
            return self._latest_jpeg

    def get_latest_frame_b64(self) -> Optional[str]:
        with self._lock:
            return self._latest_b64

    def capture_snapshot(self) -> Dict[str, Any]:
        with self._lock:
            frame = self._latest_frame.copy() if self._latest_frame is not None else None

        if frame is None:
            # Fallback direct grab if thread hasn't buffered yet
            cap = self._open_camera()
            if not cap or not cap.isOpened():
                raise RuntimeError("Physical laptop webcam cannot be opened.")
            for _ in range(5):
                cap.read()
            ret, frame = cap.read()
            cap.release()
            if not ret or frame is None:
                raise RuntimeError("Failed to capture frame from physical laptop webcam.")
            frame = self._orient_frame(frame)

        timestamp = int(time.time())
        filename = f"snapshot_{timestamp}.jpg"
        save_path = WORKSPACE_ROOT / "images" / filename
        cv2.imwrite(str(save_path), frame)

        _, buffer = cv2.imencode(".jpg", frame)
        b64_str = base64.b64encode(buffer).decode("utf-8")

        return {
            "filename": filename,
            "file_path": str(save_path),
            "relative_url": f"/api/bridge/artifacts/images/{filename}",
            "base64": f"data:image/jpeg;base64,{b64_str}",
            "width": frame.shape[1],
            "height": frame.shape[0],
            "timestamp": timestamp,
            "source": "physical_laptop_camera"
        }

    def capture_burst(self, num_frames: int = 4, interval_ms: int = 450) -> Dict[str, Any]:
        """Captures a sequential multi-frame burst strictly from the physical laptop webcam."""
        count = max(2, min(int(num_frames), 6))
        delay_sec = max(0.15, min(int(interval_ms), 1500) / 1000.0)
        ts = int(time.time())
        frames_out: List[Dict[str, Any]] = []
        last_b64: Optional[str] = None

        for idx in range(count):
            with self._lock:
                frame = self._latest_frame.copy() if self._latest_frame is not None else None
            if frame is None:
                cap = self._open_camera()
                if cap and cap.isOpened():
                    ret, frame = cap.read()
                    cap.release()
                    if ret and frame is not None:
                        frame = self._orient_frame(frame)
                    else:
                        frame = None
            if frame is not None:
                filename = f"burst_{ts}_{idx + 1}.jpg"
                save_path = WORKSPACE_ROOT / "images" / filename
                cv2.imwrite(str(save_path), frame)
                _, buffer = cv2.imencode(".jpg", frame)
                b64_str = f"data:image/jpeg;base64,{base64.b64encode(buffer).decode('utf-8')}"
                if last_b64 is None:
                    last_b64 = b64_str
                frames_out.append({
                    "frame_index": idx + 1,
                    "filename": filename,
                    "file_path": str(save_path),
                    "relative_url": f"/api/v1/hermes/bridge/artifacts/images/{filename}",
                    "base64": b64_str if idx == 0 else None,
                    "width": frame.shape[1],
                    "height": frame.shape[0],
                })
            if idx < count - 1:
                time.sleep(delay_sec)

        if not frames_out:
            raise RuntimeError("Camera burst captured zero frames from physical laptop webcam.")
        return {
            "timestamp": ts,
            "frames_captured": len(frames_out),
            "frames": frames_out,
            "preview_base64": last_b64,
            "source": "physical_laptop_camera_burst",
        }

camera_manager = LaptopCameraManager()
camera_manager.start()


async def _ensure_hermes_gateway_ready(timeout_seconds: int = 180) -> bool:
    """Ensures the local Hermes Gateway runtime is initialized and warm before chat queries."""
    if not HERMES_EXE.exists():
        return False
    try:
        proc = await asyncio.create_subprocess_exec(
            str(HERMES_EXE),
            "gateway",
            "ensure",
            "--json",
            "--timeout",
            str(timeout_seconds),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(WORKSPACE_ROOT),
        )
        await asyncio.wait_for(proc.communicate(), timeout=timeout_seconds + 15)
        return proc.returncode == 0
    except Exception as exc:
        logger.warning("Hermes gateway warmup check failed: %s", exc)
        return False


@app.on_event("startup")
async def _warm_hermes_gateway_on_startup():
    """Pre-warms the Hermes Gateway on real server boot so the first chat turn avoids cold-start deadlines."""
    if "PYTEST_CURRENT_TEST" in os.environ:
        return
    asyncio.create_task(_ensure_hermes_gateway_ready(timeout_seconds=180))

# --- Request Models ---
class ChatRequest(BaseModel):
    query: str
    session_id: Optional[str] = None
    target_dir: Optional[str] = "workspace"  # "workspace" or "repo"
    image_path: Optional[str] = None
    faculty_user_id: Optional[str] = "admin"
    caller_email: Optional[str] = None
    caller_name: Optional[str] = None
    google_access_token: Optional[str] = None
    role: Optional[str] = "ADMIN"
    yolo: bool = True

class CameraSnapshotRequest(BaseModel):
    base64_image: Optional[str] = None

class CameraBurstRequest(BaseModel):
    num_frames: int = 4
    interval_ms: int = 450

class ScreenFrameRequest(BaseModel):
    base64_image: str  # data:image/jpeg;base64,...
    session_id: Optional[str] = None
    query: Optional[str] = "Please analyze what is currently displayed on my screen."

# --- Core Hermes Process Runner ---
_DELIVERABLE_DOC_EXTENSIONS = {".pdf", ".csv", ".xlsx", ".xls", ".pptx", ".docx", ".jpg", ".jpeg", ".png", ".webp"}
_ARTIFACT_EXTENSIONS = _DELIVERABLE_DOC_EXTENSIONS | {".txt", ".md", ".py", ".json"}


def _guess_artifact_mime(suffix: str) -> str:
    ext = suffix.lower()
    return {
        ".pdf": "application/pdf",
        ".csv": "text/csv; charset=utf-8",
        ".txt": "text/plain; charset=utf-8",
        ".md": "text/markdown; charset=utf-8",
        ".json": "application/json",
        ".py": "text/x-python; charset=utf-8",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xls": "application/vnd.ms-excel",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }.get(ext, "application/octet-stream")


def extract_and_stage_artifacts(texts: List[str]) -> List[Dict[str, str]]:
    """Finds generated files referenced in Hermes text/tool outputs and stages them for web download."""
    combined = "\n".join(t for t in texts if t)
    if not combined:
        return []

    ext_group = "pdf|csv|xlsx|xls|pptx|docx|txt|md|py|json|jpg|jpeg|png|webp"
    win_pattern = re.compile(rf"([A-Za-z]:[\\/][^\s\"'`<>|\r\n]+?\.(?:{ext_group}))", re.IGNORECASE)
    rel_pattern = re.compile(
        rf"((?:generated_pdfs|reports|uploads|images|code|cache[\\/]scratch)[\\/][^\s\"'`<>|\r\n]+?\.(?:{ext_group}))",
        re.IGNORECASE,
    )

    candidates: List[str] = []
    candidates.extend(win_pattern.findall(combined))
    candidates.extend(rel_pattern.findall(combined))

    allowed_roots = [WORKSPACE_ROOT, HERMES_CACHE_SCRATCH, (PROJECT_ROOT / "reports").resolve()]
    staged: List[Dict[str, str]] = []
    seen_urls: set[str] = set()

    for raw in candidates:
        cleaned = raw.strip().rstrip(".,;:)]}")
        src: Optional[Path] = None
        if re.match(r"^[A-Za-z]:[\\/]", cleaned):
            cand = Path(cleaned).resolve()
            if cand.exists() and cand.is_file() and cand.suffix.lower() in _ARTIFACT_EXTENSIONS:
                if any(cand == root or root in cand.parents for root in allowed_roots):
                    src = cand
        else:
            norm_rel = cleaned.replace("\\", "/").lstrip("/")
            if norm_rel.lower().startswith("cache/scratch/"):
                cand = (HERMES_CACHE_SCRATCH / norm_rel.split("cache/scratch/", 1)[1]).resolve()
                if cand.exists() and cand.is_file() and HERMES_CACHE_SCRATCH in cand.parents:
                    src = cand
            else:
                cand = (WORKSPACE_ROOT / norm_rel).resolve()
                if cand.exists() and cand.is_file() and WORKSPACE_ROOT in cand.parents:
                    src = cand

        if not src:
            continue

        if WORKSPACE_ROOT in src.parents:
            rel_path = src.relative_to(WORKSPACE_ROOT).as_posix()
        else:
            dest_dir = WORKSPACE_ROOT / "generated_pdfs"
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = (dest_dir / src.name).resolve()
            if WORKSPACE_ROOT in dest.parents and dest != src:
                try:
                    shutil.copy2(src, dest)
                    rel_path = dest.relative_to(WORKSPACE_ROOT).as_posix()
                except Exception:
                    rel_path = f"scratch/{src.name}"
            else:
                rel_path = f"scratch/{src.name}"

        url = f"/api/v1/hermes/bridge/artifacts/{rel_path}"
        if url not in seen_urls:
            seen_urls.add(url)
            staged.append({"name": src.name, "url": url})

    if not staged:
        return []

    # Filter internal Python/JSON build helper scripts whenever generated documents exist or they came from scratch/builder names
    has_deliverable_doc = any(
        Path(item["name"]).suffix.lower() in _DELIVERABLE_DOC_EXTENSIONS for item in staged
    )
    filtered: List[Dict[str, str]] = []
    for item in staged:
        lower_name = item["name"].lower()
        suffix = Path(lower_name).suffix
        if suffix in {".py", ".json"}:
            if has_deliverable_doc or "/scratch/" in item["url"].lower() or lower_name.startswith(
                ("create_", "make_", "gen_", "generate_", "build_", "render_", "tmp_")
            ):
                continue
        filtered.append(item)

    return filtered


def resolve_bridge_image_path(raw_path: Optional[str]) -> Optional[Path]:
    """Resolves an image path from absolute, workspace-relative, or filename formats."""
    if not raw_path:
        return None
    p = Path(raw_path)
    if p.exists() and p.is_file():
        return p
    for candidate in [
        WORKSPACE_ROOT / "images" / p.name,
        WORKSPACE_ROOT / "uploads" / p.name,
        WORKSPACE_ROOT / p.name,
        PROJECT_ROOT / p.name,
    ]:
        if candidate.exists() and candidate.is_file():
            return candidate
    return None

def _build_hermes_chat_cmd(
    query: str,
    working_dir: Path,
    session_id: Optional[str] = None,
    resolved_img: Optional[Path] = None,
    yolo: bool = True,
    role: str = "FACULTY",
) -> List[str]:
    """
    Build the Hermes CLI argument vector using --format stream-json uniformly so image/camera
    prompts retain full MCP tool orchestration and live SSE event streaming.
    """
    cmd = [
        str(HERMES_EXE),
        "chat",
        "-q",
        query,
        "--in",
        str(working_dir),
        "--format",
        "stream-json",
    ]

    cleaned_session = (session_id or "").strip()
    if cleaned_session.startswith("local-"):
        cmd.extend(["--resume", cleaned_session])
    elif cleaned_session and not cleaned_session.startswith(("session-", "hermes-ses-")):
        cmd.extend(["-c", cleaned_session, "--create-if-missing"])

    if yolo:
        cmd.append("--yolo")
    return cmd


def _clean_cli_error(stderr_output: str, returncode: Optional[int], structured_error: Optional[str] = None) -> str:
    """Normalize Hermes CLI error text and strip trailing blank session_id markers."""
    if structured_error:
        return structured_error.strip()
    cleaned = re.sub(r"\s*session_id:\s*$", "", stderr_output or "", flags=re.IGNORECASE).strip()
    if cleaned:
        return cleaned
    return f"Hermes process exited with code {returncode}"


def _extract_biometric_cards_from_outputs(outputs: List[str]) -> List[Dict[str, Any]]:
    """Extracts BIOMETRIC_RECOGNITION_CARD, VISION_ROLLCALL_CARD, and APPROVAL_PROPOSAL_CARD payloads from tool outputs."""
    cards: List[Dict[str, Any]] = []
    for raw in outputs:
        if not raw:
            continue
        try:
            parsed = json.loads(raw) if isinstance(raw, str) else raw
            if isinstance(parsed, dict) and isinstance(parsed.get("content"), list) and parsed["content"]:
                first_txt = parsed["content"][0].get("text") if isinstance(parsed["content"][0], dict) else None
                if isinstance(first_txt, str):
                    parsed = json.loads(first_txt)
            if isinstance(parsed, dict) and isinstance(parsed.get("result"), str):
                parsed = json.loads(parsed["result"])
        except Exception:
            continue
        if not isinstance(parsed, dict):
            continue

        if parsed.get("card_type") == "VISION_ROLLCALL_CARD" and parsed.get("status") == "SUCCESS":
            cards.append(parsed)
            continue

        if parsed.get("card_type") == "APPROVAL_PROPOSAL_CARD":
            cards.append(parsed)
            continue

        if isinstance(parsed.get("action_cards"), list):
            for ac in parsed["action_cards"]:
                if isinstance(ac, dict) and ac.get("card_type"):
                    cards.append(ac)
            continue

        bio = parsed.get("biometric_recognition") if isinstance(parsed.get("biometric_recognition"), dict) else parsed
        if (
            isinstance(bio, dict)
            and "faces_detected" in bio
            and "recognized_students" in bio
            and bio.get("status") == "SUCCESS"
        ):
            cards.append({"card_type": "BIOMETRIC_RECOGNITION_CARD", **bio})
    return cards


def _build_biometric_prompt_context(bio_res: Dict[str, Any]) -> str:
    """Builds a grounded, read-only biometric context snippet for Hermes image inspection."""
    if bio_res.get("status") == "FORBIDDEN":
        return (
            "\n\n[BIOMETRIC ACCESS POLICY]: Biometric face-gallery matching is restricted to Faculty and Admin portals. "
            "Do not identify students by name or USN; describe general non-identifying visual context only."
        )
    if bio_res.get("status") != "SUCCESS":
        return ""
    compact = {
        "read_only": True,
        "attendance_modified": False,
        "verification_mode": bio_res.get("verification_mode"),
        "enrolled_gallery_count": bio_res.get("enrolled_gallery_count"),
        "total_cohort_count": bio_res.get("total_cohort_count"),
        "faces_detected": bio_res.get("faces_detected"),
        "recognized_students": bio_res.get("recognized_students"),
        "liveness_disclaimer": bio_res.get("liveness_disclaimer"),
    }
    return (
        "\n\n[VERIFIED LOCAL SFACE BIOMETRIC RECOGNITION — LIVE VERIFICATION]\n"
        f"Summary: {bio_res.get('message', '')}\n"
        f"Data: {json.dumps(compact, ensure_ascii=False)}\n"
        "Instructions: Report matched students verbatim using ONLY the verified biometric data above "
        "(USN, name, cosine similarity, liveness status, and attendance facts). "
        "For unmatched faces, state they did not match the enrolled gallery. Only auto-mark attendance on live camera captures when called via camera_analyze_snapshot or camera_capture_burst_and_analyze."
    )


def _extract_email_from_jwt(jwt_token: Optional[str]) -> Optional[str]:
    """Extracts the authenticated operator's email claim from a Supabase JWT payload without verification."""
    if not jwt_token or "." not in jwt_token:
        return None
    try:
        import base64
        parts = jwt_token.split(".")
        if len(parts) < 2:
            return None
        b64 = parts[1] + "=" * ((4 - len(parts[1]) % 4) % 4)
        claims = json.loads(base64.urlsafe_b64decode(b64).decode("utf-8"))
        email = claims.get("email") or (claims.get("user_metadata") or {}).get("email")
        return str(email).strip() if email and "@" in str(email) else None
    except Exception:
        return None


async def run_hermes_stream(
    query: str,
    session_id: Optional[str] = None,
    target_dir: str = "workspace",
    image_path: Optional[str] = None,
    yolo: bool = True,
    role: str = "FACULTY",
    supabase_jwt: Optional[str] = None,
    caller_email: Optional[str] = None,
    caller_name: Optional[str] = None,
    google_access_token: Optional[str] = None,
):
    """
    Spawns the genuine hermes CLI.
    If image_path is present, runs local YuNet+SFace read-only recognition first (for Faculty/Admin)
    and uses -Q --image (plain text) to pass grounded visual + biometric facts to Hermes.
    Otherwise uses --format stream-json for interactive tool and token streaming.
    """
    working_dir = PROJECT_ROOT if target_dir == "repo" else WORKSPACE_ROOT
    resolved_img = resolve_bridge_image_path(image_path)
    is_image_mode = bool(resolved_img is not None)
    resolved_operator_email = (caller_email or _extract_email_from_jwt(supabase_jwt) or "").strip()

    yield {"event": "start", "query": query, "working_dir": str(working_dir)}

    effective_query = query
    norm_role = (role or "FACULTY").strip().upper()
    if resolved_operator_email or caller_name or norm_role:
        op_parts = [
            f"Operator: {caller_name or 'Faculty Coordinator'}",
            f"Role: {norm_role}",
        ]
        if resolved_operator_email:
            op_parts.append(f"SignedInGmail: {resolved_operator_email}")
        attendance_rule = (
            "- RULE 3 (Direct Faculty/Admin Attendance Execution & Clarification): You ARE authorized to assist Faculty & Admin directly. "
            "First check today's real live schedule via `list_scheduled_classes(target_date='today')` or `get_daily_attendance_digest('today')` — if 0 sessions exist for that date, state clearly that no classes are scheduled today (NEVER fabricate classes from another weekday or from subject templates). "
            "Whenever the operator specifies BOTH target students AND status (`PRESENT`, `ABSENT`, `LATE`, `EXCUSED`), IMMEDIATELY call `mark_attendance_direct` (supporting USN ranges like `start_usn='1', end_usn='30'` + extra USNs like `'4MN23CI042'`, `course_code`, `period` or `'ALL'`, `target_date`, and optional `checkin_time`) or `finalize_lecture_session`. "
            "Check-in (`In:`) timestamps default automatically to the lecture's starting time (`scheduled_start`, e.g. `08:30 AM`) whenever marking past/completed classes; if the operator says 'change timings to AM', 'fix check-in time', or specifies a time (e.g. `08:30 AM`), immediately call `mark_attendance_direct(..., checkin_time=...)` (even omitting `student_usns` to update existing present students in that session) instead of merely restating the timetable slot. "
            "If the operator says 'mark USN 1 to 30 and 4mn23 for Unix' WITHOUT stating `PRESENT` or `ABSENT`, first verify today's live slots and ask ONLY whether to mark `PRESENT` or `ABSENT` (and which slot if the subject occurs more than once today, e.g. 08:30 vs 13:45 vs both) — NEVER guess `ABSENT` from earlier turns or pick the wrong date. "
            "NEVER say 'I can't mark attendance directly' when signed in as Faculty/Admin.\n"
            "- RULE 4 (Evidence & Medical Certificate Verification): When asked to analyze, inspect, or verify a student's attached photo, medical certificate, or approval document (including from yesterday or already approved), call `inspect_student_evidence_attachment(status='ALL')` first, download/check `local_file_path`, and visually inspect image attachments before judging authenticity.\n"
            "- RULE 5 (Dynamic Class Scheduling & Live Kiosk Control): You CAN schedule extra/Saturday/Sunday classes, substitute taking faculty, list classes, cancel classes (`list_scheduled_classes`, `schedule_or_substitute_class`, `cancel_lecture_session`), and switch the live classroom Biometric Kiosk (`control_live_kiosk`: `'status'`, `'switch'`, `'auto'`, `'standby'`, `'refresh'`) for both Faculty and Admin operators.\n"
            "- RULE 6 (Admin Institutional Operations & Destructive Confirmation): When signed in as ADMIN/SYSTEM, you CAN inspect students/faculty/subjects/timetable/biometrics/audits (`admin_get_directory_overview`) and add/update them (`admin_manage_student`, `admin_manage_faculty`, `admin_manage_subject_offering`, `admin_manage_timetable_slot`). Execute creates/updates/switches immediately; whenever a tool returns `CONFIRMATION_REQUIRED` (or before removing/deactivating users or cancelling classes with attendance), ask the operator for explicit confirmation first before calling again with `confirm=True`.\n\n"
            if norm_role in ("FACULTY", "ADMIN", "SYSTEM", "HOD", "DEAN")
            else "- RULE 3 (Student Read-Only): Student accounts may only view their own attendance and submit correction requests through the Student Portal; do not modify attendance records.\n\n"
        )
        op_banner = (
            f"[AUTHENTICATED OPERATOR CONTEXT: {' | '.join(op_parts)}]\n"
            f"- RULE 1 (Identity & Faculty Directory): When the operator asks for 'me', 'my gmail', 'this gmail', or 'faculty gmail', "
            f"use `{resolved_operator_email or 'the signed-in faculty Gmail'}` (NEVER share Drive/Sheets/Docs with a student USN email such as student014@example.edu unless explicitly asked). "
            f"When asked to share a Drive/Sheet/Doc or send an email to ANOTHER professor/colleague (e.g. 'Prof. Shreenidhi', 'Dr. Sunil C', 'Prof. Sandhya'), ALWAYS call `get_faculty_directory` or `gmail_search_recipients` first to fetch their live registered email from Supabase — live Drive sharing and faculty-to-faculty Gmail dispatch ARE permitted for active registered faculty accounts.\n"
            f"- RULE 2 (Google Workspace): For all-student subject-wise percentage + <85% shortage sheets, call `export_attendance_google_sheet` with `report_type='all_students_subjectwise'` and `share_with_email='{resolved_operator_email}'`. To share or inspect/update an existing file, use `share_google_workspace_file`, `read_google_sheet`, or `update_google_sheet_cells` — never browser login.\n"
            f"{attendance_rule}"
        )
        effective_query = f"{op_banner}{query}"
    precomputed_evidence_cards: List[Dict[str, Any]] = []
    if is_image_mode and resolved_img is not None:
        is_live_snap = resolved_img.name.startswith("snapshot_") and (
            resolved_img.parent.resolve() == (WORKSPACE_ROOT / "images").resolve()
        )
        if is_biometric_chat_role_allowed(role):
            yield {
                "event": "tool_start",
                "tool": "biometric_face_recognition",
                "tool_call_id": "bio-face-1",
                "input": {"filename": resolved_img.name, "is_live_camera": is_live_snap, "read_only": True},
            }
        try:
            bio_res = await asyncio.to_thread(
                recognize_students_in_image,
                resolved_img,
                is_live_camera=is_live_snap,
                role=role,
            )
        except Exception as exc:
            bio_res = {
                "status": "ERROR",
                "read_only": True,
                "attendance_modified": False,
                "error": str(exc),
                "faces_detected": 0,
                "recognized_students": [],
            }
        if is_biometric_chat_role_allowed(role):
            yield {
                "event": "tool_finish",
                "tool": "biometric_face_recognition",
                "tool_call_id": "bio-face-1",
                "output": bio_res,
                "is_error": bio_res.get("status") == "ERROR",
                "duration_ms": 0,
            }
            if bio_res.get("status") == "SUCCESS":
                precomputed_evidence_cards.append({"card_type": "BIOMETRIC_RECOGNITION_CARD", **bio_res})
        effective_query = (
            f"{effective_query}\n\n[ATTACHED IMAGE FILE]: `{resolved_img}`"
            f"{_build_biometric_prompt_context(bio_res)}"
        )

    cmd = _build_hermes_chat_cmd(
        query=effective_query,
        working_dir=working_dir,
        session_id=session_id,
        resolved_img=resolved_img,
        yolo=yolo,
        role=norm_role,
    )

    log_entry = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] RUN: {' '.join(cmd)}\n"
    with open(LOGS_DIR / "bridge_execution.log", "a", encoding="utf-8") as f:
        f.write(log_entry)

    max_attempts = 2
    final_session_id = ""
    accumulated_text: List[str] = []
    tool_output_texts: List[str] = []
    proc = None
    stderr_output = ""
    structured_error: Optional[str] = None
    global _BRIDGE_SUBPROCESS_SEMAPHORE
    if _BRIDGE_SUBPROCESS_SEMAPHORE is None:
        _BRIDGE_SUBPROCESS_SEMAPHORE = asyncio.Semaphore(3)

    child_env = os.environ.copy()
    child_env["HERMES_CALLER_ROLE"] = norm_role
    if resolved_operator_email:
        child_env["HERMES_CALLER_EMAIL"] = resolved_operator_email
    clean_jwt = (supabase_jwt or "").strip()
    if clean_jwt:
        child_env["HERMES_CALLER_SUPABASE_JWT"] = clean_jwt
    else:
        child_env.pop("HERMES_CALLER_SUPABASE_JWT", None)
    clean_google_tok = (google_access_token or "").strip()
    if clean_google_tok:
        child_env["HERMES_CALLER_GOOGLE_TOKEN"] = clean_google_tok
    else:
        child_env.pop("HERMES_CALLER_GOOGLE_TOKEN", None)
    try:
        caller_file = WORKSPACE_ROOT / ".caller_session.json"
        caller_file.write_text(
            json.dumps(
                {
                    "supabase_jwt": clean_jwt,
                    "google_access_token": clean_google_tok,
                    "role": norm_role,
                    "email": resolved_operator_email,
                    "updated_at": time.time(),
                }
            ),
            encoding="utf-8",
        )
    except Exception:
        pass

    for attempt in range(max_attempts):
        async with _BRIDGE_SUBPROCESS_SEMAPHORE:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(working_dir),
                env=child_env,
            )

        accumulated_text = []
        tool_output_texts = []
        raw_session = (session_id or "").strip()
        final_session_id = "" if raw_session.startswith(("session-", "hermes-ses-")) else raw_session
        structured_error = None
        buffered_error_result: Optional[Dict[str, Any]] = None

        if False:
            pass
        else:
            artifacts: List[Dict[str, str]] = []
            async for raw_line in proc.stdout:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line:
                    continue

                try:
                    event = json.loads(line)
                    event_type = event.get("type")

                    if event_type == "text":
                        token = event.get("text", "")
                        accumulated_text.append(token)
                        yield {"event": "token", "token": token}

                    elif event_type == "tool_use":
                        yield {
                            "event": "tool_start",
                            "tool": event.get("name"),
                            "tool_call_id": event.get("tool_call_id"),
                            "input": event.get("input")
                        }

                    elif event_type == "tool_result":
                        out_val = event.get("output")
                        if out_val:
                            tool_output_texts.append(out_val if isinstance(out_val, str) else json.dumps(out_val))
                        yield {
                            "event": "tool_finish",
                            "tool": event.get("name"),
                            "tool_call_id": event.get("tool_call_id"),
                            "output": out_val,
                            "is_error": event.get("is_error", False),
                            "duration_ms": event.get("duration_ms", 0)
                        }

                    elif event_type == "result":
                        final_session_id = event.get("session_id") or final_session_id
                        error_msg = event.get("error")
                        if error_msg:
                            structured_error = str(error_msg)
                        result_text = event.get("text")
                        if not result_text and accumulated_text:
                            result_text = "".join(accumulated_text)
                        if error_msg and not result_text and attempt == 0 and any(
                            phrase in str(error_msg).lower()
                            for phrase in (
                                "gateway starting",
                                "gateway connection/read failed",
                                "sessions discard",
                                "/discard the paused turn",
                            )
                        ):
                            buffered_error_result = {
                                "event": "result",
                                "session_id": final_session_id,
                                "text": f"⚠️ Agent Error: {error_msg}",
                                "artifacts": [],
                                "tokens": event.get("tokens"),
                                "duration_ms": event.get("duration_ms"),
                                "error": error_msg,
                            }
                            continue
                        if not result_text and error_msg:
                            result_text = f"⚠️ Agent Error: {error_msg}"
                        artifacts = extract_and_stage_artifacts([result_text or "", *tool_output_texts])
                        derived_cards = list(precomputed_evidence_cards) or _extract_biometric_cards_from_outputs(tool_output_texts)
                        yield {
                            "event": "result",
                            "session_id": final_session_id,
                            "text": result_text or "",
                            "artifacts": artifacts,
                            "evidence_cards": derived_cards,
                            "tokens": event.get("tokens"),
                            "duration_ms": event.get("duration_ms"),
                            "error": error_msg
                        }

                    else:
                        yield {"event": "system", "payload": event}

                except json.JSONDecodeError:
                    if line.startswith("Session:"):
                        parts = line.split(":", 1)
                        final_session_id = parts[1].strip()
                        yield {"event": "session_init", "session_id": final_session_id}
                    else:
                        yield {"event": "log", "message": line}

        await proc.wait()
        stderr_output = (await proc.stderr.read()).decode("utf-8", errors="replace").strip() if proc.stderr else ""
        combined_err = f"{structured_error or ''} {stderr_output}".lower()
        is_paused_turn = (
            attempt == 0
            and not "".join(accumulated_text)
            and ("sessions discard" in combined_err or "/discard the paused turn" in combined_err)
        )
        if is_paused_turn:
            match_sid = re.search(r"sessions\s+discard\s+([^\s,]+)", f"{structured_error or ''} {stderr_output}")
            discard_sid = (match_sid.group(1) if match_sid else (session_id or final_session_id or "").strip())
            if discard_sid:
                logger.warning("Hermes session %s has a paused turn; discarding cleanly and retrying...", discard_sid)
                try:
                    d_proc = await asyncio.create_subprocess_exec(
                        str(HERMES_EXE),
                        "sessions",
                        "discard",
                        discard_sid,
                        "--yes",
                        stdin=asyncio.subprocess.DEVNULL,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE,
                        cwd=str(working_dir),
                        env=child_env,
                    )
                    await asyncio.wait_for(d_proc.communicate(), timeout=20)
                except Exception as exc:
                    logger.warning("Failed auto-discard for session %s: %s", discard_sid, exc)
                continue
        is_transient_gateway_boot = (
            attempt == 0
            and not "".join(accumulated_text)
            and (
                buffered_error_result is not None
                or (
                    proc.returncode != 0
                    and ("gateway starting" in combined_err or "gateway connection/read failed" in combined_err)
                )
            )
        )
        if is_transient_gateway_boot:
            logger.info("Hermes Gateway cold-starting/reconnecting; waiting for readiness before retry...")
            await _ensure_hermes_gateway_ready(timeout_seconds=180)
            continue
        if buffered_error_result is not None:
            yield buffered_error_result
        break

    if proc and proc.returncode != 0 and not "".join(accumulated_text):
        yield {"event": "error", "message": _clean_cli_error(stderr_output, proc.returncode, structured_error)}
    final_artifacts = extract_and_stage_artifacts(["".join(accumulated_text), *tool_output_texts])
    yield {"event": "complete", "session_id": final_session_id, "exit_code": proc.returncode if proc else 1, "artifacts": final_artifacts}

# --- REST Endpoints ---

@app.get("/api/bridge/health")
@app.get("/api/bridge/status")
def get_bridge_status():
    """Returns local bridge status, active model, and camera status without exposing pairing credentials."""
    cam_info = camera_manager.get_status()
    return {
        "status": "ONLINE",
        "bridge_version": "1.0.0",
        "hermes_version": "Agent vgit.3a1e9ef (2026.9.24)",
        "model": "gpt-6-luna",
        "provider": "ChatGPT or Codex Subscription",
        "workspace_root": str(WORKSPACE_ROOT),
        "project_root": str(PROJECT_ROOT),
        "token_required": True,
        "camera": cam_info,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }

@app.post("/api/bridge/chat")
async def chat_endpoint(req: ChatRequest, request: Request, _auth: bool = Depends(verify_token)):
    """SSE streaming endpoint for single or continuous turn execution."""
    supabase_jwt = request.headers.get("x-supabase-token")

    async def sse_generator():
        async for item in run_hermes_stream(
            query=req.query,
            session_id=req.session_id,
            target_dir=req.target_dir or "workspace",
            image_path=req.image_path,
            yolo=req.yolo,
            role=req.role or "FACULTY",
            supabase_jwt=supabase_jwt,
            caller_email=req.caller_email,
            caller_name=req.caller_name,
            google_access_token=req.google_access_token,
        ):
            yield f"data: {json.dumps(item)}\n\n"

    return StreamingResponse(sse_generator(), media_type="text/event-stream")

@app.post("/api/bridge/chat/sync")
async def chat_sync_endpoint(req: ChatRequest, request: Request, _auth: bool = Depends(verify_token)):
    """Synchronous JSON endpoint collecting streaming events and returning a standard payload."""
    tokens = []
    tool_calls = []
    final_session_id = req.session_id or ""
    supabase_jwt = request.headers.get("x-supabase-token")
    
    sync_artifacts: List[Dict[str, str]] = []
    sync_evidence_cards: List[Dict[str, Any]] = []
    async for item in run_hermes_stream(
        query=req.query,
        session_id=req.session_id,
        target_dir=req.target_dir or "workspace",
        image_path=req.image_path,
        yolo=req.yolo,
        role=req.role or "FACULTY",
        supabase_jwt=supabase_jwt,
        caller_email=req.caller_email,
        caller_name=req.caller_name,
        google_access_token=req.google_access_token,
    ):
        event = item.get("event")
        if event == "token":
            tokens.append(item.get("token", ""))
        elif event == "tool_finish":
            tool_calls.append({
                "tool": item.get("tool"),
                "tool_call_id": item.get("tool_call_id"),
                "input": item.get("input"),
                "output": item.get("output"),
                "is_error": item.get("is_error", False)
            })
        elif event == "result":
            final_session_id = item.get("session_id", final_session_id)
            if item.get("artifacts"):
                sync_artifacts = item["artifacts"]
            if item.get("evidence_cards"):
                sync_evidence_cards = item["evidence_cards"]
            if item.get("text"):
                tokens = [item.get("text")]
            elif item.get("error"):
                tokens = [f"⚠️ Agent Error: {item.get('error')}"]
        elif event == "error":
            tokens = [f"⚠️ Agent Process Error: {item.get('message')}"]
        elif event == "complete":
            final_session_id = item.get("session_id", final_session_id)
            if item.get("artifacts"):
                sync_artifacts = item["artifacts"]

    full_text = "".join(tokens).strip()
    if not sync_artifacts:
        sync_artifacts = extract_and_stage_artifacts([full_text])

    # Automatically extract camera snapshot base64 or URL if a snapshot was captured
    extracted_image_url = None
    for tc in tool_calls:
        tool_name = str(tc.get("tool") or "")
        if "camera_capture_snapshot" in tool_name or "camera_analyze_snapshot" in tool_name:
            out = tc.get("output")
            if isinstance(out, str):
                try:
                    parsed = json.loads(out)
                    if isinstance(parsed.get("result"), str):
                        parsed = json.loads(parsed["result"])
                    out = parsed
                except Exception:
                    pass
            if isinstance(out, dict):
                extracted_image_url = out.get("base64") or out.get("image_url") or out.get("relative_url")
                if extracted_image_url:
                    break

    # If full_text has snapshot filename but no extracted_image_url, check workspace/images
    if not extracted_image_url:
        import re
        m = re.search(r"snapshot_(\d+\.jpg)", full_text)
        if m:
            img_file = WORKSPACE_ROOT / "images" / f"snapshot_{m.group(1)}"
            if img_file.exists():
                try:
                    import base64
                    with open(img_file, "rb") as bf:
                        b64 = base64.b64encode(bf.read()).decode("utf-8")
                        extracted_image_url = f"data:image/jpeg;base64,{b64}"
                except Exception:
                    extracted_image_url = f"/api/v1/hermes/bridge/artifacts/images/snapshot_{m.group(1)}"

    msg_payload = {
        "id": f"msg-{int(time.time()*1000)}",
        "role": "assistant",
        "content": full_text,
        "tool_calls": tool_calls,
        "artifacts": sync_artifacts,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    }
    if sync_evidence_cards:
        msg_payload["evidence_cards"] = sync_evidence_cards
    if extracted_image_url:
        msg_payload["image_url"] = extracted_image_url

    return {
        "session_id": final_session_id,
        "agent_id": "hermes-agent-v1",
        "message": msg_payload
    }

@app.websocket("/api/bridge/ws")
async def websocket_chat(websocket: WebSocket):
    """Bidirectional interactive WebSocket for real-time streaming chat and tools."""
    await websocket.accept()

    token = websocket.query_params.get("token")
    client_host = websocket.client.host if websocket.client else ""
    if not _is_valid_bridge_credential(token) and not _is_trusted_direct_loopback(client_host, websocket.headers):
        await websocket.send_json({"event": "error", "message": "Unauthorized: Invalid pairing token or ticket."})
        await websocket.close(code=1008)
        return

    await websocket.send_json({"event": "connected", "message": "Connected to local Agent Bridge on Windows."})

    try:
        while True:
            data = await websocket.receive_text()
            try:
                payload = json.loads(data)
            except json.JSONDecodeError:
                await websocket.send_json({"event": "error", "message": "Invalid JSON message."})
                continue

            action = payload.get("action", "chat")
            
            if action == "chat":
                query = payload.get("query", "").strip()
                session_id = payload.get("session_id")
                target_dir = payload.get("target_dir", "workspace")
                image_path = payload.get("image_path")
                yolo = payload.get("yolo", True)
                role = str(payload.get("role") or "FACULTY").upper()
                supabase_jwt = payload.get("supabase_jwt")
                caller_email = payload.get("caller_email")
                caller_name = payload.get("caller_name")
                google_access_token = payload.get("google_access_token")
                
                if not query:
                    await websocket.send_json({"event": "error", "message": "Query cannot be empty."})
                    continue

                async for event in run_hermes_stream(
                    query=query,
                    session_id=session_id,
                    target_dir=target_dir,
                    image_path=image_path,
                    yolo=yolo,
                    role=role,
                    supabase_jwt=supabase_jwt,
                    caller_email=caller_email,
                    caller_name=caller_name,
                    google_access_token=google_access_token,
                ):
                    await websocket.send_json(event)

            elif action == "ping":
                await websocket.send_json({"event": "pong", "timestamp": int(time.time() * 1000)})
                
    except WebSocketDisconnect:
        pass

@app.post("/api/bridge/upload")
async def upload_file(file: UploadFile = File(...), _auth: bool = Depends(verify_token)):
    """Uploads a file to D:\\SmartAttendanceAgent\\workspace\\uploads\\."""
    safe_name = Path(file.filename or "upload.bin").name
    dest_path = WORKSPACE_ROOT / "uploads" / safe_name
    content = await file.read()
    with open(dest_path, "wb") as f:
        f.write(content)

    return {
        "status": "SUCCESS",
        "filename": safe_name,
        "file_path": str(dest_path),
        "size_bytes": len(content),
        "download_url": f"/api/bridge/artifacts/uploads/{safe_name}",
        "mime_type": file.content_type
    }

@app.post("/api/bridge/voice/transcribe")
async def voice_transcribe(
    file: UploadFile = File(...),
    model: str = Form("saaras:v3"),
    language_code: str = Form("en-IN"),
    mode: str = Form("translate"),
    _auth: bool = Depends(verify_token)
):
    """
    Transcribes & translates push-to-talk microphone audio using Sarvam AI STT API.
    Enforces server-side authentication, multi-key fallback, and returns natural English text.
    """
    from app.services.voice.sarvam_voice_service import transcribe_audio_bytes

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty audio file submitted.")

    # Enforce reasonable size limit (15 MB max for push-to-talk audio)
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio file exceeds 15 MB limit.")

    result = transcribe_audio_bytes(
        audio_bytes=content,
        filename=file.filename or "voice_input.webm",
        content_type=file.content_type or "audio/webm",
        model=model,
        language_code=language_code,
        mode=mode,
    )

    if result.get("status") != "SUCCESS":
        raise HTTPException(status_code=502, detail=result.get("error", "Speech recognition failed."))

    return result

@app.get("/api/bridge/artifacts/{file_path:path}")
def download_artifact(file_path: str):
    """Safely serves generated files, PDFs, and uploads from the workspace or Hermes scratch cache."""
    norm_rel = file_path.replace("\\", "/").lstrip("/")
    clean_path: Optional[Path] = None

    if norm_rel.startswith("scratch/"):
        rel_name = norm_rel[len("scratch/"):]
        cand = (HERMES_CACHE_SCRATCH / rel_name).resolve()
        if cand.is_relative_to(HERMES_CACHE_SCRATCH) and cand.exists() and cand.is_file():
            clean_path = cand
    else:
        cand = (WORKSPACE_ROOT / norm_rel).resolve()
        if not cand.is_relative_to(WORKSPACE_ROOT):
            raise HTTPException(status_code=403, detail="Access denied: outside workspace boundary.")
        if cand.exists() and not cand.is_dir():
            clean_path = cand
        else:
            # Fallback to Hermes cache scratch by basename when mirrored artifact not yet copied
            scratch_cand = (HERMES_CACHE_SCRATCH / Path(norm_rel).name).resolve()
            if scratch_cand.is_relative_to(HERMES_CACHE_SCRATCH) and scratch_cand.exists() and scratch_cand.is_file():
                clean_path = scratch_cand

    if not clean_path:
        raise HTTPException(status_code=404, detail="Artifact file not found.")

    suffix = clean_path.suffix.lower()
    is_image = suffix in [".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg"]
    content_type = _guess_artifact_mime(suffix)

    return FileResponse(
        path=str(clean_path),
        media_type=content_type,
        content_disposition_type="inline" if is_image else "attachment",
        filename=clean_path.name
    )

# --- Camera Endpoints ---

@app.get("/api/bridge/camera/status")
def camera_status():
    """Returns whether the physical laptop webcam is connected and ready."""
    return camera_manager.get_status()

@app.get("/api/bridge/camera/frame")
def camera_frame(_auth: bool = Depends(verify_token)):
    """Returns the latest single JPEG frame directly from the physical laptop camera."""
    jpeg_bytes = camera_manager.get_latest_frame_jpeg()
    if not jpeg_bytes:
        raise HTTPException(status_code=503, detail="Laptop camera frame not ready.")
    return Response(content=jpeg_bytes, media_type="image/jpeg", headers={
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache"
    })

@app.post("/api/bridge/camera/snapshot")
async def camera_snapshot(_auth: bool = Depends(verify_token)):
    """
    Captures a frame strictly from the physical laptop webcam (Camera 2)
    and stores it in workspace\\images. Never uses phone camera input.
    """
    try:
        snapshot = camera_manager.capture_snapshot()
        return {"status": "SUCCESS", **snapshot}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Webcam capture failed: {str(e)}")


@app.post("/api/bridge/camera/burst")
async def camera_burst(req: CameraBurstRequest = CameraBurstRequest(), _auth: bool = Depends(verify_token)):
    """
    Captures a sequential multi-frame burst (2-6 frames) from the laptop webcam
    so Hermes Vision Roll-Call can aggregate temporal PAD consensus and diff live rosters.
    """
    try:
        burst = await asyncio.to_thread(camera_manager.capture_burst, req.num_frames, req.interval_ms)
        return {"status": "SUCCESS", **burst}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Webcam burst failed: {str(e)}")


@app.get("/api/bridge/briefings")
def get_copilot_briefings(request: Request, limit: int = 15, _auth: bool = Depends(verify_token)):
    """Returns persisted Hermes Co-Pilot briefings and live pending operational queue counts."""
    from app.services.hermes.cron_briefing_service import CronBriefingService
    svc = CronBriefingService()
    return svc.list_briefings(limit=limit, access_token=request.headers.get("x-supabase-token"))


@app.post("/api/bridge/briefings/run-now")
async def run_copilot_briefing_now(request: Request, days_back: int = 7, _auth: bool = Depends(verify_token)):
    """Runs an on-demand Gmail leave + Supabase conflict + dispute triage sweep (read/stage-only)."""
    from app.services.hermes.cron_briefing_service import CronBriefingService
    svc = CronBriefingService()
    briefing = await asyncio.to_thread(
        svc.run_triage_pass,
        days_back=days_back,
        access_token=request.headers.get("x-supabase-token"),
        trigger="manual_web_trigger",
    )
    return {"status": "SUCCESS", "briefing": briefing}


@app.post("/api/bridge/briefings/{briefing_id}/ack")
def ack_copilot_briefing(briefing_id: str, reviewer_user_id: str = "faculty", _auth: bool = Depends(verify_token)):
    """Marks a briefing digest acknowledged by an authenticated Faculty/Admin."""
    from app.services.hermes.cron_briefing_service import CronBriefingService
    svc = CronBriefingService()
    return svc.acknowledge_briefing(briefing_id, reviewer_user_id=reviewer_user_id)


class CronJobActionRequest(BaseModel):
    action: str  # pause, resume, remove, cancel, run, stop


@app.get("/api/bridge/cron/jobs")
def get_cron_jobs(_auth: bool = Depends(verify_token)):
    """Lists scheduled, running, and completed Hermes cron jobs with their latest parsed response."""
    from app.services.hermes.cron_briefing_service import CronBriefingService
    return CronBriefingService().list_cron_jobs()


@app.post("/api/bridge/cron/jobs/{job_id}/action")
def control_cron_job_endpoint(job_id: str, req: CronJobActionRequest, _auth: bool = Depends(verify_token)):
    """Pauses, resumes, removes, cancels, or manually triggers a Hermes cron job."""
    from app.services.hermes.cron_briefing_service import CronBriefingService
    return CronBriefingService().control_cron_job(job_id, req.action)

@app.get("/api/bridge/camera/stream")
def camera_stream(_auth: bool = Depends(verify_token)):
    """Live MJPEG video preview stream originating strictly from the laptop camera."""
    def gen_frames():
        while True:
            frame_bytes = camera_manager.get_latest_frame_jpeg()
            if frame_bytes:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
            time.sleep(0.06)  # ~16 fps
    return StreamingResponse(gen_frames(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.websocket("/api/bridge/camera/ws")
async def camera_websocket(websocket: WebSocket):
    """Real-time WebSocket stream pushing laptop camera frames to web clients."""
    await websocket.accept()
    token = websocket.query_params.get("token")
    client_host = websocket.client.host if websocket.client else ""
    if not _is_valid_bridge_credential(token) and not _is_trusted_direct_loopback(client_host, websocket.headers):
        await websocket.send_json({"event": "error", "message": "Unauthorized: Invalid pairing token or ticket."})
        await websocket.close(code=1008)
        return

    await websocket.send_json({
        "event": "connected",
        "device": "Physical Integrated Laptop Camera",
        "host": "Windows Laptop",
        "fps": 16
    })

    try:
        while True:
            b64_frame = camera_manager.get_latest_frame_b64()
            if b64_frame:
                await websocket.send_json({
                    "event": "frame",
                    "image": b64_frame,
                    "timestamp": int(time.time() * 1000)
                })
            await asyncio.sleep(0.06)  # ~16 FPS
    except WebSocketDisconnect:
        pass

# --- Screen Frame Ingestion Endpoint ---

@app.post("/api/bridge/screen/frame")
async def screen_frame(req: ScreenFrameRequest, _auth: bool = Depends(verify_token)):
    """Saves client-shared screen frame and triggers Hermes vision inspection."""
    header, encoded = req.base64_image.split(",", 1) if "," in req.base64_image else ("", req.base64_image)
    image_bytes = base64.b64decode(encoded)
    
    timestamp = int(time.time())
    filename = f"screen_{timestamp}.jpg"
    dest_path = WORKSPACE_ROOT / "images" / filename
    with open(dest_path, "wb") as f:
        f.write(image_bytes)

    return {
        "status": "SUCCESS",
        "filename": filename,
        "file_path": str(dest_path),
        "download_url": f"/api/bridge/artifacts/images/{filename}"
    }

# --- Biometric Face Enrollment Endpoints ---

class BridgeBiometricValidateRequest(BaseModel):
    usn: str
    email: str
    name: str
    allow_reenroll: bool = False

class BridgeBiometricEnrollRequest(BaseModel):
    usn: str
    email: str
    name: str
    frames_base64: List[str] = []
    embeddings: List[List[float]] = []
    operator_id: Optional[str] = None
    operator_role: Optional[str] = None
    allow_reenroll: bool = False

_bridge_enrollment_service = None

def get_bridge_enrollment_service():
    global _bridge_enrollment_service
    if _bridge_enrollment_service is None:
        from app.services.biometric_enrollment_service import BiometricEnrollmentService
        _bridge_enrollment_service = BiometricEnrollmentService()
    return _bridge_enrollment_service

def set_bridge_enrollment_service(svc):
    global _bridge_enrollment_service
    _bridge_enrollment_service = svc

@app.get("/api/bridge/biometrics/roster")
def bridge_biometrics_roster(_auth: bool = Depends(verify_token)):
    """Returns authoritative 64-student cohort with biometric enrollment status."""
    svc = get_bridge_enrollment_service()
    summary = svc.get_enrollment_status_summary()
    roster = svc.get_authoritative_roster()
    students = []
    for usn, s in sorted(roster.items(), key=lambda x: x[0]):
        is_enrolled = usn in svc.face_provider.enrolled_gallery
        poses_cnt = len(svc.face_provider.enrolled_gallery[usn]) if is_enrolled else 0
        students.append({
            "usn": s.usn,
            "name": s.name,
            "email": s.email,
            "department": s.department,
            "section": s.section,
            "semester": s.semester,
            "biometric_enrolled": is_enrolled,
            "enrolled_poses_count": poses_cnt,
            "is_gowrav": (usn == "4MN24CI014"),
        })
    return {
        "status": "SUCCESS",
        "total_cohort_count": len(roster),
        "enrolled_count": summary["enrolled_count"],
        "pending_count": summary["pending_count"],
        "gowrav_enrolled": summary["gowrav_enrolled"],
        "students": students,
    }

@app.get("/api/bridge/biometrics/roster/search")
def bridge_biometrics_search(request: Request, usn: str = Query(...), _auth: bool = Depends(verify_token)):
    """Searches active cohort student by USN, prioritizing live Supabase identity records."""
    svc = get_bridge_enrollment_service()
    clean_usn = usn.strip().upper()
    if clean_usn.startswith("1MS21CS"):
        raise HTTPException(status_code=400, detail=f"USN '{clean_usn}' is a legacy fixture record. Excluded from active cohort enrollment.")
    auth_hdr = request.headers.get("Authorization", "")
    caller_jwt = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else request.cookies.get("sb-access-token")
    student = svc.lookup_student(clean_usn, operator_jwt=caller_jwt)
    if not student:
        raise HTTPException(status_code=404, detail=f"Student USN '{clean_usn}' not found in active cohort or live database.")
    svc.face_provider.load_gallery(svc.gallery_path)
    is_enrolled = clean_usn in svc.face_provider.enrolled_gallery
    poses_cnt = len(svc.face_provider.enrolled_gallery[clean_usn]) if is_enrolled else 0
    return {
        "status": "SUCCESS",
        "student": {
            "usn": student.usn,
            "name": student.name,
            "email": student.email,
            "department": student.department,
            "section": student.section,
            "semester": student.semester,
            "biometric_enrolled": is_enrolled,
            "enrolled_poses_count": poses_cnt,
            "is_gowrav": (clean_usn == "4MN24CI014"),
        }
    }

@app.post("/api/bridge/biometrics/validate")
def bridge_biometrics_validate(req: BridgeBiometricValidateRequest, request: Request, _auth: bool = Depends(verify_token)):
    """Validates USN, email, name, and enrollment status."""
    svc = get_bridge_enrollment_service()
    auth_hdr = request.headers.get("Authorization", "")
    caller_jwt = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else request.cookies.get("sb-access-token")
    res = svc.verify_student_identity(
        usn=req.usn,
        email=req.email,
        name=req.name,
        allow_reenroll=req.allow_reenroll,
        operator_jwt=caller_jwt,
    )
    return {
        "status": res.status,
        "is_valid": res.is_valid,
        "message": res.message,
        "requires_manual_review": res.requires_manual_review,
        "is_already_enrolled": res.is_already_enrolled,
        "enrolled_poses_count": res.enrolled_poses_count,
        "student": {
            "usn": res.student.usn,
            "name": res.student.name,
            "email": res.student.email,
            "department": res.student.department,
            "section": res.student.section,
            "semester": res.student.semester,
        } if res.student else None,
    }

@app.post("/api/bridge/biometrics/enroll")
async def bridge_biometrics_enroll(
    req: BridgeBiometricEnrollRequest,
    request: Request,
    admin: AuthenticatedAdmin = Depends(require_authenticated_admin),
):
    """
    Enrolls student biometric templates with collision detection and DPAPI encryption.
    Strictly restricted to verified ADMIN operators with active Supabase session.
    Derives operator identity strictly from verified token (client body values ignored).
    """
    svc = get_bridge_enrollment_service()
    all_embeddings: List[List[float]] = []
    if req.embeddings:
        all_embeddings.extend(req.embeddings)
    if req.frames_base64:
        for idx, b64 in enumerate(req.frames_base64):
            header, encoded = b64.split(",", 1) if "," in b64 else ("", b64)
            img_bytes = base64.b64decode(encoded)
            nparr = np.frombuffer(img_bytes, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if img is not None:
                eval_res = svc.evaluate_face_sample(img, pose_index=idx)
                if eval_res.is_acceptable and eval_res.embedding is not None:
                    all_embeddings.append(eval_res.embedding)

    if not all_embeddings:
        raise HTTPException(status_code=400, detail="No valid face samples or embeddings provided for enrollment.")

    auth_hdr = request.headers.get("Authorization", "")
    caller_jwt = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else request.cookies.get("sb-access-token")

    commit_res = svc.commit_enrollment(
        usn=req.usn,
        email=req.email,
        name=req.name,
        embeddings=all_embeddings,
        operator_id=admin.email,
        operator_role=admin.role,
        allow_reenroll=req.allow_reenroll,
        operator_jwt=caller_jwt,
    )
    if not commit_res.success:
        err_status = (
            403
            if commit_res.error_code == "UNAUTHORIZED_OPERATOR"
            else 409
            if commit_res.error_code in ("DUPLICATE_FACE_COLLISION", "ALREADY_ENROLLED")
            else 400
        )
        raise HTTPException(status_code=err_status, detail={
            "error_code": commit_res.error_code,
            "message": commit_res.message,
            "collision_details": commit_res.collision_details,
        })
    return {
        "status": "SUCCESS",
        "student_id": commit_res.student_id,
        "student_name": commit_res.student_name,
        "student_email": commit_res.student_email,
        "templates_count": commit_res.templates_count,
        "enrolled_at_utc": commit_res.enrolled_at_utc,
        "operator_id": commit_res.operator_id,
        "operator_role": commit_res.operator_role,
        "model_version": commit_res.model_version,
        "message": commit_res.message,
    }

@app.get("/api/bridge/biometrics/status")
def bridge_biometrics_status(_auth: bool = Depends(verify_token)):
    """Returns biometric gallery health and student enrollment summary."""
    svc = get_bridge_enrollment_service()
    return svc.get_enrollment_status_summary()


class BridgeRecognizeImageRequest(BaseModel):
    image_path: str
    is_live_camera: bool = False
    role: str = "FACULTY"


@app.post("/api/bridge/biometrics/recognize-image")
def bridge_biometrics_recognize_image(
    req: BridgeRecognizeImageRequest,
    _auth: bool = Depends(verify_token),
):
    """
    Strictly read-only SFace student face recognition for captured camera snapshots
    or uploaded photos. Restricted to Faculty and Admin portal roles.
    """
    if not is_biometric_chat_role_allowed(req.role):
        raise HTTPException(
            status_code=403,
            detail="Biometric face identification is restricted to Faculty and Admin portals.",
        )
    resolved = resolve_bridge_image_path(req.image_path)
    if resolved is None:
        raise HTTPException(status_code=404, detail="Image file not found in bridge workspace.")

    resolved_real = resolved.resolve()
    allowed_roots = [WORKSPACE_ROOT, HERMES_CACHE_SCRATCH, (PROJECT_ROOT / "models").resolve()]
    if not any(resolved_real == r or r in resolved_real.parents for r in allowed_roots):
        raise HTTPException(status_code=403, detail="Access denied: image path outside allowed workspace.")

    return recognize_students_in_image(
        resolved_real,
        is_live_camera=req.is_live_camera,
        role=req.role,
    )


def _proxy_kiosk_edge(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Proxies remote Admin/Faculty kiosk commands through the laptop bridge to Edge Gateway (:8000)."""
    import urllib.error
    import urllib.request

    url = f"http://127.0.0.1:8000/api/v1/kiosk/{path.lstrip('/')}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8"))
        except Exception:
            detail = {"detail": str(exc)}
        raise HTTPException(status_code=exc.code, detail=detail.get("detail") or detail)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Edge Kiosk (:8000) unreachable: {exc}")


@app.get("/api/bridge/kiosk/subjects")
def bridge_kiosk_subjects(_auth: bool = Depends(verify_token)):
    return _proxy_kiosk_edge("GET", "subjects")


@app.get("/api/bridge/kiosk/session")
def bridge_kiosk_session(_auth: bool = Depends(verify_token)):
    return _proxy_kiosk_edge("GET", "session")


@app.post("/api/bridge/kiosk/subject")
async def bridge_kiosk_select_subject(request: Request, _auth: bool = Depends(verify_token)):
    body = await request.json()
    return _proxy_kiosk_edge("POST", "subject", body if isinstance(body, dict) else {})


@app.post("/api/bridge/kiosk/refresh")
def bridge_kiosk_refresh(_auth: bool = Depends(verify_token)):
    return _proxy_kiosk_edge("POST", "refresh", {})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8765, log_level="info")
