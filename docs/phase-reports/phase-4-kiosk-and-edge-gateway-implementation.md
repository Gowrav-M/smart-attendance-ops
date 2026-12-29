# Phase 4 — PAD Validation Update, Professional Kiosk UI & Local Edge Gateway
**Smart Attendance Monitoring System (IoT Based)**  
**Institution:** Maharaja Institute of Technology Thandavapura  
**Department:** Computer Science & Engineering (AI & ML)  
**Host Platform:** Lenovo LOQ 15IRH8 (Intel Core i7-13620H, 16 GB DDR5, Windows 11 Home 64-bit, SunplusIT Integrated Camera DirectShow Index 1)  
**Date:** November 1, 2026  
**Status:** IMPLEMENTED, VERIFIED & PRODUCTION HARDENED  

---

## 1. Repository Inspection & Starting Baseline

- **Starting Git Commit:** `4bb2456` (`feat(security): retire iPhone Touch ID and harden Lenovo LOQ computer-vision biometric gateway`).
- **Preserved Foundation Commits:**
  - `eb66881`: Physical laptop camera dedication, low-latency vision pipeline, SQLite persistence.
  - `cd9409d`: Phase 3 lecture lifecycle, academic intelligence, and attendance reconciliation.
- **Biometric Foundation Preserved:**
  - YuNet face detection & 5-point landmark localization (ONNX).
  - SFace 128-dimensional deep feature extraction (ONNX).
  - DPAPI + AES-256-GCM encrypted biometric template store (`data/embeddings/enrolled_faces.enc`).
  - MiniFASNet dual-scale ensemble presentation attack detection (Scale 2.7 + Scale 4.0).
  - Active 2-stage randomized head yaw/pitch challenge response.
  - Zero iPhone 7 / Touch ID dependencies in the active attendance loop.

---

## 2. Manual Physical Presentation Attack Test Results

On November 1, 2026, manual physical security testing of the live computer-vision pipeline was conducted on the physical Lenovo LOQ Integrated Camera (DirectShow Index 1):

| Test Vector | Method & Conditions | Expected Result | Observed Result | Evidence & Pipeline State |
| :--- | :--- | :--- | :--- | :--- |
| **Genuine Live Face** | Student face presented directly to physical laptop camera; natural ambient classroom lighting; head pose challenge satisfied | AUTHORIZED | **ACCEPTED** | `PipelineStage.ATTENDANCE_AUTHORIZED` (SFace similarity $\ge 0.52$, PAD score $\ge 0.85$, Class 1 argmax) |
| **Phone-Screen Video/Photo Replay Attack** | Enrolled student face displayed on high-resolution mobile phone screen (OLED/LCD) and presented directly before the webcam | BLOCKED / LOCKED | **BLOCKED** | `PipelineStage.SPOOF_DETECTED` (MiniFASNet dual-scale ensemble flagged attack Class 0/2; automated barcode override locked out) |

### Critical Scope & Scientific Limitations (Mandatory Disclosure)
1. **Manual Qualitative Observations, Not Automated Benchmarks:** These tests represent manually conducted spot-checks, not a statistically exhaustive benchmark suite.
2. **No Claim of Universal Attack Invariance:** Successful blocking of a smartphone screen replay does not imply that all presentation attack instruments (e.g., 3D silicone masks, hyper-realistic printed paper cutouts, curved displays, or adversarial lighting) will be thwarted.
3. **No Statistical Error Rate Claims:** These qualitative tests do not constitute verified empirical False Acceptance Rate (FAR), False Rejection Rate (FRR), Attack Presentation Classification Error Rate (APCER), or Bona Fide Presentation Classification Error Rate (BPCER) under ISO/IEC 30107-3 standards.
4. **Separation of Genuine Verification from Liveness/PAD:** Genuine acceptance required both identity matching (SFace $\ge 0.52$ with $\ge 0.12$ margin) and bona fide presentation classification. Rejection of the phone screen replay occurred at the PAD/liveness boundary prior to identity authorization.
5. **No Threshold Degradation:** Operational thresholds were not lowered to achieve these results (SFace threshold: 0.52, separation margin: 0.12, MiniFASNet live threshold: 0.85, attack threshold: 0.60).

