# SMART ATTENDANCE — FRONTEND NEXT PHASE UI/UX ARCHITECTURAL PROPOSAL

**Project:** Smart Attendance Monitoring & Academic Intelligence Platform  
**Target Environments:** Production Web (`smart-attendance-ops-one.vercel.app`), Local Edge Workstation  
**Auditor Persona:** Senior Product Designer, Academic UX Researcher, and Frontend Architect  
**Document Classification:** Target State Architectural Specification, Design System & Implementation Plan (Phase 2 Roadmap)

---

## 1. PRODUCT EXPERIENCE VISION & DESIGN PHILOSOPHY

The next evolution of the Smart Attendance Platform transitions from an **engineering diagnostics dashboard** into an **authoritative, institutional-grade academic operating system**. 

### 1.1 Core Design Pillars
1. **Intelly Academic Elegance:**  
   Embrace the warm, editorial aesthetic inspired by *Intelly* and *Crextio*—warm parchment and cream backgrounds (`#FAF5EC`, `#FCFBF7`), deep obsidian accents (`#121214`), rich amber status indicators (`#FFC837`, `#FCE77A`), soft sage greens (`#EFF7EB`, `#224A16`), and gentle borders (`#EADBCA`).
2. **Zero Developer Jargon Leakage Rule (Strict P0):**  
   Under no circumstances shall internal database column names (`offering_id`, `session_uuid`), biometric computer vision models (`YuNet + SFace Local`), low-level telemetry (`24.8 FPS`, `32-bit float vector`), or mathematical algebra proofs ($x = \max(0, \lceil \dots \rceil)$) be shown to professors or undergraduate students. Every string must read as natural, polite, and authoritative academic English.
3. **The 3-Second Comprehension Rule:**  
   - A **professor** walking into a classroom must know within 3 seconds: *"Is this my lecture? How many students walked through the door? Who is missing?"*
   - A **student** glancing at their phone must know within 3 seconds: *"Am I eligible for VTU semester exams? What is my next lecture?"*
   - An **administrator** must know within 3 seconds: *"Are there any biometric face conflicts or student disputes requiring approval today?"*

---

## 2. FACULTY WORKSTATION PROPOSED ARCHITECTURE

