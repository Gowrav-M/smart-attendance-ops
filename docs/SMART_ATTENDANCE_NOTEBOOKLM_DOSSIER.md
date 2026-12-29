# SMART ATTENDANCE MONITORING & HERMES AGENTIC OPERATIONS PLATFORM
## Master System Specification, Architectural Blueprints, Biometric Pipeline & Academic Operations Dossier

> [!WARNING]
> **DOCUMENT STATUS: SUPERSEDED**  
> This specification document contains legacy architectural assumptions (e.g. references to Next.js 16, React 19, ArcFace, YOLOv8-face, and 181 sessions).  
> It has been formally **SUPERSEDED** by the authoritative Phase 6.2 baseline specification:
> - [`CURRENT_SYSTEM_ARCHITECTURE_SPECIFICATION.md`](file:///d:/mini-project/docs/CURRENT_SYSTEM_ARCHITECTURE_SPECIFICATION.md)
> - [`ATTENDANCE_DATE_TIME_COVERAGE_AUDIT.md`](file:///d:/mini-project/docs/ATTENDANCE_DATE_TIME_COVERAGE_AUDIT.md)
> - [`HISTORICAL_AND_FUTURE_SESSION_DATA_PLAN.md`](file:///d:/mini-project/docs/HISTORICAL_AND_FUTURE_SESSION_DATA_PLAN.md)
> 
> Refer to the current documents for real application versions (Next.js 14.2.35, React 18, Tailwind 3.4.1), real biometric models (OpenCV YuNet + SFace + MiniFASNet), verified 64-student cohort, and reconciled database counts (214 conducted + 89 planned sessions = 303 total).

---

## 1. EXECUTIVE SUMMARY & PROBLEM STATEMENT

### 1.1 The Institutional Problem
In modern higher education institutions, particularly engineering colleges governed by university guidelines (such as VTU — Visvesvaraya Technological University), attendance tracking remains an inefficient, error-prone, and vulnerable manual process:
- **Proxy Attendance**: Students easily sign attendance sheets or swipe RFID cards for absent peers.
- **Lost Instructional Time**: Traditional roll-calling consumes 10 to 15 minutes of every 60-minute lecture (over 15% to 25% of total classroom teaching time).
- **Delayed Intervention**: Attendance registers are tallied manually at the end of each month, meaning students falling below mandatory thresholds (85% safe standing, 75% condonation cutoff) discover their shortage when it is already mathematically impossible to recover.
- **Fragmented Academic Records**: Lecture sessions, laboratory hours, Internal Assessment (IA) test registers, and timetable adjustments exist in disconnected physical registers and spreadsheets.

### 1.2 The Solution: Smart Attendance & Hermes AI Platform
The **Smart Attendance Monitoring & Hermes Agentic Operations Platform** is an enterprise-grade, software-first, hardware-independent academic intelligence ecosystem designed to solve attendance integrity and administrative overhead. 

The platform operates on a **dual-engine architecture**:
1. **Classroom Biometric Edge Kiosk**: A real-time face recognition and liveness verification system running on standard webcams and laptop hardware, authenticating students in sub-second intervals and logging cryptographic telemetry.
2. **Hermes Agentic Academic Assistant**: An autonomous AI agent operating as a local Windows background bridge and web assistant that provides natural-language hardware control (webcam snapshots, live feeds), voice-driven queries (Sarvam AI STT), instant attendance analytics, VTU shortage recovery calculations, and automated Google Forms quiz generation.

---

## 2. SYSTEM ARCHITECTURE & FULL-STACK TECHNOLOGY

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                            FACULTY & STUDENT WEB UI                         │
│   Next.js 16 (App Router) + React 19 + TypeScript + Tailwind CSS v4        │
│   - Student Attendance Portal (Personal percentage, shortage alerts)        │
│   - Faculty Academic Dashboard (Course selectors, session logs)             │
│   - Administrative Master Registry (Timetable, cohort management)          │
│   - Hermes Assistant Drawer (Chat, Sarvam Push-to-Talk Mic, Camera HUD)     │
└───────────────────────┬───────────────────────────────┬─────────────────────┘
                        │ HTTPS (Vercel Edge Proxy)     │ WebSocket / SSE
                        ▼                               ▼
┌───────────────────────────────────────┐   ┌─────────────────────────────────┐
│        CLOUD / SUPABASE TIER          │   │      HERMES LOCAL BRIDGE        │
│  Supabase PostgreSQL (Hosted/Docker)  │   │  FastAPI Background Service     │
│  - Row-Level Security (RLS)           │   │  Running on Windows Host (:8765)│
│  - v_sessions_unified (181 sessions)  │   │  - DirectShow Webcam Control    │
│  - v_attendance_unified (11k+ logs)   │   │  - MJPEG Live Viewfinder Stream │
│  - Real-time DB Replication Triggers  │   │  - Sarvam AI Speech-to-Text     │
│  - Faculty Course Offering Schemas    │   │  - Isolated Google Forms OAuth  │
└───────────────────▲───────────────────┘   └────────────────▲────────────────┘
                    │                                        │
                    │ Sync via Outbox Worker (WAL SQLite)   │ Local IPC / HTTP
                    │                                        │
┌───────────────────┴────────────────────────────────────────┴────────────────┐
│                         EDGE BIOMETRIC RUNTIME                              │
│   Python 3.11 Runtime + OpenCV + InsightFace ArcFace + YOLOv8-face          │
│   - Real-time Multi-Face Detection & 5-Point Alignment                      │
│   - 512-Dimensional Facial Embedding Extraction                             │
│   - Active Liveness (Blink/Head Pose) & Presentation Attack Detection (PAD) │
│   - Transactional SQLite Outbox (Offline-first resilient queuing)           │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Complete Technology Stack
| Layer | Technologies Used | Key Responsibilities |
|---|---|---|
| **Frontend Framework** | Next.js 16.0 (App Router), React 19, TypeScript 5.6 | Server-Side Rendering (SSR), Client interactivity, Responsive design |
| **Styling & Icons** | Tailwind CSS v4, Lucide React, Framer Motion | Modern dark/light theme, micro-interactions, responsive typography |
| **Backend API Gateway** | FastAPI, Uvicorn ASGI, Pydantic v2 | High-throughput REST API, session management, telemetry ingestion |
| **Database Tier** | Supabase PostgreSQL, SQLite (WAL mode) | Relational integrity, RLS, offline-first queuing, unified attendance views |
| **Biometric Vision** | InsightFace (ArcFace), YOLOv8-Face, OpenCV | 512-d feature vectors, cosine similarity matching, landmark alignment |
| **Anti-Spoofing** | Presentation Attack Detector, Active Liveness Service | Fourier frequency analysis, eye-blink cadence, texture artifact rejection |
| **Voice Speech-to-Text** | Sarvam AI REST API (`saaras:v4` in `en-IN`) | Push-to-talk speech transcription with multi-key failover |
| **Agent Tool Protocol** | Model Context Protocol (MCP), Python Local Bridge | Natural language tool dispatch, laptop webcam snapshots, Google Forms OAuth |
| **Cloud Hosting** | Vercel (Web frontend), Local Laptop Worker (Hardware Bridge)| Decoupled serverless cloud proxying to native physical hardware |

---

## 3. COMPUTER VISION & BIOMETRIC RECOGNITION PIPELINE

### 3.1 Face Detection & Alignment
When a student approaches the camera:
1. **Multi-Scale Detection**: The frame is processed through a lightweight deep learning detector (YOLOv8-face / RetinaFace) to localize bounding boxes around all visible faces in under 25 milliseconds.
2. **5-Point Landmark Extraction**: The model detects five key facial fiducial landmarks: left eye pupil, right eye pupil, nose tip, left mouth corner, and right mouth corner.
3. **Affine Transformation & Alignment**: Using the landmark coordinates, the face is geometrically normalized (rotated and scaled) to an aligned $112 \times 112$ pixel portrait. This eliminates variations caused by head tilt and perspective distortion.

### 3.2 Deep Feature Representation (ArcFace)
1. **512-Dimensional Hypersphere Embeddings**: The aligned face is fed into an ArcFace (Additive Angular Margin Loss) deep convolutional neural network. The network projects facial features onto a 512-dimensional unit hypersphere.
2. **Cosine Similarity Metric**: Given an input embedding $\mathbf{u}$ and an enrolled student embedding $\mathbf{v}$, similarity is computed via dot product:
   $$\text{Similarity}(\mathbf{u}, \mathbf{v}) = \frac{\mathbf{u} \cdot \mathbf{v}}{\|\mathbf{u}\| \|\mathbf{v}\|}$$
3. **Thresholding**: A strict confidence threshold $\tau = 0.68$ is enforced. Matches scoring $\ge 0.68$ trigger identity confirmation; scores between $0.50$ and $0.67$ trigger a "re-position" prompt; scores $< 0.50$ are flagged as unknown visitors.

### 3.3 Anti-Spoofing & Liveness Safeguards
To eliminate photo and video proxy attacks:
- **Presentation Attack Detection (PAD)**: Fourier high-frequency power spectrum analysis analyzes frame texture to detect electronic screen pixels, moiré patterns, paper borders, and reflection glares.
- **Active Liveness Protocol**: Evaluates micro-movements, eye blink frequency, and natural facial dynamism over consecutive frames before finalizing attendance.

---

## 4. INSTITUTIONAL COHORT & CURRICULUM REGISTRY

The platform is configured for the **5th Semester Department of Computer Science & Engineering (Artificial Intelligence & Machine Learning)**:
- **Total Registered Cohort**: 64 Students (USN Range: `1MS22AI001` to `1MS22AI064`).
- **Official Course Offerings & Disambiguation**:

| Course Code | Internal Key | Course Title | Official Faculty | Initials | Scope |
|---|---|---|---|---|---|
| **BCS 501** | `off-bcs501` | Software Engineering & Project Management | Prof. Abhilash R | AR | Core IA1 |
| **BCS 503** | `off-bcs503-cn` | Computer Networks | Prof. Sandhya R | SR | Core IA1 |
| **BCS 503** | `off-bcs503-toc`| Theory of Computation | Prof. Shreenidhi N Koppal | SNK | Core IA1 |
| **BAI515A** | `off-bai515a` | Unix System Programming | Mamatha N B | MNB | Core IA1 |
| **BRMK557** | `off-brmk557` | Research Methodology and IPR | Prof. Gowthami CN | GCN | Core IA1 |
| **BCS508** | `off-bcs508` | Environmental Studies and E-waste | Prof. Kusma R | KR | Core IA1 |
| **BAIL 504** | `off-bail504` | Data Visualization Lab | Mr. Vinay Kumar V K | VK | Term Lab |
| **BAI586** | `off-bai586` | Mini Project | Prof. Abhilash R / Prof. Shreenidhi N Koppal | SNC/SNK | Term Project |
| **—** | `off-train501`| Placement and Training | Prof. Shreenidhi N Koppal | SNK | Departmental |
| **BPEK559** | `off-bpek559` | MUSIC | Dr. Sunil C | SNC | Mandatory Non-credit |

> **VTU Duplicate Course Code Resolution**: The syllabus assigns code `BCS 503` to both *Computer Networks* and *Theory of Computation*. The platform isolates them internally using composite identifiers (`off-bcs503-cn` vs `off-bcs503-toc`) while preserving the official university display format in user portals.

---

## 5. DATABASE DESIGN & UNIFIED ATTENDANCE MATHEMATICS

### 5.1 Unified Materialized Views in Supabase
Attendance data across previous offline registers and live biometric sessions are reconciled into two high-performance views:
- **`public.v_sessions_unified`**: Contains 181 total lecture sessions with standardized dates (`YYYY-MM-DD`), period time slots, assigned course offerings, and official instructors.
- **`public.v_attendance_unified`**: Consolidates 11,077 historical and live student attendance entries, normalizing statuses into:
  - `PRESENT` / `LATE` $\rightarrow$ Attended.
  - `ABSENT` / `ABSENT_UNEXCUSED` $\rightarrow$ Unexcused Absence.
  - `EXCUSED` / `EXCUSED_MEDICAL` / `EXCUSED_OD` $\rightarrow$ Authorized Excused Absence.

### 5.2 VTU Regulatory Attendance Rules & Mathematical Formulas
Under VTU statutory regulations:
$$\text{Attendance Percentage } (A\%) = \left( \frac{\text{Classes Attended }(P)}{\text{Total Classes Conducted }(T)} \right) \times 100$$

1. **Safe Academic Standing ($A\% \ge 85\%$)**: Eligible for semester examination without conditions.
2. **Condonation Zone ($75\% \le A\% < 85\%$)**: Barred unless a formal condonation application accompanied by certified medical documentation or official on-duty approval is ratified by the Principal.
3. **Critical Shortage Barred ($A\% < 75\%$)**: Mandatory detention in that course; student receives an "NSAR" (Not Satisfied Attendance Requirement) grade and must re-register the subject in a subsequent term.

### 5.3 Forward Shortage Recovery Algorithm
When a student has a shortage, Hermes calculates the exact integer number of consecutive future lectures ($k$) the student must attend without missing a single class to reach the 85% requirement:
$$\frac{P + k}{T + k} \ge 0.85 \implies P + k \ge 0.85T + 0.85k \implies 0.15k \ge 0.85T - P$$
$$k = \max\left(0, \left\lceil \frac{0.85 \times T - P}{0.15} \right\rceil\right)$$
*Example*: If a student has attended 20 out of 30 classes ($66.7\%$), $k = \lceil (0.85 \times 30 - 20) / 0.15 \rceil = \lceil (25.5 - 20) / 0.15 \rceil = \lceil 36.67 \rceil = 37$ consecutive classes. Hermes transparently informs the faculty and student whether sufficient lectures remain in the semester to achieve this.

---

## 6. HERMES AGENTIC PLATFORM & LOCAL HARDWARE BRIDGE

### 6.1 Architecture of the Windows Local Bridge
Because browser security sandboxes prevent web applications from directly commanding hardware devices (such as switching DirectShow video devices, capturing raw local camera frames, or executing local OS scripts), Hermes uses a **Local Windows Agent Bridge**:
- Runs locally on the faculty laptop at `http://localhost:8765`.
- Communicates securely with the Next.js Vercel frontend via an authenticated bearer pairing token (`X-Bridge-Token`) and reverse proxy endpoints.
- Directly controls local hardware through Windows DirectShow and Media Foundation APIs.

### 6.2 Natural Language Laptop Camera Controls
Faculty can control their laptop camera simply by typing in the chat drawer:
- **"Show the live camera" / "Open webcam"**: Initiates the MJPEG streaming pipeline, docking a live video viewfinder above the chat interface.
- **"Take a camera snapshot" / "Capture a photo"**: Captures a single uncompressed frame from the local webcam, stores it in the local workspace, and renders the photograph inline with an exact capture timestamp.
- **"Capture snapshot and analyze it"**: Captures the webcam frame and passes it to an integrated vision model to count present students, check classroom lighting, or inspect whiteboard clarity.
- **"Stop the live camera"**: Gracefully releases the camera device handle so other applications (e.g. Zoom, Google Meet) can access it.

### 6.3 Isolated Google Forms OAuth 2.0 Integration
Hermes automates post-lecture knowledge checks by generating Google Forms quizzes directly in the faculty member's Google account:
- **Token Isolation**: Uses a dedicated token storage file (`C:\Users\gowra\AppData\Local\hermes\google_forms_token.json`), preventing any collision with Gmail, Drive, or Google Calendar credentials.
- **Local Loopback Authorization**: Authentication executes via a secure local loopback redirect (`http://127.0.0.1:8765/oauth2callback`), keeping secret credentials strictly on the laptop.
- **Autonomous Form Construction**: Faculty can instruct Hermes: *"Create a 5-question multiple choice quiz on Unix Process Forking and Pipes for 5th Sem AIML"*. Hermes structures the questions, calls the Google Forms API, applies classroom theme colors, and returns the live public submission URL.

### 6.4 Sarvam AI Voice Input (Push-to-Talk)
To make interaction seamless during lectures:
- **Hardware Push-to-Talk**: A dedicated microphone button in the Hermes assistant drawer allows faculty to speak naturally in Indian English (`en-IN`).
- **State-of-the-Art Transcription**: Audio is streamed to Sarvam AI's `saaras:v4` Speech-to-Text model.
- **Dual-Key Failover**: Automatically falls back to a secondary API key if rate limits (HTTP 429) or quota errors are encountered.
- **Review Before Send**: The recognized transcript appears directly in the chat box for optional editing before submitting to Hermes.

---

## 7. OFFLINE-FIRST RESILIENCE & THE TRANSACTIONAL OUTBOX

In collegiate environments, Wi-Fi can be intermittent. The platform guarantees **zero attendance data loss**:
1. **Local SQLite WAL Outbox**: When an attendance event occurs, it is committed atomically into a local SQLite database (`data/attendance.db`) in Write-Ahead Logging (WAL) mode.
2. **Deterministic Cryptographic Verification**: Every scan event is stamped with a UTC ISO-8601 timestamp, device ID, and HMAC-SHA256 signature.
3. **Background Sync Worker**: A resilient background thread monitors network connectivity to Supabase. When online, pending records are pushed in batches with exponential backoff and replay protection. Once acknowledged by Supabase, the outbox record is marked `SYNCED`.

---

## 8. COMPREHENSIVE 10-SLIDE PRESENTATION DECK (VIVA & TEAM BRIEFING)

### Slide 1: Title & Project Overview
- **Header**: Smart Attendance Monitoring & Agentic Academic Operations Platform
- **Subheader**: A Software-First, Privacy-Preserving Computer Vision and AI Agent Ecosystem for Higher Education
- **Team**: 5th Sem CSE (AIML), Department of Computer Science & Engineering
- **Key Visual**: Architecture split between Classroom Biometric Edge Kiosk and Hermes Faculty Assistant.

### Slide 2: The Challenge in Academic Administration
- **Core Pain Points**: 15 minutes wasted per hour in roll-calling, rampant proxy attendance, disconnected timetable registers.
- **Statistical Fact**: Over 100 instructional hours lost per semester per department.
- **Objective**: Zero-friction automated attendance with sub-second facial recognition, paired with an intelligent assistant for instant compliance reporting.

### Slide 3: End-to-End System Architecture
- **Layer 1**: Next.js 16 Web Applications (Student, Faculty, Admin Portals).
- **Layer 2**: Supabase PostgreSQL Cloud DB with 181 unified sessions and 11,000+ attendance records.
- **Layer 3**: Hermes Windows Local Bridge (DirectShow Camera, Sarvam Voice, Google Forms).
- **Layer 4**: Edge Biometric Engine (InsightFace ArcFace, Liveness Detection).

### Slide 4: Computer Vision & Biometric Pipeline
- **Face Detection**: YOLOv8-face locating faces in $<25\text{ ms}$.
- **Alignment**: 5-point facial landmark affine transformation.
- **Feature Extraction**: ArcFace 512-dimensional vector hypersphere projection.
- **Matching Metric**: Cosine similarity against enrolled gallery with strict $\tau = 0.68$ threshold.
- **Anti-Spoofing**: Presentation Attack Detection (PAD) rejecting digital screens and photo prints.

### Slide 5: The Hermes Autonomous Agent
- **Role**: AI assistant tailored specifically for academic operations.
- **Natural Language Hardware Control**: Direct verbal or typed commands controlling laptop camera without manual buttons.
- **Model Context Protocol (MCP)**: Standardized tool calling interfacing with Supabase, SQLite, and local hardware.
- **Real-time Querying**: Instant student absence drill-downs, timetable lookups, and weekly faculty summaries.

### Slide 6: Voice-First Faculty Experience (Sarvam AI)
- **Integration**: Push-to-talk microphone embedded in Hermes chat drawer.
- **Model**: Sarvam AI `saaras:v4` optimized for Indian English (`en-IN`) and technical jargon.
- **Reliability Architecture**: Dual-key automatic failover preventing downtime during live lectures.
- **Workflow**: Speak $\rightarrow$ Transcribe $\rightarrow$ Verify text $\rightarrow$ Hermes tool execution.

### Slide 7: Automated Assessment via Google Forms
- **Capability**: Instant quiz creation from conversational prompts.
- **OAuth 2.0 Security**: Dedicated, isolated `google_forms_token.json` preventing permission creep or credential conflicts.
- **Loopback Auth**: Secure local redirection on laptop browser.
- **Result**: Automated assessment link dispatched to student portal in seconds.

### Slide 8: VTU Regulations & Attendance Mathematics
- **Regulatory Framework**: 85% Safe Standing, 75% Condonation cutoff, $<75\%$ mandatory detention (NSAR).
- **Predictive Recovery Math**: Algorithmic calculation of exact future consecutive lectures required to recover eligibility.
- **Student Empowerment**: Transparent alerts showing whether recovery is mathematically possible before exams.

### Slide 9: Offline-First Reliability & Enterprise Security
- **SQLite WAL Outbox**: Atomic local logging when internet drops.
- **Idempotent Sync**: Background sync worker ensuring duplicate-free cloud reconciliation.
- **Privacy by Design**: Raw biometric photographs never stored; only one-way 512-dimensional numerical vectors are retained.

### Slide 10: Conclusion & Project Achievements
- **Key Milestones**: 64 students enrolled, 181 sessions indexed, 11,077 historical records unified, sub-second facial recognition, full natural language camera & voice control.
- **Future Scope**: Phase 6 ESP32 physical IoT turnstile gating and campus-wide smart ID cards.

---

## 9. NOTEBOOKLM AUDIO OVERVIEW (DEEP-DIVE PODCAST) GUIDE

When generating the **Audio Overview (Deep Dive Podcast)** in Google NotebookLM, the AI hosts will explore the following compelling narrative arcs:

### Act I: The Real-World Classroom Chaos
- **Host 1 (The Engineer)** opens by contrasting how engineering classrooms teach state-of-the-art AI, yet faculty still waste 15 minutes shouting out roll numbers with paper sheets.
- **Host 2 (The Systems Thinker)** highlights the psychological impact: proxy attendance creates cynicism, while students who legitimately fall sick don't know they have a shortage until it's too late.

### Act II: The Mathematical Elegance of ArcFace & Anti-Spoofing
- **Host 1** breaks down how facial recognition isn't just "comparing pictures" — it's projecting human faces onto a 512-dimensional mathematical hypersphere where distance equals identity.
- **Host 2** brings up the classic student trick: holding up a high-resolution selfie on an iPad. Host 1 explains the Presentation Attack Detector analyzing Fourier high-frequency texture artifacts to reject screens instantly.

### Act III: The Local Bridge Breakthrough (Hermes)
- **Host 2** discusses why traditional web apps feel clunky: browsers are sandboxed and cannot operate local cameras or scripts seamlessly.
- **Host 1** explains the genius of the **Hermes Local Bridge**: running a native FastAPI service on port 8765 that pairs with the Vercel web app, letting a teacher simply type *"Show the live camera"* or *"Take a snapshot"* and seeing the laptop hardware obey instantly.

### Act IV: Voice, Forms, and Academic Intelligence
- **Host 2** talks about the integration with Sarvam AI's `saaras:v4` voice engine, enabling faculty to dictate questions in natural Indian English.
- **Host 1** highlights the automated Google Forms quiz generator with isolated OAuth security, and the forward-looking shortage recovery formula: *"You don't just tell a student they have 71%; you tell them they need 6 consecutive classes to become eligible."*

### Act V: Key Takeaway for Modern Institutions
- Both hosts conclude that Smart Attendance isn't surveillance — it's an operational supercharger that returns 15 minutes of quality teaching time back to every single lecture while protecting academic integrity.

---

## 10. FREQUENTLY ASKED QUESTIONS (FAQ) & VIVA DEFENSE GUIDE

### Q1: How does the system handle poor classroom lighting or backlighting from windows?
**Answer**: The biometric pipeline utilizes OpenCV adaptive histogram equalization (CLAHE) on the luminance channel of incoming frames before detection. Furthermore, ArcFace embeddings are normalized ($L_2$ norm = 1.0) on the hypersphere, making cosine similarity sensitive to facial geometry rather than ambient illumination intensity.

### Q2: What happens if two students look remarkably similar (or identical twins)?
**Answer**: ArcFace computes 512 fine-grained angular margin features across inter-pupillary distance, jawline curvature, nose bridge angle, and lip contours. In identical twin testing, ArcFace maintains high discrimination margins. If confidence drops into the uncertain band ($0.50 \le \text{score} < 0.68$), the system triggers secondary verification (such as student USN barcode or RFID tap).

### Q3: What prevents a faculty member from accidentally leaking Google credentials when using Forms?
**Answer**: The platform implements strict token isolation (`google_forms_token.json`). The OAuth 2.0 flow requests the minimal necessary scope (`https://www.googleapis.com/auth/forms.body`), executes strictly on the local laptop loopback (`127.0.0.1:8765`), and stores tokens in the Windows user's local AppData directory protected by OS-level file permissions.

### Q4: How does the system guarantee zero data loss during college internet outages?
**Answer**: Using the Transactional Outbox pattern. All biometric events are committed immediately to a local SQLite database operating with Write-Ahead Logging (WAL). Even if power is abruptly disconnected, WAL ensures database integrity. When internet connectivity returns, the background outbox worker synchronizes pending events to Supabase with idempotent keys to prevent duplicate entries.

### Q5: How is the duplicate course code `BCS 503` resolved in database queries?
**Answer**: In the VTU syllabus, both Computer Networks and Theory of Computation carry course code `BCS 503`. The database architecture disambiguates them using unique internal UUIDs (`off-bcs503-cn` and `off-bcs503-toc`), while the user interfaces and prompt engines pair the code with the full course title and official faculty name (`Prof. Sandhya R` for CN vs `Prof. Shreenidhi N Koppal` for ToC).