---

## 3. Files Created, Modified & Removed

| File Path | Action | Description |
| :--- | :--- | :--- |
| `app/main.py` | **Created** | Unified FastAPI Edge Gateway application with lifecycle manager, CORS, static mounting, and router integration. |
| `app/api/kiosk.py` | **Created** | Kiosk REST endpoints (`/stream`, `/state`, `/reset`, `/record`, `/barcode`, `/session`) and real-time WebSocket (`/ws`). |
| `app/api/outbox.py` | **Created** | REST endpoints for outbox queue monitoring (`/status`) and manual synchronization triggering (`/sync`). |
| `app/services/camera_stream_manager.py` | **Created** | Owns physical DirectShow camera stream, continuous vision loop, JPEG frame encoding, and WebSocket queue broadcasting. |
| `app/services/outbox_sync_worker.py` | **Created** | Background sync worker handling offline resilience, retries, idempotency tracking, and dispute flagging. |
| `app/services/hermes/schemas.py` | **Created** | Pydantic contracts for the 8 planned Hermes MCP tools with human-in-the-loop approval status. |
| `app/services/hermes/boundaries.py` | **Created** | Operational boundary enforcing that Hermes can propose changes, but cannot self-approve. |
| `app/services/hermes/__init__.py` | **Created** | Package exports for Hermes academic operations module. |
| `app/static/kiosk/index.html` | **Created** | Responsive, institutional classroom kiosk interface (MIT Thandavapura). |
| `app/static/kiosk/css/styles.css` | **Created** | Institutional CSS design system adhering to `/design-taste-frontend-v1` and `/ui-ux-pro-max` (Anti-purple, No-emoji). |
| `app/static/kiosk/js/state.js` | **Created** | Declarative mapping for the 15 required UI states with titles, messages, and hints. |
| `app/static/kiosk/js/components/status_badge.js` | **Created** | DOM component managing state hero banner, gate telemetry badges, and button states. |
| `app/static/kiosk/js/components/camera.js` | **Created** | Component managing telemetry strip, active challenge floating banner, and countdown timers. |
| `app/static/kiosk/js/components/barcode_modal.js` | **Created** | Interactive modal for College ID barcode entry with presentation-attack lockout enforcement. |
| `app/static/kiosk/js/app.js` | **Created** | Main frontend controller with WebSocket auto-reconnect, keyboard shortcuts, and clock. |
| `app/db/outbox.py` | **Modified** | Enhanced with `sync_status` (`PENDING`, `SYNCING`, `SYNCED`, `FAILED`, `DISPUTED`), deterministic idempotency keys, and dispute flagging. |
| `tests/test_outbox_sync_worker.py` | **Created** | 4 automated tests verifying offline queuing, sync acknowledgment, dispute flagging, and idempotency. |
| `tests/test_hermes_boundaries.py` | **Created** | 3 automated tests verifying proposal drafting, faculty approval, and unauthorized self-approval blocking. |
| `tests/test_kiosk_api_and_gateway.py` | **Created** | 6 automated tests verifying session info, state retrieval, reset, barcode success, and spoof lockout (403 Forbidden). |

---

## 4. Architecture and Data Flow