The current Faculty interface is fragmented across 5 tabs and burdened with diagnostic camera feeds. We propose consolidating the Faculty experience into a **single, unified classroom dashboard** with a 3-tab logical structure.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│  Smart Attendance • Faculty Workstation          [ Prof. Abhilash R  | Dept. of CSE ]   │
├────────────────────────────────────────────────────────────────────────────────────────┤
│  🔴 CURRENT ACTIVE CLASS (Period 2 • 09:30 - 10:30 AM • Room 302)                       │
│  BCS502 — Computer Networks  [Primary Faculty: Prof. Sandhya R] [You: Session Invigilator]│
│  [ Switch Course / Section ▾ ]                                   [ Lock & Submit Session ]│
├────────────────────────────────────────────────────────────────────────────────────────┤
│  SESSION STATUS: IN PROGRESS                                                           │
│  [ 61 Present ]       [ 3 Awaiting Door Scan ]       [ 64 Enrolled ]     [ 95.3% Turnout ] │
├─────────────────────────────────────┬──────────────────────────────────────────────────┤
│  STUDENT ROSTER (64 Enrolled)       │  SIDE DOCK: ACADEMIC ASSISTANT (Hermes)           │
│  [ Search Name or USN...       ]    │  Ask about attendance, shortages, or email alerts│
│  ┌────────────────────────────────┐ │  ┌──────────────────────────────────────────────┐ │
│  │ Gowrav M. (4MN24CI014)         │ │  │ 💬 "3 students are currently at risk of falling │ │
│  │ Verified: 08:31 AM via Kiosk   │ │  │    below 75% VTU attendance in this course." │ │
│  │ [ Mark Excused ] [ Override ]  │ │  │ [ Draft Warning Email ]  [ View Details ]    │ │
│  └────────────────────────────────┘ │  └──────────────────────────────────────────────┘ │
└─────────────────────────────────────┴──────────────────────────────────────────────────┘
```

### 2.1 Smart Timetable Auto-Detection & Sync
- **Automated Offering Binding:** When a professor opens the workstation, the client detects the current day and IST time. The course dropdown **automatically binds to the active slot's `offering_id`**.
- **One-Tap Substitution Override:** If a professor is covering for another lecturer, an explicit, prominent pill displays:
  `Teaching as: Substitute Instructor for Prof. Sandhya R [Change]`.
- **Primary vs. Operator Badges:**
  - `Assigned Course Faculty`: Displayed when the logged-in user matches the syllabus instructor.
  - `Session Operator / Invigilator`: Displayed when another authorized staff member is conducting the lab or lecture.

### 2.2 Reconciled 3-Phase Attendance Summary
To eliminate the confusing "64 enrolled, 61 present, 0 absentees, 95% compliance" puzzle, the summary card changes dynamically based on the session's lifecycle stage:

| Session Lifecycle Stage | Metric 1 | Metric 2 | Metric 3 | Metric 4 |
| :--- | :--- | :--- | :--- | :--- |
| **Stage 1: Active In-Class** *(0-45 mins)* | **61** Checked In | **3** Awaiting Arrival | **64** Enrolled | **95.3%** Real-Time Turnout |
| **Stage 2: Session Finalized** *(Class Ends)* | **61** Verified Present | **3** Official Absentees | **0** Excused | **95.3%** Session Attendance |
| **Stage 3: Cumulative Subject VTU Status** | **40** Conducted Terms | **38** Attended Classes | **95.0%** Cohort VTU Rate | **Compliant** ($\ge 85\%$) |

### 2.3 Consolidated 3-Tab Structure
1. **Live Classroom & Roster (`/faculty` - Default):** Active lecture header, live kiosk scan counter, searchable 64-student table with 1-tap manual mark or excuse actions.
2. **Subject Performance & VTU Radar:** Cohort-wide distribution chart, students at risk (< 85% and < 75%), condonation recommendations, exportable attendance reports (CSV/PDF).
3. **Student Disputes & Requests:** Incoming student correction requests, evidence attachments (medical/sports certificates), 1-click Approve / Reject buttons with institutional feedback notes.

*(Note: The raw camera FPS and bounding-box terminal is relocated exclusively to the Admin Fleet Devices tab).*

---

## 3. STUDENT PORTAL PROPOSED ARCHITECTURE

The Student Dashboard is redesigned around personal agency, clarity, and rapid daily schedule awareness.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│  Smart Attendance • Student Portal                [ Gowrav M. | 4MN24CI014 | Sem 5-A ] │
├────────────────────────────────────────────────────────────────────────────────────────┤
│  Good morning, Gowrav                                                                  │
│  ✨ VTU Status: In Good Standing (95.6% Overall Attendance)                             │
│  You are fully eligible for VTU semester end examinations.                             │
├────────────────────────────────────────┬───────────────────────────────────────────────┤
│  TODAY'S LECTURES (Tuesday, Nov 17)    │  NOVEMBER 2026 ACADEMIC CALENDAR              │
│  ┌───────────────────────────────────┐ │   Su   Mo   Tu   We   Th   Fr   Sa            │
│  │ 08:30 - 09:30 AM • Room 302       │ │    1    2    3    4    5    6    7            │
│  │ Theory of Computation (BCS503)    │ │    8    9   10   11   12   13   14            │
│  │ Status: Verified Present (Kiosk)  │ │   15   16  [17]  18   19   20   21            │
│  ├───────────────────────────────────┤ │  🟢 All sessions attended on selected day     │
│  │ 09:30 - 10:30 AM • Room 302       │ │                                               │
│  │ Computer Networks (BCS502)        │ │  [ Submit Attendance Dispute / Excusal ]      │
│  │ Status: In Session                │ │                                               │
│  └───────────────────────────────────┘ │                                               │
├────────────────────────────────────────┴───────────────────────────────────────────────┤
│  SUBJECT-WISE VTU ATTENDANCE                                                           │
│  ┌─────────────────────────┐ ┌─────────────────────────┐ ┌─────────────────────────┐  │
│  │ Software Engineering    │ │ Computer Networks       │ │ Theory of Computation   │  │
│  │ BCS 501 • 4 Credits     │ │ BCS 502 • 4 Credits     │ │ BCS 503 • 4 Credits     │  │
│  │ 100% (40/40 Classes)    │ │ 94.7% (36/38 Classes)   │ │ 92.1% (35/38 Classes)   │  │
│  │ ✅ Safe: Can miss 4     │ │ ✅ Safe: Can miss 2     │ │ ✅ Safe: Can miss 1     │  │
│  └─────────────────────────┘ └─────────────────────────┘ └─────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### 3.1 Information Hierarchy Redesign
1. **At-A-Glance Status Hero:**
   - Single clean attendance badge: `95.6% Overall Attendance`.
   - Clear qualitative indicator: `VTU Compliant Standard (>=85%) — Eligible for Exams`.
   - **Removal of Mathematical Algebra:** Completely delete the raw formula banner ($x = \max(0, \lceil \dots \rceil)$). Replace it with human advice: *"You have a comfortable buffer. You can miss up to 6 classes across all subjects without falling below 85%."*
2. **Immediate Classroom Context (Today's Schedule):**  
   Position today's lectures directly at the top left so a student opening the app on campus immediately sees their next classroom, current period, and whether the door kiosk registered their morning entry.
3. **Single-Tap Academic Calendar (Replacing Range Selector):**  
   - Remove the dual-mode booking date-range picker.
   - Implement a **Monthly Academic Day Inspector**:
     - Days with classes feature a subtle colored dot marker: Green (100% attended), Amber (Partial / 1 missed), Red (Absent), Gray (Holiday / Weekend).
     - Tapping any date (e.g., November 10) instantly updates the adjacent schedule pane to show the historical timetable and attendance status for that specific date.
4. **Subject Cards with Plain-English Actionable Insights:**  
   Every subject card contains four clear numbers:
   - Percentage (e.g., `94.7%`).
   - Fraction (`36 attended of 38 conducted`).
   - Progress bar with smooth color transitions (Emerald for $\ge 85\%$, Ochre for $75-84\%$, Crimson for $< 75\%$).
   - Natural language allowance:
     - If compliant: *"Safe Allowance: You can miss up to 2 classes."*
     - If at risk: *"Attention: You must attend the next 3 consecutive classes to reach 85%."*

---

## 4. ADMINISTRATOR PORTAL PROPOSED CONSOLIDATION

The current Administrator Portal features 8 sprawling tabs that overwhelm institutional operators. We propose consolidating these into **4 High-Value Governance Pillars**:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│  Smart Attendance • Institutional Governance               [ MITT Campus Administrator ]│
├────────────────────────────────────────────────────────────────────────────────────────┤
│  [ PILLAR 1: ACTION CENTER (3) ]  [ PILLAR 2: ACADEMICS ]  [ PILLAR 3: HARDWARE ]  ... │
├────────────────────────────────────────────────────────────────────────────────────────┤
│  PILLAR 1: EXCEPTION RESOLUTION & AUDIT QUEUE                                          │
│  • 1 Facial Conflict Quarantine (Room 302 Kiosk - Low Confidence Match)                │
│  • 2 Faculty Attendance Correction Proposals (Awaiting Verification)                   │
│  • 0 Student Medical Excusals Pending                                                  │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### 4.1 Four Governance Pillars
1. **Pillar 1: Action Center & Exceptions (Combines `QUARANTINE` + `AUDIT`):**  
   - The central inbox for the administrator. Shows facial recognition conflicts from edge kiosks (with side-by-side face crops for quick human confirmation) and pending faculty attendance proposals.
   - Searchable, exportable immutable audit log tracking every modification.
2. **Pillar 2: Academic Registry (Combines `STUDENTS` + `FACULTY` + `CURRICULUM` + `TIMETABLE`):**  
   - Unified master data hub with sub-tabs for Student Directory (64 students), Faculty Registry (12 professors), Course Offerings (VTU 2022 Scheme), and Weekly Timetable Schedules.
3. **Pillar 3: Classroom Edge Fleet (Combines `DEVICES` + Live Terminal Feed):**  
   - Real-time telemetry for all classroom kiosks (Room 301, 302, 303).
   - Camera health, FPS, local edge AI model status (YuNet/SFace), heartbeat pings, and remote reboot triggers.
4. **Pillar 4: System Integrations & Academic AI (Retains `INTEGRATIONS`):**  
   - Hermes Assistant LLM provider configuration (NVIDIA, OpenAI, local bridge), Supabase sync status, and Google Workspace calendar connectors.

---

## 5. ATTENDANCE INTELLIGENCE NON-OBSTRUCTIVE MODEL

The Hermes Assistant is an extraordinary capability that is currently hindered by its `560px x 700px` floating modal overlay. We propose a **Docked Side-Sheet / Collapsible Panel Architecture**:

### 5.1 Docked Interaction Behavior
1. **Right-Hand Slide-Out Sheet:**  
   Instead of floating over the active table, clicking "Ask AI" smoothly slides in a dedicated `420px` right-hand drawer that **pushes or docks alongside** the main content on wide screens ($> 1280px$) rather than covering it.
2. **Context-Aware Assistance:**  
   The assistant automatically reads the currently open course, session, or student roster. When a professor clicks "Ask AI" while viewing `BCS502 Computer Networks`, the assistant automatically knows the context:
   `Context: BCS502 • Period 2 • 61 Present, 3 Missing`.
3. **Unified Single Entry Point:**  
   Remove the four conflicting AI buttons. Provide a single, clean search-and-intelligence bar in the top global navigation header:
   `[ 🔍 Search student, course, or ask Hermes AI... (Ctrl + K) ]`.

---

## 6. TERMINOLOGY DICTIONARY (DEVELOPER JARGON TO ACADEMIC ENGLISH)

| Current Internal / Developer Jargon | Recommended Institutional Academic English | Rationale |
| :--- | :--- | :--- |
| `Quarantine Conflict Escalation` | **Biometric Attendance Verification Queue** | "Quarantine" sounds medical or disciplinary; this is simply an exception review queue. |
| `Integer-Safe Math` | *(Remove entirely; show result directly)* | Technical implementation detail; users only care about the resulting attendance percentage. |
| `YuNet + SFace Local` | **Classroom Door Kiosk Camera** | Deep learning model names confuse professors; identify the physical physical device instead. |
| `Non-Destructive Historic Ledger` | **Official University Attendance Audit Trail** | Standard institutional terminology recognized by VTU and college auditors. |
| `RFID taps deferred until hardware integration` | *(Remove completely)* | Never tell users about unbuilt hardware features on their daily dashboard. |
| `Academic Cloud Active` | **Campus Network Connected** | Clear, standard operational status. |
| `Offering ID: 50000001-...` | **Subject: BCS 501 (Sec 5A)** | Replace internal database UUIDs with human-readable course codes and section names. |
| `0 Absentees Recorded` *(during class)* | **3 Students Awaiting Arrival** | Accurately describes that students haven't checked in yet, rather than declaring zero absentees. |

---

## 7. FEATURES TO RETAIN, CONSOLIDATE, OR RELOCATE

```mermaid
flowchart TD
    subgraph RETAIN["✅ RETAIN & POLISH"]
        R1["Real-time Biometric Kiosk Sync"]
        R2["VTU 2022 Scheme 85% / 75% Rule Engine"]
        R3["Interactive Student Roster with Search"]
        R4["Student Dispute / Excusal Submission"]
        R5["Hermes Academic AI Assistant"]
    end

    subgraph CONSOLIDATE["🔄 CONSOLIDATE & SIMPLIFY"]
        C1["4 Hermes AI Entry Points -> 1 Global Search Pill (Ctrl+K)"]
        C2["8 Admin Tabs -> 4 Governance Pillars"]
        C3["Multiple Redundant Student Badges -> 1 Clean Hero Card"]
        C4["Calendar Range Picker -> 1-Tap Academic Day Inspector"]
    end

    subgraph RELOCATE["📦 RELOCATE OR HIDE"]
        M1["Classroom Camera FPS / Bounding Boxes -> Admin Fleet Tab Only"]
        M2["Raw Mathematical Formulas -> Tooltip / Help Dialog"]
        M3["Historical Simulation Toggle -> Admin Developer Settings"]
    end
