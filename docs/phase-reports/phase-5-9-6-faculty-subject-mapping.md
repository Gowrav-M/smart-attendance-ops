# Phase 5.9.6 — Official Faculty–Subject Mapping Correction & Academic Session Integrity Plan

**Date:** November 8, 2026  
**Status:** In Planning / Socratic Review  
**Authoritative Reference:** Official 5th Sem CSE (AIML) Timetable & Departmental Master Registry  

---

## 1. Authoritative Institutional Faculty–Subject Mapping

| Course Code | Internal Identifier | Subject Name | Official Faculty | Initials | Canonical Scope |
|---|---|---|---|---|---|
| **BCS 501** | `off-bcs501` | Software Engineering & Project Management | **Prof. Abhilash R** | AR | IA1 Core & Term |
| **BCS 503** | `off-bcs503-cn` | Computer Networks | **Prof. Sandhya R** | SR | IA1 Core & Term |
| **BCS 503** | `off-bcs503-toc` | Theory of Computation | **Prof. Shreenidhi N Koppal** | SNK | IA1 Core & Term |
| **BAIL 504** | `off-bail504` | Data Visualization Lab | **Mr. Vinay Kumar V K** | VK | Term Lab |
| **BAI515A** | `off-bai515a` | Unix System Programming | **Mamatha N B** | MNB | IA1 Core & Term |
| **BAI586** | `off-bai586` | Mini Project | **Prof. Abhilash R / Prof. Shreenidhi N Koppal** | SNC / SNK* | Term Project |
| **BRMK557** | `off-brmk557` | Research Methodology and IPR | **Prof. Gowthami CN** | GCN | IA1 Core & Term |
| **BCS508** | `off-bcs508` | Environmental Studies and E-waste | **Prof. Kusma R** | KR | IA1 Core & Term |
| **—** | `off-train501` | Placement and Training | **Prof. Shreenidhi N Koppal** | SNK | Department Training |
| **BPEK559** | `off-bpek559` | MUSIC | **Dr. Sunil C** | SNC | Non-credit Mandatory |

*\*Audit Flag: The timetable cell for Mini Project displays initials `SNC / SNK` alongside names `Prof. Abhilash R / Prof. Shreenidhi N Koppal`. As mandated, displayed names are preserved and no synthetic name correction is invented.*

---

## 2. Core Architectural Invariants

1. **Disambiguation of Duplicate Code `BCS 503`:**
   - Display Code: `BCS 503` for both courses in student- and faculty-facing UI.
   - Disambiguation: Display complete subject title (*Computer Networks* vs. *Theory of Computation*) and assigned faculty (*Prof. Sandhya R* vs. *Prof. Shreenidhi N Koppal*).
   - Internal Database Keys: `off-bcs503-cn` and `off-bcs503-toc` (distinct UUIDs/identifiers).
2. **Identity Separation: Official Faculty vs. Demo Operator:**
   - Official Faculty: The institutional faculty member assigned to the course (e.g. `Mamatha N B` for `BAI515A`).
   - Demo Faculty: `Demo Faculty` (`demo-faculty@example.edu`), an authorized operator account for testing/demo sessions. Never substituted as the official instructor in academic records.
3. **Preservation of Canonical IA1 Register:**
   - Exactly 6 IA1 subjects, 64 students, 384 subject records, 100% match with `D:\downloads\5th sem attendence shortage.xlsx` `Sheet2`.
   - `BAIL 504`, `BAI586`, `Placement and Training`, and `BPEK559` belong to broader curriculum master; strictly excluded from IA1 snapshot calculations.

---

## 3. Atomic Task Breakdown

### Task 1: Database Backup & Schema Audit
- **Action:** Take backup of `data/attendance.db` to `data/backups/attendance_pre_phase596.db`.
- **Action:** Audit existing faculty, course offerings, and aggregate summaries in SQLite and Supabase.
- **Verification:** Backup file SHA-256 computed; 0 records lost.