```
                      ┌───────────────────────────────────────────────┐
                      │    Lenovo LOQ Physical Laptop Webcam (DSHOW)   │
                      └───────────────────────┬───────────────────────┘
                                              │ 1280x720 @ 30 FPS
                                              ▼
                      ┌───────────────────────────────────────────────┐
                      │             CameraStreamManager               │
                      │  - DirectShow Acquisition (Index 1)           │
                      │  - Mirroring (Selfie View)                    │
                      │  - Multi-Gate Vision Orchestrator Cycle       │
                      │  - Low-Latency JPEG Encoding                  │
                      └───────┬───────────────────────────────┬───────┘
                              │ MJPEG Frames                  │ WebSocket Telemetry
                              ▼                               ▼
                 ┌───────────────────────────┐   ┌───────────────────────────┐
                 │ GET /api/v1/kiosk/stream  │   │     WS /api/v1/kiosk/ws   │
                 └────────────┬──────────────┘   └─────────────┬─────────────┘
                              │                                │
                              └───────────────┬────────────────┘
                                              ▼
                      ┌───────────────────────────────────────────────┐
                      │    FastAPI Classroom Kiosk UI (Localhost)     │
                      │  - Chromium Kiosk Mode (No Node.js / Zero CDN) │
                      │  - 15 Distinct Biometric & System UI States   │
                      │  - Facial Alignment Target Oval               │
                      │  - Real-time Gate Indicators                  │
                      └───────────────────────┬───────────────────────┘
                                              │ Attendance Authorized
                                              ▼
                      ┌───────────────────────────────────────────────┐
                      │          Local Edge Persistence Store         │
                      │  - SQLite Attendance DB (data/attendance.db)  │
                      │  - Immutable Audit Ledger (data/ledger.jsonl) │
                      │  - Transactional SQLite Outbox (edge_outbox)  │
                      └───────────────────────┬───────────────────────┘
                                              │ Idempotent Push
                                              ▼
                      ┌───────────────────────────────────────────────┐
                      │              OutboxSyncWorker                 │
                      │  - Online Connectivity Detection              │
                      │  - Exponential Backoff Retries                │
                      │  - State Conflict -> DISPUTED Flagging        │
                      └───────────────────────┬───────────────────────┘
                                              │ HTTPS / TLS (Future)
                                              ▼
                      ┌───────────────────────────────────────────────┐
                      │       Supabase Cloud Database & RLS           │
                      │  - Remote Student/Faculty/Admin Portals       │
                      │  - Vercel Web App (Over Cellular / Multi-WiFi)│
                      └───────────────────────────────────────────────┘
```

---

## 5. API Endpoints and Schemas

### 5.1 Kiosk Endpoints (`/api/v1/kiosk`)
- `GET /api/v1/kiosk/stream`: Multipart MJPEG video stream (`multipart/x-mixed-replace; boundary=frame`).
- `WebSocket /api/v1/kiosk/ws`: Real-time JSON telemetry stream (~30 FPS).
- `GET /api/v1/kiosk/state`: Returns the latest telemetry snapshot.
- `POST /api/v1/kiosk/reset`: Resets active liveness challenge.
- `POST /api/v1/kiosk/record`: Commits authorized attendance to SQLite and outbox.
- `POST /api/v1/kiosk/barcode`: Submits physical student barcode. **Returns HTTP 403 Forbidden if a presentation attack was detected.**
- `GET /api/v1/kiosk/session`: Returns dynamic academic lecture details (`session_id`, `course_code`, `status`, `faculty_name`, `classroom`).

### 5.2 Outbox Endpoints (`/api/v1/outbox`)
- `GET /api/v1/outbox/status`: Returns queue counts (`PENDING`, `SYNCING`, `SYNCED`, `FAILED`, `DISPUTED`), total unsynced records, and last sync timestamp.
- `POST /api/v1/outbox/sync`: Triggers an immediate synchronization pass.

---

## 6. The 15 Classroom Kiosk UI States

The kiosk UI supports 15 distinct, mutually exclusive states reflecting backend authority:

| State Key | Trigger Condition | Visual Appearance & Theme | Student Action Required |
| :--- | :--- | :--- | :--- |
| `IDLE` | No face in frame; camera stream active | Slate Card / Cyan Dashed Oval | Step into camera frame |
| `CAMERA_UNAVAILABLE` | Physical webcam disconnected / busy | Crimson Banner / Hardware Alert | Notify lab administrator |
| `FACE_DETECTED` | Face localized; checking quality | Amber Pulsing Indicator | Hold still in frame |
| `POOR_QUALITY` | Image is blurry or too dim | Amber Banner with Hint | Move closer / adjust room lighting |
| `LIVENESS_CHALLENGE` | Active challenge step in progress | Cyan/Amber Banner with Countdown | Follow on-screen head movement prompt |
| `AUTHENTICATING` | Anti-spoof passed; computing embedding | Cyan Accent / Progress Indicator | Maintain neutral gaze |
| `VERIFIED` | Identity confirmed ($s \ge 0.52, \Delta \ge 0.12$) | Emerald Green Glow / Solid Oval | Attendance recorded; enter classroom |
| `UNKNOWN_FACE` | Face not found in enrolled gallery | Amber Card with 15s Countdown | Guided retry / use barcode fallback |
| `AMBIGUOUS` | Runner-up margin $< 0.12$ | Amber Card / Retry Guidance | Look squarely at camera lens |
| `SPOOF_SUSPECTED` | Presentation attack detected (screen/photo) | Deep Crimson Alert / Solid Red Oval | **Barcode blocked; report to instructor** |
| `BARCODE_FALLBACK` | Guided retry timed out without spoof | Cyber Blue Banner | Present physical College ID card |
| `FACULTY_REVIEW` | Unresolved exception or spoof dispute | Amber/Crimson Card | Consult course instructor |
| `OFFLINE` | No internet connection detected | Yellow Header Badge (`OFFLINE`) | System operational; events queue locally |
| `SYNC_PENDING` | Offline records queued in SQLite outbox | Orange Header Badge (`OUTBOX: N`) | Automatic background synchronization |
| `ERROR` | Internal server or unhandled exception | Red Alert Banner | Contact technical support |

