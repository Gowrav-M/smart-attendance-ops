# Smart Attendance Ops

Offline-first classroom attendance engine, local biometric kiosk, cloud academic portal, and MCP agent backend built for VTU 2022 Scheme (85% attendance rule) engineering departments.

Live demo: [attendance.gowrav.tech](https://attendance.gowrav.tech) · License: [MIT](LICENSE) · Security: [SECURITY.md](SECURITY.md)

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-141416?style=flat-square&logo=python&logoColor=F3D66B)
![FastAPI](https://img.shields.io/badge/FastAPI-Edge%20Gateway-141416?style=flat-square&logo=fastapi&logoColor=C3D28E)
![Next.js 14](https://img.shields.io/badge/Next.js-14.2-141416?style=flat-square&logo=nextdotjs&logoColor=FAF7F2)
![Supabase](https://img.shields.io/badge/Supabase-37%20RLS%20Migrations-141416?style=flat-square&logo=supabase&logoColor=C3D28E)
![ONNX Runtime](https://img.shields.io/badge/ONNX-YuNet%20%2B%20SFace%20%2B%20MiniFASNet-141416?style=flat-square)
![MCP](https://img.shields.io/badge/MCP-78%20Tools-141416?style=flat-square)
![Tests](https://img.shields.io/badge/pytest-58%20test%20files-141416?style=flat-square)

---

## System at a Glance

> Student names, emails, and dashboard KPI figures in portal screenshots use anonymized 64-student Section 5A demo data (58/64 present, 92.3% cohort average). Mobile captures are taken directly from the live PWA at `390x844`. No real classmate records or biometric photos are published in this repository.

### 1. Faculty Dashboard & Live Classroom Control

![Faculty dashboard with live session chips, KPI cards, Google Workspace status, and room schedule](docs/assets/02-faculty-dashboard.png)

### 2. AI Agent, MCP Tools & Google Workspace Integrations

![Attendance Intelligence responding with exact VTU recovery math after running 2 MCP tools](docs/assets/06-ai-agent-tools.png)

### 3. Mobile Web App & PWA (390x844)

<p align="center">
  <img src="docs/assets/mobile-01-landing.png" width="31%" alt="Mobile landing page hero" />
  <img src="docs/assets/mobile-02-calculator.png" width="31%" alt="Mobile attendance checker and faculty overview" />
  <img src="docs/assets/mobile-03-login.png" width="31%" alt="Mobile Google OAuth and Admin login portal" />
</p>

### Connected Integrations

| Layer | Technology | What it does |
| --- | --- | --- |
| **AI Agent & Tooling** | MCP Server (`78` `@mcp.tool` handlers) + `6` `SKILL.md` playbooks | Queries live attendance, reconciles timetables, computes 85% recovery math, generates PDF/XLSX reports, and monitors kiosk health |
| **Google Workspace** | Gmail, Sheets, Docs, Slides, Drive, Calendar OAuth | Reads student leave/medical emails, drafts replies as `PENDING_APPROVAL` until faculty approves, and exports formatted registers |
| **Local Computer Vision** | ONNX Runtime (`YuNet` + dual-scale `MiniFASNet` + `SFace`) | On-device face detection, anti-spoofing, and 128-D cosine matching with ZXing ID-card barcode fallback |
| **Offline Sync & Crypto** | SQLite WAL + `HKDF-SHA256` + `AES-256-GCM` + DPAPI + `HMAC-SHA256` | Queues attendance offline, encrypts templates at rest, blocks biometric egress, and signs events to the cloud |
| **Cloud Data & Auth** | Supabase PostgreSQL (`37` RLS migrations) + `2` Edge Functions | Multi-role access (Student, Faculty, Admin), Google OAuth with admin-link blocking, and Realtime updates |
| **Web & Mobile Frontend** | Next.js 14.2 App Router + Tailwind CSS + PWA | Responsive portals across desktop and phone (`390x844`) deployed on Vercel |

---

## Why I Built This

Most college mini-projects wire a webcam to a cloud API, store raw student photos in a bucket, and call it done. That breaks down in a real classroom for three reasons:

1. Campus Wi-Fi drops mid-lecture, so attendance writes cannot depend on a live internet connection.
2. Sending student faces or raw embeddings to third-party servers creates unnecessary privacy risk.
3. Marking attendance is only half the workflow. Faculty still spend hours tracking 85% VTU exam eligibility, resolving disputes, scheduling extra/weekend labs, and mailing shortage notices.

Smart Attendance Ops separates **biometric execution on the edge** from **academic records in the cloud**, with an audited MCP tool layer sitting on top so faculty can query real database records and draft notices without giving an LLM unchecked write access.

---

## More Screens

![Landing page hero showing the Smart Attendance warm editorial layout](docs/assets/01-landing-hero.png)

| Admin Biometric Enrollment | VTU 85% Compliance & Disputes |
| --- | --- |
| ![Admin biometric face enrollment modal with identity lookup](docs/assets/03-biometric-enrollment.png) | ![VTU 85% attendance eligibility rules and correction proposal queue](docs/assets/04-vtu-compliance.png) |

| Extra & Weekend Class Scheduler | Session History & CSV Export |
| --- | --- |
| ![Modal to schedule extra or weekend classes and lock the live kiosk](docs/assets/07-session-setup.png) | ![Class attendance sheet with conducted sessions dropdown and CSV export](docs/assets/05-session-history.png) |

---

## System Architecture

### Edge-to-Cloud Topology

Raw frames and 128-D face templates never leave the local edge workstation. Only minimal, HMAC-signed attendance events cross into Supabase.

```mermaid
flowchart LR
    Cam["Classroom Camera / Barcode"] --> Edge["FastAPI Edge Gateway (:8000)"]
    subgraph Local ["Local Edge Workstation (Offline-Capable)"]
        Edge --> PAD["YuNet + MiniFASNet PAD + SFace"]
        PAD --> Enc["AES-256-GCM + Windows DPAPI Store"]
        Edge --> WAL["SQLite WAL Outbox (data/edge_outbox.db)"]
        WAL --> Firewall["Cloud Privacy Firewall"]
        Edge --> MCP["MCP Server (78 Tools)"]
    end
    Firewall -->|"HMAC-SHA256 signed event"| Receiver["Supabase Edge: edge-attendance-receiver"]
    Receiver --> PG["PostgreSQL + 37 RLS Migrations"]
    PG --> Web["Next.js 14 Portals (Student / Faculty / Admin)"]
    MCP -->|"Scoped read & draft-only actions"| Web
```

### 4-Stage Biometric Verification Pipeline

```mermaid
flowchart TD
    Frame["Incoming Video Frame"] --> Detect["1. YuNet Face Detection + 5 Landmarks (227 KB ONNX)"]
    Detect --> Quality["2. Quality Gate (blur Laplacian >= 30.0, conf >= 0.55)"]
    Quality --> Spoof["3. Dual-Scale MiniFASNet PAD (V2 + V1SE)"]
    Spoof -->|"Replay/Attack score >= 0.42 on ANY scale"| RejectSpoof["REJECT: Spoof Detected"]
    Spoof -->|"Liveness >= 0.62"| Embed["4. SFace 128-D Embedding + Cosine Match"]
    Embed -->|"top1 < 0.58"| Unknown["UNKNOWN"]
    Embed -->|"top1 - top2 < 0.12"| Ambiguous["AMBIGUOUS (Hold for review)"]
    Embed -->|"top1 >= 0.58 and margin >= 0.12"| Matched["MATCHED -> Write SQLite WAL"]
```

### Offline Sync & Integrity Sequence

```mermaid
sequenceDiagram
    participant K as Kiosk Engine
    participant DB as Local SQLite (WAL)
    participant W as Outbox Sync Worker
    participant EF as edge-attendance-receiver
    participant PG as Supabase PostgreSQL

    K->>DB: Persist attendance event (is_synced = 0)
    Note over DB: Survives Wi-Fi outage or process restart
    W->>DB: Poll unsynced batch (default 50 rows)
    W->>W: Run BiometricPrivacyViolationError key check
    W->>W: Sign payload with HMAC-SHA256 (DPAPI-protected secret)
    W->>EF: POST signed event + X-Device-UUID + timestamp
    EF->>EF: Verify HMAC signature in constant time
    EF->>PG: Idempotent upsert into attendance ledger
    PG-->>EF: 200 OK
    EF-->>W: Acknowledge event IDs
    W->>DB: Mark is_synced = 1
```

---

## Technical Decisions and Trade-offs

| Decision | What the code does | Why |
| --- | --- | --- |
| **128-D embeddings, not SHA-256 hashes** | `app/services/face_recognition.py` extracts `float32[128]` SFace vectors and scores with cosine similarity (`SIMILARITY_THRESHOLD = 0.58`, `separation_margin = 0.12`). | A cryptographic hash changes completely with one shifted pixel, so it cannot match two live photos of the same face. Cosine similarity + a margin guard handles lighting variation while rejecting near-ties between lookalikes. |
| **Any-scale spoof veto** | `app/services/presentation_attack_detector.py` runs `MiniFASNetV2` (2.7x crop) and `MiniFASNetV1SE` (4.0x crop). `attack_threshold = 0.42`, `liveness_threshold = 0.62`. | Averaging scores lets a phone bezel or screen glare hide inside one crop. If either scale flags an attack at `>= 0.42`, the whole frame fails. |
| **Encrypted local gallery, RAM-only decrypt** | `app/core/security/__init__.py` encrypts templates with `AES-256-GCM` using `HKDF-SHA256`-derived keys; `app/core/dpapi.py` wraps the master secret with Windows DPAPI. | Raw crops are discarded after embedding extraction. Decrypted vectors exist in process memory only during matching. |
| **Hard cloud egress firewall** | `app/services/cloud_sync_client.py` raises `BiometricPrivacyViolationError` before any network call if payload keys contain frames, crops, or raw embeddings. | Privacy policy is enforced in code with unit tests, not just written in documentation. |
| **Draft-then-approve agent actions** | `app/services/hermes/google/gmail_notifier.py` inserts drafts into SQLite as `PENDING_APPROVAL` and only sends after explicit faculty confirmation. | LLMs should compute attendance math and prepare emails, never blast unreviewed notices to students automatically. |
| **Real RBAC + OAuth guardrails** | 37 migrations in `supabase/migrations/` enforce Row Level Security; `web/src/lib/auth-context.tsx` and `app/core/admin_auth.py` explicitly block Google OAuth from linking to `ADMIN` or `SYSTEM`. | Students and faculty sign in smoothly with Google while privileged admin access remains isolated behind password auth and server-side JWT role checks. |

---

## Code Snapshots

<p align="center">
  <img src="docs/assets/code-sface-matching.png" width="49%" alt="SFace 128-D embedding extraction and cosine margin matching" />
  <img src="docs/assets/code-anti-spoof.png" width="49%" alt="Dual-scale MiniFASNet presentation attack detection" />
</p>
<p align="center">
  <img src="docs/assets/code-dpapi-aes-gcm.png" width="49%" alt="HKDF, AES-256-GCM, and Windows DPAPI encryption" />
  <img src="docs/assets/code-privacy-firewall.png" width="49%" alt="BiometricPrivacyViolationError cloud egress firewall" />
</p>

---

## Local Vision Models

All weights are open-source and checked into `models/` with checksums and license notes in [`models/LICENSES.md`](models/LICENSES.md).

| File | Role | Size | License |
| --- | --- | --- | --- |
| `face_detection_yunet_2023mar.onnx` | Face detection and 5-point landmark alignment | 227.1 KB | MIT |
| `2.7_80x80_MiniFASNetV2.onnx` | Close-crop presentation attack detection | 1.66 MB | Apache 2.0 |
| `4_0_0_80x80_MiniFASNetV1SE.onnx` | Wide-crop presentation attack detection | 1.66 MB | Apache 2.0 |
| `face_recognition_sface_2021dec.onnx` | 128-D face feature extraction | 36.90 MB | Apache 2.0 |

Multi-pose enrollment guides used during onboarding live in [`docs/assets/enrollment-pose-guide-male.jpg`](docs/assets/enrollment-pose-guide-male.jpg) and [`docs/assets/enrollment-pose-guide-female.jpg`](docs/assets/enrollment-pose-guide-female.jpg).

---

## Key Capabilities

- **Biometric & barcode kiosk (`app/static/kiosk/`, `scripts/runtime/`):** Single-face enrollment and verification with YuNet + MiniFASNet + SFace, plus ZXing ID-card barcode fallback (`barcode_reader.py`).
- **Role-based web portals (`web/`):**
  - Student portal: personal timetable, live upcoming vs conducted class status, subject percentages, 85% VTU shortage calculator, and dispute submission with attachments.
  - Faculty portal: live period view, full session history across conducted lectures, extra/weekend class scheduler with kiosk lock, override approvals, and CSV export.
  - Admin portal: student/faculty/subject registries, multi-pose face enrollment workflow, device health monitoring, and integration status.
- **VTU 85% math engine (`app/services/vtu_attendance_math.py`, `web/src/lib/schedule-utils.ts`):** Splits students into Eligible (`>= 85%`), Condonation (`75% - 84.9%`), and Shortage (`< 75%`), and computes exact consecutive classes needed to recover.
- **MCP academic agent (`app/services/hermes/`, `agent-skills/`):** 78 `@mcp.tool` handlers covering attendance queries, timetable reconciliation, shortage analysis, spreadsheet/PDF generation, Google Workspace integration, and kiosk watchdog alerts, paired with 6 `SKILL.md` operational specs (`academic-shortage-advisor`, `attendance-exception-reviewer`, `attendance-investigator`, `classroom-session-analyst`, `daily-academic-digest`, `faculty-action-assistant`).
- **Cloud platform (`supabase/`):** 37 PostgreSQL RLS migrations and 2 Deno Edge Functions (`edge-attendance-receiver`, `identity-admin`).

---

## Repository Layout

```text
.
├── app/                     # FastAPI gateway, CV pipeline, crypto/DPAPI, outbox, MCP server
│   ├── api/                 # auth, biometrics, hermes, kiosk, outbox routers
│   ├── core/                # config, logging, admin_auth, dpapi, security (HKDF/AES-GCM)
│   ├── db/                  # SQLite WAL outbox and local persistence
│   └── services/            # face_recognition, PAD, barcode, sync worker, hermes/ (78 MCP tools)
├── web/                     # Next.js 14 App Router portals (Student / Faculty / Admin)
│   └── src/                 # routes, UI components, schedule-utils, Supabase client
├── supabase/                # 37 PostgreSQL RLS migrations + 2 Edge Functions
├── agent-skills/            # 6 academic operations SKILL.md playbooks
├── models/                  # Local ONNX vision models + LICENSES.md
├── scripts/
│   ├── runtime/             # Kiosk runner, camera/barcode probes, enrollment CLI, bridge
│   └── data/                # Import, seeding, password setup, and report scripts
├── data/
│   ├── fixtures/            # Synthetic historical attendance fixtures
│   └── seeds/               # Anonymized Section 5A seed and timetable JSON
├── docs/                    # Architecture specs, audits, assets/, and 27 phase reports
├── tests/                   # 58 pytest suites covering CV, crypto, sync, MCP, and security
└── archive/                 # Earlier iPhone 7 TouchID / Secure Enclave PoC
```

---

## Quickstart

### Prerequisites

- Python `3.11` or `3.12` with [`uv`](https://docs.astral.sh/uv/)
- Node.js `20+` and `npm`
- Optional: a Supabase project if running cloud sync and auth locally
- Optional: a webcam (the backend tests run without hardware)

### 1. Configure Environment

```bash
cp .env.example .env
cp web/.env.local.example web/.env.local
```

Set at minimum:
- `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- `SERVER_HMAC_MASTER_KEY` (random 32-byte hex string)
- `EDGE_DEVICE_SECRET` (matching the secret provisioned in Supabase Vault for `edge-attendance-receiver`)

Optional agent and E2E vars are documented in `.env.example`.

### 2. Backend & Edge Gateway

```bash
uv sync --all-groups
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 3. Web Portal

```bash
cd web
npm install
npm run dev
```

Open `http://localhost:3000`.

### 4. Supabase Schema (Optional)

```bash
supabase db push
supabase functions deploy edge-attendance-receiver
supabase functions deploy identity-admin
```

### 5. Run Verification Suite

```bash
# Python lint and unit tests (no live server required)
uv run ruff check app tests
uv run pytest tests/test_attendance_recorder.py tests/test_cloud_sync_client.py tests/test_presentation_attack_detection.py tests/test_vtu_attendance_math.py -q

# Web typecheck, unit tests, and production build
cd web
npx tsc --noEmit
npx tsx --test src/lib/schedule-utils.test.ts
npm run build
```

---

## Known Limitations & Next Steps

- **Single-face kiosk mode:** The current kiosk verifies one student at a time to keep liveness checks deterministic and avoid multi-person spoofing ambiguity. A separate multi-face batch capture mode is designed but not enabled on the default door-kiosk path.
- **Platform-specific keystore:** Local secret wrapping currently uses Windows DPAPI (`app/core/dpapi.py`). Deploying onto Linux / Raspberry Pi edge nodes will swap in `libsecret` / TPM-backed storage behind the same interface.
- **Camera hardware:** Laptop webcams are useful for prototypes; fixed classroom deployment targets a dedicated wall-mounted Raspberry Pi + wide-angle camera unit synced over the same HMAC outbox protocol.
- **Class-swap detection:** Subject reassignment during a lecture currently runs through the Faculty modal; automated faculty-change observation using periodic vision checks is planned as a future extension.

---

## Contributing & License

See [CONTRIBUTING.md](CONTRIBUTING.md) for PR guidelines and [SECURITY.md](SECURITY.md) to report vulnerabilities. Released under the [MIT License](LICENSE).

Built by [Gowrav M](https://github.com/Gowrav-M) · Dept. of CSE (AI & ML), MIT Thandavapura.