```

---

## 8. PRIORITIZED BACKLOG & ACCEPTANCE CRITERIA

### Phase 2 Implementation Epics

#### Epic 1 (P0): Faculty Course Auto-Sync & Attendance Reconciliation
- **AC 1.1:** When opening `/faculty`, `selectedOfferingId` must automatically match the detected IST timetable slot without failing back to `courses[0]`.
- **AC 1.2:** Active in-progress sessions must display `Awaiting Check-in: (Enrolled - Present)` instead of `0 Absentees`.
- **AC 1.3:** Clearly distinguish the session turnout rate (e.g., `95.3% Present Today`) from the semester-long VTU statutory compliance rate (`89.1% Cumulative`).

#### Epic 2 (P0): Student Portal Streamlining & Single-Tap Calendar
- **AC 2.1:** Replace `CustomRangeSelectDemo` range picker with a single-tap monthly calendar. Tapping any day updates the schedule pane to that day's classes.
- **AC 2.2:** Remove all raw mathematical formulas from the student dashboard. Provide plain-English safe allowance text ("You can miss 2 classes").
- **AC 2.3:** Highlight today's lectures directly above subject cards for instant campus utility.

#### Epic 3 (P1): Hermes Assistant Docked Side-Panel
- **AC 3.1:** Replace the floating `560x700px` overlay with a collapsible right-hand drawer that docks alongside the student roster on screens $\ge 1280px$.
- **AC 3.2:** Provide a single global trigger (`Ctrl+K` or Header Search) and eliminate redundant buttons.

#### Epic 4 (P1): Admin Portal 4-Pillar Consolidation
- **AC 4.1:** Consolidate 8 admin tabs into 4 clear governance pillars (Exceptions, Academics, Edge Fleet, Integrations).
- **AC 4.2:** Relocate edge camera bounding boxes and FPS telemetry into the Hardware Fleet pillar.

#### Epic 5 (P2): Responsive Design & WCAG AA Contrast Polish
- **AC 5.1:** Update secondary text colors to `#524E48` to achieve $\ge 4.5:1$ contrast ratio against cream background `#FAF5EC`.
- **AC 5.2:** Ensure mobile navbar collapses smoothly without container overflow.