---

## 7. Security Controls Implemented

1. **Localhost Isolation:** Camera access and raw frames are strictly confined to the classroom laptop; the video stream is never exposed to the public internet or external APIs.
2. **Anti-Spoof Lockout of Barcode Override (Rule 5):** When MiniFASNet or active challenge indicates a presentation attack, `barcode_override_allowed` is set to `False`. Calling `POST /api/v1/kiosk/barcode` immediately returns `403 Forbidden`.
3. **Deterministic Idempotency:** Outbox event keys are generated as:
   $$\text{Idempotency Key} = \text{UUIDv5}(\text{NAMESPACE\_OID}, \text{session\_id} + ":" + \text{student\_id})$$
   Duplicate scans or network retries within the same session can never create duplicate attendance records.
4. **State Conflict & Dispute Flagging:** If the cloud sync detects that a remote faculty override already modified the session attendance before the offline kiosk synced, the event is flagged as `DISPUTED` with the conflict reason preserved. It is never silently overwritten.
5. **Human-in-the-Loop AI Governance:** Hermes cannot approve its own proposals or write directly to attendance records. Calling `review_and_approve_proposal` with `reviewer_user_id='hermes-agent'` raises `UnauthorizedAgentActionError`.

---

## 8. Database Schema & Migration Status

### 8.1 Local SQLite Outbox Migration (`app/db/outbox.py`)
The local SQLite WAL schema has been upgraded to support full state tracking:
```sql
CREATE TABLE IF NOT EXISTS edge_outbox (
    client_event_id TEXT PRIMARY KEY,
    device_hardware_uuid TEXT NOT NULL,
    session_id TEXT NOT NULL,
    payload_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    source_timestamp_utc TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    is_synced INTEGER NOT NULL DEFAULT 0,
    sync_status TEXT NOT NULL DEFAULT 'PENDING',  -- PENDING, SYNCING, SYNCED, FAILED, DISPUTED
    idempotency_key TEXT,
    dispute_reason TEXT,
    synced_at_utc TEXT,
    server_ack_id TEXT,
    retry_count INTEGER NOT NULL DEFAULT 0,
    last_error TEXT
);
```

### 8.2 Production PostgreSQL Migration (`migrations/001_initial_schema.sql`)
The cloud schema is defined and verified:
- Compatible with Supabase PostgreSQL (Postgres 15+).
- Enforces strict Row Level Security (RLS) on all academic tables.
- Implements user roles (`STUDENT`, `FACULTY`, `HOD`, `DEAN`, `ADMIN`).
- Implements verification channels (`FACE_MATCH_WITH_LIVENESS`, `BARCODE_FAILOVER`, `TEACHER_MANUAL_OVERRIDE`).

---

## 9. Supabase and Vercel Readiness Audit

An inspection of active cloud infrastructure was performed via `supabase-mcp-server`:

### 9.1 Existing Connected Cloud Projects
1. `stmmfgmmkbgcldpjzzzh` (Name: "DBMS", Region: `ap-northeast-2`, Status: `ACTIVE_HEALTHY`):
   - Contains 49 tables related to incident signal prediction and spatial intelligence.
   - **Does NOT belong to Smart Attendance.**
   - Security advisory: 12 tables have RLS disabled.
