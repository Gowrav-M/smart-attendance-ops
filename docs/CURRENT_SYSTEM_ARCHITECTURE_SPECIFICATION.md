# SMART ATTENDANCE & ACADEMIC OPERATIONS INTELLIGENCE PLATFORM
## Authoritative Current System Architecture Specification (Phase 6.2 Baseline)

**Project:** Smart Attendance Monitoring & Academic Intelligence Platform  
**Target Environments:** Production Web (`smart-attendance-ops-one.vercel.app`), Local Edge Workstation, Supabase PostgreSQL, SQLite Engine  
**Current Academic System Date:** November 17, 2026 (Tuesday)  
**Timezone:** `Asia/Kolkata` (IST = UTC+05:30)  
**Document Status:** Current Authoritative Master Specification (Supersedes `SMART_ATTENDANCE_NOTEBOOKLM_DOSSIER.md`)

---

## 1. REAL SYSTEM STACK & ENVIRONMENT SPECIFICATION

| Component / Layer | Real Package / Engine Version | Configuration & Active File References |
| :--- | :--- | :--- |
| **Web Frontend Framework** | **Next.js 14.2.35** (App Router) | [`web/package.json`](file:///d:/mini-project/web/package.json), `web/src/app` |
| **UI Library & Runtime** | **React 18.x** (`^18`), **React DOM 18.x** | SSR + Server Components + Client Hydration |
| **Styling & Design System** | **Tailwind CSS 3.4.1** (`^3.4.1`) | [`web/tailwind.config.ts`](file:///d:/mini-project/web/tailwind.config.ts), warm frosted obsidian theme |
| **UI Component Primitives** | Radix UI + Lucide React (`^1.66.0`) | Accessible dialogs, tooltips, sheets, dropdowns |
| **Edge Python Runtime** | **Python 3.11.14** (Pinned via `uv`) | [`pyproject.toml`](file:///d:/mini-project/pyproject.toml), virtualenv at `d:\mini-project\.venv` |
| **Local Relational Database** | **SQLite 3 (WAL Mode)** | [`data/attendance.db`](file:///d:/mini-project/data/attendance.db) (Write-Ahead Logging enabled) |
| **Cloud PostgreSQL Database** | **Supabase PostgreSQL 15+** | Hosted cloud instance with PostgREST 12+ and Row Level Security |
| **Agent / MCP Protocol** | **Model Context Protocol (FastMCP)** | STDIO / JSON-RPC server at `app/services/hermes/mcp_server.py` |

---

## 2. ACTIVE EDGE BIOMETRIC PIPELINE & MODELS

The edge kiosk operates locally on the classroom laptop/workstation without sending raw video to external cloud providers:

| Task / Stage | Exact Active Model File | Parameter Size | Input Dimensions & Output Format | Architectural Role |
| :--- | :--- | :---: | :---: | :--- |
| **Face Detection** | `face_detection_yunet_2023mar.onnx` | 232 KB | Multi-scale dynamic input $\longrightarrow$ 15 values (bbox, 5 landmarks, score) | Real-time lightweight face localization at $\ge 24$ FPS |
| **Face Recognition** | `face_recognition_sface_2021dec.onnx` | 38.6 MB | $112 \times 112$ aligned crop $\longrightarrow$ **128-dimensional embedding vector** | Cosine similarity matching against enrolled student templates |
| **Liveness & PAD (V2)** | `2.7_80x80_MiniFASNetV2.onnx` | 1.7 MB | $80 \times 80$ face patch $\longrightarrow$ Softmax genuine liveness probability | Presentation Attack Detection (printed photo & screen rejection) |
| **Liveness & PAD (V1SE)**| `4_0_0_80x80_MiniFASNetV1SE.onnx` | 1.7 MB | $80 \times 80$ face patch $\longrightarrow$ Squeeze-and-Excitation spoof classification | Dual-model ensemble verification for physical kiosk presence |

*(Note: Legacy references to InsightFace ArcFace or YOLOv8-face are superseded; the live deployed pipeline uses OpenCV YuNet, OpenCV SFace, and MiniFASNet).*

---

## 3. COHORT ROSTER SPECIFICATION (SEMESTER 5, SECTION 5A)

The official academic cohort is fixed at **exactly 64 enrolled students**:
- **1 Repeater Student:** `4MN23CI042` (Student 01)
- **59 Regular Batch Students (Range 001–061):**  
  The numerical range 1 to 61 contains 61 numbers. Exactly **2 numbers are unassigned/missing from Section 5A**:
  - `4MN24CI010` (Unassigned / Not enrolled in Section 5A)
  - `4MN24CI035` (Unassigned / Not enrolled in Section 5A)  
  Thus, $61 - 2 = \mathbf{59 \text{ regular students}}$ enrolled.
- **4 Diploma Lateral Entry Students:**  
  `4MN25CI400` (Student 60), `4MN25CI401` (Student 61), `4MN25CI404` (Student 62), `4MN25CI405` (Student 63). (Note: `402` and `403` are unassigned in 5A).
- **Total Cohort Size:** $1 + 59 + 4 = \mathbf{64 \text{ students}}$.

---

## 4. DATABASE INVENTORY & DATA PROVENANCE MATRIX

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                 THE ATTENDANCE DATA REALITY                                      │
├──────────────────────────┬──────────────────────────┬─────────────────────────┬──────────────────┤
│ DATA CATEGORY            │ DATA ENGINE & SOURCE     │ HISTORICAL DATES        │ AUTHENTICITY     │
├──────────────────────────┼──────────────────────────┼─────────────────────────┼──────────────────┤
│ Aggregate IA-1 Summaries │ SQLite aggregate_summary │ Sep 1 – Oct 15, 2026    │ Genuine Official │
│ Historical Date-Wise CSV │ fixtures/attendance.csv  │ Sep 1 – Oct 30, 2026    │ Genuine Official │
│ Reconstructed Full Term  │ demo_simulated_sessions  │ Sep 1 – Nov 17, 2026    │ Reconstructed    │
│ Live Door Kiosk Biometrics│ final_attendance_records │ Nov 1 – Nov 8, 2026     │ Genuine Kiosk    │
│ Raw Local Edge Scans     │ SQLite attendance_records│ Nov 8 – Nov 14, 2026    │ Raw Kiosk Stream │
│ Upcoming Timetable Horizon│ Proposed lecture_sessions│ Nov 18 – Dec 17, 2026   │ Planned Timetable│
└──────────────────────────┴──────────────────────────┴─────────────────────────┴──────────────────┘
```

### Exact Database Record Counts:
1. **SQLite `attendance_records` (Total 8,830 rows):**
   - **8,820 rows** with `provenance = 'LECTURER_HISTORICAL_IMPORT'`: Covers `2026-09-01` to `2026-10-30` (147 conducted sessions across 39 teaching dates for 60 enrolled students).
   - **10 rows** with `provenance = 'LIVE_CAMERA_ATTENDANCE'`: Covers `2026-11-08` to `2026-11-14` (raw local sensor events for Gowrav M. `4MN24CI014` with snapshot images in `data\scans\`).
2. **Supabase Cloud `final_attendance_records` (Total 5 rows):**
   - Adjudicated live records (Precedence Rank 1 in `v_attendance_unified`).
3. **Total Historical Conducted Sessions (Sep 1 – Nov 17):**
   - **214 sessions** (147 independently verified from lecturer imports + 67 timetable-derived reconstructed).
   - **13,696 student attendance records** ($214 \times 64$).
4. **Upcoming Timetable Horizon (Nov 18 – Dec 17):**
   - **89 scheduled sessions** with `status = 'SCHEDULED'`, `record_origin = 'TIMETABLE_SCHEDULE'`, and **0 attendance records**.
5. **Cumulative Full-Term Total by Dec 17:**
   - **303 sessions (214 conducted + 89 planned)**.

---

## 5. TIMESTAMP ARCHITECTURE & LATENCY CALCULATION RULES

1. **Three Distinct Timestamps:**
   - `scheduled_start_time`: Official timetable period boundary in `Asia/Kolkata` (e.g., `2026-09-01T08:30:00+05:30`).
   - `actual_arrival_time` / `check_in_time`: Physical arrival instant recorded at the kiosk door. Strictly `NULL` for historical records; populated with real ISO timestamps for live door scans.
   - `verification_timestamp`: Ledger commitment instant. Populated with batch import time for historical or scan event time for live kiosk.
2. **Timezone-Aware Latency Calculation:**
   $$\Delta t = (\text{check\_in\_ist} - \text{scheduled\_start\_ist}).\text{total\_seconds}()$$
   - $\text{scheduled\_start\_ist} = \text{datetime.fromisoformat}(f"\{\text{session\_date}\}T\{\text{start\_time}\}+05:30")$
   - $\text{check\_in\_ist} = \text{datetime.fromisoformat}(\text{check\_in\_time}).\text{astimezone}(\text{ZoneInfo}("Asia/Kolkata"))$
3. **Prohibition:** Never compare raw UTC time strings directly against local timetable TIME columns.
4. **Configurable Grace Period:** Applied only after confirming institutional policy (defaults to 0 minutes for strict audits).

---

## 6. VTU SAFE-MISSABLE ALLOWANCE MATRIX (PER-SUBJECT & CUMULATIVE)

Formula:
$$m = \max\left(0, \left\lfloor \frac{A}{0.85} - T \right\rfloor\right) = \max\left(0, \left\lfloor \frac{A - 0.85T}{0.85} \right\rfloor\right)$$

For a student with 100% attendance ($A = T$):
- **BAI515A (Unix System Programming):** $T = 40 \implies m = \lfloor 40 \times 3 / 17 \rfloor = \mathbf{7 \text{ classes}}$ ($40/47 = 85.11\%$).
- **BCS 501 (Software Engineering & Project Management):** $T = 41 \implies m = \lfloor 41 \times 3 / 17 \rfloor = \mathbf{7 \text{ classes}}$ ($41/48 = 85.42\%$).
- **BCS502 (Computer Networks):** $T = 40 \implies m = \lfloor 40 \times 3 / 17 \rfloor = \mathbf{7 \text{ classes}}$ ($40/47 = 85.11\%$).
- **BCS503 (Theory of Computation):** $T = 42 \implies m = \lfloor 42 \times 3 / 17 \rfloor = \mathbf{7 \text{ classes}}$ ($42/49 = 85.71\%$).
- **BCS508 (Environmental Studies and E-waste):** $T = 20 \implies m = \lfloor 20 \times 3 / 17 \rfloor = \mathbf{3 \text{ classes}}$ ($20/23 = 86.96\%$).
- **BRMK557 (Research Methodology and IPR):** $T = 31 \implies m = \lfloor 31 \times 3 / 17 \rfloor = \mathbf{5 \text{ classes}}$ ($31/36 = 86.11\%$).
- **Cumulative Full-Term (All 6 Subjects):** $T = 214 \implies m = \lfloor 214 \times 3 / 17 \rfloor = \mathbf{37 \text{ classes}}$ ($214/251 = 85.26\%$).

---

*End of Current System Architecture Specification.*