---

## 9. REVISED PRODUCTION-GRADE IMPLEMENTATION PROMPT FOR PHASE 2 EXECUTION

*The following prompt is ready for execution in Phase 2 once user review is complete:*

```markdown
# TASK: EXECUTE SMART ATTENDANCE FRONTEND REFACTORING (PHASE 2)

You are tasked with executing the Phase 2 frontend refactoring for the Smart Attendance & Academic Intelligence Platform based on the approved specifications in `docs/FRONTEND_CURRENT_STATE_UX_AUDIT.md` and `docs/FRONTEND_NEXT_PHASE_UX_PROPOSAL.md`.

## Core Guidelines & Constraints:
1. Maintain the "Intelly Academic Elegance" aesthetic (cream `#FAF5EC`, obsidian `#121214`, amber `#FFC837`, sage `#EFF7EB`).
2. Enforce the Zero Developer Jargon Rule: no database UUIDs, no neural network names (YuNet/SFace), and no raw algebraic equations in user-facing text.
3. Do not break existing Supabase database schemas or backend FastAPI routes.

## Implementation Steps:

### Step 1: Faculty Portal Timetable Sync & Reconciliation (`web/src/app/faculty/page.tsx`)
- Resolve the UUID mismatch between `CANONICAL_COURSES` in `timetable-detector.ts` and the Supabase `course_offerings` table so that detected IST timetable slots cleanly pre-select the active course dropdown.
- Update the session summary cards:
  - If a session is active, display: `Present: X`, `Awaiting Arrival: (Enrolled - X)`, `Enrolled: Y`, and `Turnout Today: Z%`.
  - Disambiguate single-session turnout from cumulative semester VTU compliance.