2. `ivlsnpoezevvndfszgxq` (Name: "Sustainable", Region: `ap-south-1`, Status: `INACTIVE`).
3. `qkphraxiuocuueqqkvtx` (Name: "personal-finance-ai", Region: `ap-south-1`, Status: `INACTIVE`).

### 9.2 Readiness Audit Conclusion
- **Dedicated Project Status:** No Supabase project is currently allocated to Smart Attendance.
- **Migration Readiness:** `migrations/001_initial_schema.sql` is ready to be applied once the user allocates a dedicated project.
- **Vercel Remote Portal:** Architecture designed for Next.js 15 App Router connecting to Supabase over HTTPS. No portal is deployed yet (no false claims).
- **Service Keys:** Supabase service-role keys are strictly kept on the backend; never exposed to browsers or edge clients.

---

## 10. Hermes Agent Integration Plan

Eight typed MCP tools are defined in `app/services/hermes/schemas.py`:
1. `student-attendance-ops`: Query student attendance, calculate percentages, and detect shortage alerts.
2. `faculty-attendance-ops`: Faculty session check-in and substitute teacher recording.
3. `timetable-intelligence`: Query room allocations and instructor schedules.
4. `attendance-shortage-intelligence`: Identify students below 75% attendance threshold with recovery calculations.
5. `attendance-investigator`: Correlate biometric logs, barcode scans, and outbox dispute records.
6. `academic-report-automation`: Generate monthly attendance and exam-eligibility summaries.
7. `faculty-communication`: Draft prioritized notices to course instructors.
8. `policy-and-audit`: Draft attendance correction proposals.

### Human-in-the-Loop Invariant
Hermes operates strictly as an investigator and advisor. Official record updates require explicit human faculty review (`review_and_approve_proposal`). Self-approval by Hermes is structurally prevented.

---

## 11. Test Execution & Verification Results

Full automated regression testing was executed via `pytest`:
- **Total Tests Collected:** **103 items**
- **Test Results:** **103 passed in 17.01s (100% success rate, 0 failures)**
- **Test Breakdown:**
  - `tests/test_active_liveness.py`: 3 passed
  - `tests/test_api_auth.py`: 2 passed
  - `tests/test_attendance_recorder.py`: 1 passed
  - `tests/test_biometric_security_and_discovery.py`: 5 passed
  - `tests/test_biometric_verification_orchestrator.py`: 8 passed
  - `tests/test_crypto_token.py`: 5 passed
  - `tests/test_device_auth.py`: 9 passed
  - `tests/test_event_contracts.py`: 3 passed
  - `tests/test_hermes_boundaries.py`: 3 passed
  - `tests/test_ingestion_service.py`: 5 passed
  - `tests/test_kiosk_api_and_gateway.py`: 6 passed
  - `tests/test_mock_rfid.py`: 7 passed
  - `tests/test_outbox_sync_worker.py`: 4 passed
  - `tests/test_phase3_academic_engine.py`: 20 passed
  - `tests/test_presentation_attack_detection.py`: 4 passed
  - `tests/test_sqlite_outbox.py`: 6 passed
  - `tests/test_vision_pipeline.py`: 12 passed
- **Linter Status:** `uv run ruff check .` $\implies$ **All checks passed (0 errors, 0 warnings)**.

---

## 12. Instructions to Launch and Test the Application

### 12.1 Run the Local Edge Gateway & Kiosk Server
```powershell
uv run python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 12.2 Open the Classroom Attendance Kiosk
Open in Microsoft Edge or Google Chrome in Kiosk Mode:
```powershell
msedge --kiosk http://127.0.0.1:8000/kiosk
```
Or simply navigate to:
```
http://127.0.0.1:8000/kiosk
```

### 12.3 Keyboard Controls
- `R`: Reset the active liveness challenge.
- `A`: Record official attendance (persists when authorized).
- `B`: Open College ID Barcode Fallback modal.
- `Esc`: Dismiss modal.

### 12.4 Run Automated Tests
```powershell
uv run pytest
uv run ruff check .
```