### Task 2: Departmental Master Seed & Course Offerings Alignment
- **Action:** Update `data/seeds/mit_5th_sem_timetable.json` and `web/src/lib/authoritative-cohort.json` with exact official faculty names and initials.
- **Action:** Ensure `BAI515A` maps to `Mamatha N B`, `BCS 503-CN` to `Prof. Sandhya R`, `BCS 503-ToC` to `Prof. Shreenidhi N Koppal`, `BRMK557` to `Prof. Gowthami CN`, and `BCS508` to `Prof. Kusma R`.
- **Verification:** Python validation script verifies 100% dictionary match.

### Task 3: Kiosk Dynamic Session & Faculty Validation (`run_laptop_attendance_kiosk.py`)
- **Action:** Remove hardcoded `"CSE-AIML-502-SANDHYA"` and `"Prof. Sandhya R"` strings from HUD and recorder.
- **Action:** Add interactive/configured session activation: validate course code against assigned official faculty before opening camera stream.
- **Action:** Pass verified `course_offering_id`, `session_id`, and `official_faculty` into attendance event metadata.
- **Verification:** Attempting to start `BAI515A` under wrong instructor is rejected; starting with `Mamatha N B` succeeds.

### Task 4: Administrator Portal Audit & Alignment (`web/src/app/admin/page.tsx`)
- **Action:** Ensure Faculty Registry lists all 8 official instructors plus `Demo Faculty` with proper roles.
- **Action:** Ensure Curriculum & Course Offerings tab disambiguates `BCS 503 (Computer Networks)` and `BCS 503 (Theory of Computation)`.
- **Verification:** Playwright/HTTP inspection verifies both `BCS 503` offerings render distinct faculty names.

### Task 5: Faculty Portal Audit & Alignment (`web/src/app/faculty/page.tsx`)
- **Action:** Update `CANONICAL_COURSES` and course selector to display official instructor name alongside subject.
- **Action:** When `BAI515A` is selected, display instructor `Mamatha N B`. When `BCS 503 (Theory of Computation)` is selected, display `Prof. Shreenidhi N Koppal`.
- **Verification:** Browser check verifies course selector and instructor badge update on selection.

### Task 6: Student Portal Audit & Alignment (`web/src/app/student/page.tsx`)
- **Action:** Display official faculty names on subject attendance cards and timetable schedule.
- **Action:** Disambiguate both `BCS 503` subjects with their distinct titles and faculty names.
- **Verification:** Student portal renders all 6 IA1 courses plus term courses with correct instructor labels.

### Task 7: FastAPI & Academic Hermes MCP Alignment (`app/services/hermes/mcp_server.py` & `chat/route.ts`)
- **Action:** Update `_get_course_info`, `do_get_course_attendance_analysis`, and prompt instructions in `app/services/hermes/mcp_server.py` and `web/src/app/api/v1/hermes/chat/route.ts`.
- **Action:** Update tool responses for `get_course_attendance_analysis`, `get_student_attendance_timeline`, and email draft helpers so Hermes returns exact official faculty names.
- **Verification:** Unit tests query Hermes for `BAI515A` $\to$ returns `Mamatha N B`; query for `BCS 503 (CN)` $\to$ returns `Prof. Sandhya R`; query for `BCS 503 (ToC)` $\to$ returns `Prof. Shreenidhi N Koppal`.

### Task 8: End-to-End Build & Production Deployment Verification
- **Action:** Run backend pytest suite (`tests/test_live_biometric_propagation.py`, `tests/verify_phase_5_9_1.py`).
- **Action:** Execute Next.js production build (`npm --prefix web run build`).
- **Action:** Deploy prebuilt bundle to Vercel production.
- **Action:** Capture verification screenshots: Admin Faculty Registry, Curriculum Courses, Faculty Portal dropdown, and Hermes query.
- **Verification:** Zero build errors, HTTP 200 on all routes, all 10 courses mapped correctly.