- Add an explicit badge indicating whether the logged-in user is the "Primary Instructor" or "Substitute / Invigilator".
- Consolidate the 5 sidebar tabs into 3: (1) Live Classroom Roster, (2) Subject VTU Performance, (3) Student Disputes.

### Step 2: Student Portal Clarity & Single-Tap Academic Calendar (`web/src/app/student/page.tsx`)
- Remove the dual-mode date range picker and replace it with a clean single-tap monthly calendar.
- Tapping any date in the calendar must instantly display the exact timetable and kiosk verification status for that date in the adjacent schedule rail.
- Remove the raw mathematical formula banner ($x = \max(0, \dots)$) and replace it with clean, polite natural-language advice ("Safe allowance: You can miss up to X classes without falling below 85%").
- Consolidate redundant compliance badges in the hero section into a single authoritative status card.

### Step 3: Hermes Assistant Non-Obstructive Docking (`web/src/components/hermes-assistant-drawer.tsx`)
- Refactor the floating `560x700px` modal into a right-hand sheet/drawer that slides in smoothly and docks alongside the active roster on desktop displays without covering student rows.
- Unify the 4 separate AI entry points into a single global trigger in the navbar/header.

### Step 4: Admin Portal 4-Pillar Restructuring (`web/src/app/admin/page.tsx`)
- Restructure the 8 tabs into 4 governance pillars:
  1. `Action Center & Exceptions` (Quarantine conflicts & faculty proposals)
  2. `Academic Registry` (Students, Faculty, Courses, Timetables)
  3. `Classroom Edge Fleet` (Kiosk health, camera feeds, FPS telemetry)
  4. `System Integrations` (AI providers & cloud connectors)

### Step 5: Verification & Quality Assurance
- Run TypeScript build check (`npm run build`).
- Validate responsive layouts across Desktop, Laptop, Tablet, and Mobile.
- Verify WCAG 2.2 AA contrast compliance.
```

---

*End of Document 2 (Phase 2 Architectural Proposal & Implementation Prompt).*
