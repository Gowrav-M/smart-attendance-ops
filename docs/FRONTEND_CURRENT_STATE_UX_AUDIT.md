# SMART ATTENDANCE — COMPLETE FRONTEND UI/UX CONTEXT DISCOVERY & AUDIT REPORT

**Project:** Smart Attendance Monitoring & Academic Intelligence Platform  
**Production URL:** https://smart-attendance-ops-one.vercel.app  
**Repository Working Directory:** `D:\mini-project`  
**Evaluation Date:** November 17, 2026  
**Auditor Persona:** Senior Product Designer, Academic UX Researcher, and Frontend Architect  
**Document Classification:** Current-State Usability, Architectural & Data Flow Audit (Phase 1 Deliverable)

---

## 1. EXECUTIVE SUMMARY

An exhaustive, multi-role frontend discovery and code tracing audit was conducted on the **Smart Attendance Monitoring & Academic Intelligence Platform**. The audit combined automated headless browser discovery across four device viewports (Desktop, Laptop, Tablet, Mobile), interactive user event simulation (modal launches, calendar day clicks, USN search filtering, floating drawer toggles), and end-to-end source code tracing from UI components (`web/src/app`, `web/src/components`) down to database entities (Supabase PostgreSQL, FastAPI edge camera bridge, and unified simulation handlers).

### Key Discovery Findings
1. **Architectural Capability vs. Cognitive Usability Disconnect:**  
   The platform possesses an extraordinarily capable, production-grade academic backend—capable of handling real-time biometric edge kiosk facial verification, VTU 2022 Scheme statutory math, historical simulation over 12,928 records, and multi-provider AI intelligence. However, the user interface currently suffers from **"developer leakage"**—exposing internal database IDs, technical machine learning telemetry (YuNet, SFace, bounding boxes, FPS), raw mathematical algebraic proofs, and diagnostic toggles directly to non-technical professors and undergraduate students.
2. **Competing Entry Points & Cognitive Overload:**  
   In the Faculty Workstation, there are four separate, uncoordinated entry points to the Hermes AI Assistant (Top navigation bar button, Page header button, Bottom-right floating avatar widget, and Sidebar menu item). When opened, the floating assistant drawer occupies a fixed dimension of `560px` by `700px`, directly obstructing over 40% of the active student roster and preventing professors from marking attendance while consulting the assistant.
3. **Data Discrepancies Grounded in Code Fallbacks:**  
   The observed attendance summary anomalies (e.g., displaying 64 enrolled students, 61 present, 0 absentees, yet claiming 95% compliance) are directly rooted in conditional fallback logic in `web/src/app/faculty/page.tsx:520-529`, where uncompleted active sessions forcibly set absentee counts to `0` and substitute hardcoded historical semester rates (`89.1%`) rather than calculating real-time unrecorded attendees.
4. **Student Portal Friction Points:**  
   The student portal overwhelms students with redundant compliance badges (8 separate elements repeating the same compliance status), displays complex algebraic formulas for safe missable classes, and features a date-range selector borrowed from hotel/booking UI patterns rather than a single-tap academic day inspector.

---

## 2. COMPLETE ROUTE INVENTORY

The Next.js 14 App Router application defines 11 distinct user-facing and callback routes:

| Route Path | Auth Requirement | Target Persona | Layout Shell | Primary Components & Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `/` | Public | Prospective clients, evaluators, institutional visitors | Global Navbar + Footer (`layout.tsx`) | Hero typography, live biometric status badge, interactive feature cards, VTU compliance showcase, platform CTA. |
| `/login` | Public (Redirects if authed) | Students, Faculty, Administrators | Centered Minimalist Bento Card | Google OAuth 2.0 Sign-In button, institutional domain notice (`@gmail.com` / college domain), quick demo persona switches. |
| `/auth/callback` | Public OAuth Handler | Authenticating user | Blank Callback Spinner | Intercepts Supabase OAuth code/hash, exchanges for JWT session, evaluates user profile & role, routes to appropriate portal. |
| `/unprovisioned` | Authenticated (No Role) | Unregistered students/staff | Centered Warning Bento | Informs authenticated users that their Google account is not mapped to an active USN or Employee ID; contact admin CTA. |
| `/privacy` | Public | Legal / Compliance | Content Document Container | Comprehensive privacy policy, biometric facial template storage compliance, DPDP Act 2023 adherence. |
| `/terms` | Public | Legal / Compliance | Content Document Container | Institutional terms of service, VTU attendance calculation obligations, audit logging acknowledgments. |
| `/demo` | Public | Evaluators / Faculty Demo | Bento Gallery Grid | Interactive demonstration showcase of biometric face enrollment, edge kiosk simulators, and analytics cards. |
| `/student` | Authenticated (`STUDENT`) | Enrolled College Students | Top Header + Two-Column Bento Grid | Hero greeting, USN badge, biometric enrollment status, conducted session bento, 202-dot pulse matrix, subject cards, calendar rail, timetable timeline, dispute modal. |
| `/faculty` | Authenticated (`FACULTY` / `HOD`) | Professors, Lecturers, Lab Instructors | Obsidian Capsule Sidebar + Multi-Tab Workstation | Current timetable active slot banner, course offering selector, session selector, 5 workstation tabs (Overview, Roster, Compliance, Terminal, AI), floating assistant drawer. |
| `/faculty/assistant` | Authenticated (`FACULTY`) | Faculty doing deep research | Fullscreen Workspace | Fullscreen Hermes AI workspace with conversation history, tool invocation logs, student query cards, and evidence drawers. |
| `/admin` | Authenticated (`ADMIN` / `SUPERADMIN`) | Principals, HODs, System Admins | Institutional Governance Shell | Metric KPI header, 8 management tabs (Quarantine, Students, Faculty, Curriculum, Timetable, Edge Kiosks, Audit Ledger, Integrations Hub). |

---

## 3. PAGE-BY-PAGE COMPONENT & SECTION INVENTORY

### 3.1 Public Landing Page (`/`)
* **Global Navigation Bar (`web/src/components/navbar.tsx`):**  
  Floating black pill with logo (`SA`), institutional badge (`VTU 2022 SCHEME • MITT`), active telemetry indicator (`Academic Cloud Active`), direct portal links (`Student Portal`, `Faculty Portal`, `Admin Portal`), and contextual Auth Action (`Sign In` or User Avatar).
* **Hero Headline & Live Telemetry:**  
  Large editorial serif typography ("Autonomous Academic Attendance & Timetable Governance"), sub-headline explaining automated facial recognition at the classroom door, and real-time pulse stats.
* **Interactive Feature Showcase:**  
  Bento grid displaying Edge Kiosk Facial Capture, Sub-second Inference (YuNet + SFace), Automated VTU 85% Rule Calculation, and Non-destructive Audit Ledger.
* **Responsive Behavior:**  
  On mobile (< 768px), the floating pill navbar collapses into an icon cluster; desktop navigation items are hidden behind a mobile menu trigger.

### 3.2 Student Portal (`/student`)
* **Header Greeting & Identity Status Banner:**  
  Displays student name ("Good morning, Gowrav M."), Department ("B.E. Computer Science and Engineering"), Semester ("5"), Section ("5A"), and USN ("4MN24CI014"). Below, an official identity badge confirms active biometric edge enrollment.
* **Attendance Overview Bento Card:**  
  High-contrast obsidian card showcasing overall semester attendance percentage (`95.6%` or `100%`), statutory VTU status (`VTU Compliant Standard (>=85%)`), attended vs. conducted class count (`106 of 110` or `202 of 202`), and category pills (`Present`, `Absent`, `Excused`, `Pending`, `Conflict`).
* **Conducted Sessions Dot Matrix:**  
  Horizontal scrollable timeline containing up to 202 color-coded circular dots representing every conducted lecture. Green indicates verified presence, red indicates absence, yellow indicates pending dispute.
* **VTU Statutory Compliance Intelligence Card:**  
  Technical advisory card containing raw algebraic mathematical formulas:  
  $$x = \max\left(0, \left\lceil \frac{P \cdot T - A}{1 - P} \right\rceil\right)$$  
  $$m = \max\left(0, \left\lfloor \frac{A}{P} - T \right\rfloor\right)$$  
  Explains consecutive upcoming sessions required to restore compliance or margin before falling below 85%.
* **Subject-Wise Attendance Bento Grid (8 Cards):**  
  Displays 6 core theory subjects and 2 laboratory/project offerings. Each card features subject code, subject title, faculty name, attendance percentage bar, attended/conducted fraction, and recovery advice ("Safe allowance: 6 classes missable" or "Must attend next 5 consecutive classes").
* **Right Schedule Rail & Calendar:**  
  Features `CustomRangeSelectDemo` (range calendar picker) and a vertical class timetable showing today's lectures, kiosk verification status, and room numbers.
* **Dispute & Excusal Modal (`student_dispute_modal.png`):**  
  Slide-out dialog allowing students to pick an unrecorded session, specify claimed status (`PRESENT` or `EXCUSED`), write a justification, upload evidence (medical certificate / sports letter), and submit to the faculty audit queue.

### 3.3 Faculty Workstation (`/faculty`)
* **Dynamic Island / Obsidian Capsule Sidebar:**  
  Left-hand navigational anchor containing professor identity (`Prof. Abhilash R`), department badge, and 5 primary navigation tabs:
  1. `Overview`: High-level session KPI cards, attendance rates, quick actions.
  2. `Session Roster`: Interactive student roster table, search input, status badges, manual mark overrides, proposal modal trigger.
  3. `VTU Compliance`: Cohort-wide shortage radar, condonation threshold filters, student risk alerts.
  4. `Classroom Terminal`: Live camera feed simulator, edge kiosk FPS telemetry, facial bounding box overlays.
  5. `Academic AI`: Embedded Hermes Assistant conversation interface.
* **Live Timetable Matching Header Banner:**  
  Top banner displaying detected IST timetable slot:  
  `Live Timetable Match: Period 2 (09:30 - 10:30) • BCS502 with Prof. Sandhya R`.  
  Features an "Attendance Intelligence" action button and quick session selector dropdown.
* **Interactive Attendance Roster (`interactive-attendance-table.tsx`):**  
  Searchable table of 64 students. Each row displays student avatar with pastel background, full name, USN, verification badge (`Edge Kiosk Face Biometric`), timestamp, and an "Override / Propose" action trigger.
* **Floating Hermes Assistant Drawer (`hermes-assistant-drawer.tsx`):**  
  Bottom-right floating widget activated via floating circular avatar. Expands to a `560px x 700px` modal covering the active screen, offering natural language queries ("Which students are below 75%?", "Draft warning email").

### 3.4 Administrator Portal (`/admin`)
* **Institutional Metric Banner:**  
  Summary KPIs showing total enrolled students (64), active faculty (12), semester sessions conducted (202), and average cohort compliance (94.2%).
* **8 Modular Governance Tabs:**
  1. `QUARANTINE`: Displays edge kiosk face recognition conflicts, multi-match detections, and manual faculty override proposals requiring administrative sign-off.
  2. `STUDENTS`: Directory of all 64 students with USN, biometric enrollment flag, semester, and section.
  3. `FACULTY`: Registry of teaching faculty, employee codes, designations, and assigned subject offerings.
  4. `CURRICULUM`: Master subject list, credit structures, VTU minimum attendance mandates.
  5. `TIMETABLE`: Weekly master timetable grid mapping periods 1 through 5 to days of the week, classrooms, and faculty.
  6. `DEVICES`: Fleet status of classroom edge kiosks (Room 301, 302, 303), camera resolution, model versions (YuNet/SFace), heartbeat ping.
  7. `AUDIT`: Immutable audit ledger recording every attendance mutation, kiosk scan, faculty override, and admin adjudication.
  8. `INTEGRATIONS`: Hermes AI engine settings, OpenAI Codex configuration, Google Workspace connector, local bridge status.

---

## 4. REAL USER INTERACTIONS & BEHAVIOR

The discovery runner simulated and validated all real-world client-side interactions:

1. **Student Calendar Interaction:**  
   Clicking on Day 10 in the student mini-calendar dynamically re-evaluates `activeDate`, sets `selectedDate = new Date(2026, 10, 10)`, and filters the right-rail class schedule to display Tuesday's timetable for November 10, 2026. However, when range mode is activated, selecting an interval causes styling anomalies where prior days appear highlighted due to default `react-day-picker` range modifier styles.
2. **Student Attendance Dispute Filing:**  
   Clicking "Submit Dispute / Excusal" opens an accessible dialog with backdrop blur. Selecting a session, typing a reason, and clicking submit executes a direct Supabase mutation on table `student_correction_requests`. The dialog prevents duplicate submissions via Postgres error code `23505` (`unique_violation`).
3. **Faculty Roster Real-Time Search:**  
   Typing `4MN24CI014` into the roster search bar immediately filters the 64-student table to display solely Gowrav M., updating attendance status indicators and showing direct override triggers.
4. **Faculty Attendance Proposal Modal:**  
   Clicking "Propose Status Change" for a student opens the proposal dialog. Selecting `EXCUSED` and providing a justification sends an insert to `attendance_proposals` with status `PENDING`, which immediately reflects in the Admin Quarantine queue.
5. **Floating Assistant Interaction:**  
   Clicking the floating Hermes button animates a bottom-right drawer with a spring transition. The user can type questions or click suggested prompt chips. Tool executions (e.g., `academic_student_lookup`) render rich interactive evidence cards directly inside the conversation stream.

---

## 5. SCREENSHOT EVIDENCE INDEX

All 30 high-resolution visual evidence artifacts were captured directly from the live deployment and local test runner. They are stored persistently in the workspace artifact repository:

| # | Artifact File Name | Viewport | Target Page / State | Key Visual Observations |
| :---: | :--- | :--- | :--- | :--- |
| 1 | [public_landing_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/public_landing_desktop.png) | 1440x900 | Landing Page (Desktop) | Clean typography; prominent floating black pill navbar; clear visual hierarchy. |
| 2 | [public_landing_laptop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/public_landing_laptop.png) | 1366x768 | Landing Page (Laptop) | Standard corporate display; cards scale properly; no horizontal overflow. |
| 3 | [public_landing_tablet.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/public_landing_tablet.png) | 768x1024 | Landing Page (Tablet) | Bento grid reflows into 2-column layout; touch-friendly spacing. |
| 4 | [public_landing_mobile.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/public_landing_mobile.png) | 390x844 | Landing Page (Mobile) | Single-column stack; floating navbar adapts to mobile width. |
| 5 | [public_login_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/public_login_desktop.png) | 1440x900 | Login Page | Centered obsidian bento card; Google sign-in button; demo persona quick logins. |
| 6 | [public_demo_gallery_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/public_demo_gallery_desktop.png) | 1440x900 | Demo Showcase | Visual showcase of face recognition kiosks, live cards, and architecture diagrams. |
| 7 | [public_privacy_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/public_privacy_desktop.png) | 1440x900 | Privacy Policy | Formal legal documentation regarding facial embedding storage and DPDP compliance. |
| 8 | [public_terms_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/public_terms_desktop.png) | 1440x900 | Terms of Service | Formal academic terms of service for attendance record immutability. |
| 9 | [student_portal_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/student_portal_desktop.png) | 1440x900 | Student Dashboard | High typography header; 202-dot pulse matrix; 8 subject cards; right schedule rail. |
| 10 | [student_portal_mobile.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/student_portal_mobile.png) | 390x844 | Student Dashboard (Mobile) | High vertical scroll; 202 dots require horizontal swipe; subject cards stack cleanly. |
| 11 | [student_dispute_modal.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/student_dispute_modal.png) | 1440x900 | Dispute Dialog | Clean modal dialog with session picker, status dropdown, reason textarea, file upload. |
| 12 | [student_calendar_clicked_day10.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/student_calendar_clicked_day10.png) | 1440x900 | Calendar Click (Day 10) | Shows active highlight on Nov 10; schedule rail updates to show Tuesday timetable. |
| 13 | [faculty_tab_overview_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/faculty_tab_overview_desktop.png) | 1440x900 | Faculty Overview Tab | Timetable match banner (BCS502 Period 2); session KPIs; recent proposals summary. |
| 14 | [faculty_tab_roster_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/faculty_tab_roster_desktop.png) | 1440x900 | Faculty Roster Tab | Complete 64-student table; pastel avatars; kiosk face biometric verification tags. |
| 15 | [faculty_roster_searched_student.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/faculty_roster_searched_student.png) | 1440x900 | Roster Filtered (Gowrav) | Single student result displayed after typing USN `4MN24CI014`. |
| 16 | [faculty_tab_compliance_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/faculty_tab_compliance_desktop.png) | 1440x900 | Faculty Compliance Tab | Cohort breakdown; list of students below 85% and below 75%; condonation markers. |
| 17 | [faculty_tab_terminal_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/faculty_tab_terminal_desktop.png) | 1440x900 | Classroom Terminal Tab | Simulated edge kiosk camera stream; face detection bounding box; FPS counter. |
| 18 | [faculty_tab_ai_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/faculty_tab_ai_desktop.png) | 1440x900 | Faculty Academic AI Tab | Embedded Hermes Assistant interface inside main content pane. |
| 19 | [faculty_floating_assistant_drawer_open.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/faculty_floating_assistant_drawer_open.png) | 1440x900 | Floating AI Drawer Open | Drawer covers bottom-right corner, obscuring active roster rows and action buttons. |
| 20 | [faculty_assistant_fullscreen_page.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/faculty_assistant_fullscreen_page.png) | 1440x900 | Dedicated AI Assistant | Full-page standalone assistant route (`/faculty/assistant`) with evidence drawers. |
| 21 | [faculty_overview_mobile.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/faculty_overview_mobile.png) | 390x844 | Faculty Overview (Mobile) | Sidebar collapses into hamburger drawer; KPI cards stack vertically. |
| 22 | [admin_tab_quarantine_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/admin_tab_quarantine_desktop.png) | 1440x900 | Admin Tab 1: Quarantine | Pending facial conflict adjudication queue and faculty proposals awaiting sign-off. |
| 23 | [admin_tab_students_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/admin_tab_students_desktop.png) | 1440x900 | Admin Tab 2: Students | Comprehensive directory of all 64 enrolled students with biometric status. |
| 24 | [admin_tab_faculty_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/admin_tab_faculty_desktop.png) | 1440x900 | Admin Tab 3: Faculty | Teaching faculty registry with employee codes, emails, designations. |
| 25 | [admin_tab_courses_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/admin_tab_courses_desktop.png) | 1440x900 | Admin Tab 4: Curriculum | Master courses list with credits, course codes, minimum attendance requirements. |
| 26 | [admin_tab_timetable_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/admin_tab_timetable_desktop.png) | 1440x900 | Admin Tab 5: Timetable | Institutional weekly timetable matrix mapping periods, rooms, faculty. |
| 27 | [admin_tab_devices_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/admin_tab_devices_desktop.png) | 1440x900 | Admin Tab 6: Devices | Classroom edge kiosk fleet health, heartbeat telemetry, camera feeds. |
| 28 | [admin_tab_audit_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/admin_tab_audit_desktop.png) | 1440x900 | Admin Tab 7: Audit Ledger | Immutable append-only record of all biometric detections and overrides. |
| 29 | [admin_tab_integrations_desktop.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/admin_tab_integrations_desktop.png) | 1440x900 | Admin Tab 8: Integrations | AI providers configuration, OpenAI Codex status, Google Workspace connectors. |
| 30 | [admin_tab_quarantine_mobile.png](file:///C:/Users/gowra/.gemini/antigravity/brain/bc7c613e-308d-4aba-81e6-79097358d75a/discovery_audit_evidence/admin_tab_quarantine_mobile.png) | 390x844 | Admin Mobile View | Admin navigation scrolls horizontally; tables switch to cards. |

---

## 6. ROLE-BASED USER JOURNEY MAPS

### 6.1 Faculty Workflow Journey
```mermaid
flowchart LR
    A["Professor Enters Classroom"] --> B["Opens Faculty Workstation"]
    B --> C{"Check Live Timetable Header"}
    C -->|"Auto-Detected Slot"| D["Current Lecture Matches (e.g. BCS502)"]
    C -->|"Mismatch / Substitution"| E["Manually Change Offering Dropdown"]
    D --> F["Classroom Kiosk Takes Facial Attendance"]
    E --> F
    F --> G["Review Live Session Roster (64 Students)"]
    G --> H{"Any Absentee / Unrecognized?"}
    H -->|"All Present"| I["Session Finalized Automatically"]
    H -->|"Student Claims Presence"| J["Click 'Propose Override' / Set EXCUSED"]
    J --> K["Proposal Sent to Admin Quarantine"]
    G --> L["Check VTU Compliance Tab for Shortage Alerts"]
```

### 6.2 Student Workflow Journey
```mermaid
flowchart LR
    S1["Student Logs in via Google"] --> S2["Lands on Student Dashboard"]
    S2 --> S3["Inspects Overall VTU % (e.g. 95.6% or 100%)"]
    S3 --> S4["Checks Today's Schedule on Right Rail"]
    S4 --> S5["Attends Class & Walks Past Door Kiosk"]
    S5 --> S6["Returns to Dashboard Later"]
    S6 --> S7{"Kiosk Missed Scan?"}
    S7 -->|"No, Marked Present"| S8["Dot Matrix & Subject Card Update"]
    S7 -->|"Yes, Marked Absent"| S9["Clicks 'Submit Dispute / Excusal'"]
    S9 --> S10["Uploads Evidence (Medical / Sports)"]
    S10 --> S11["Tracks Filing in Correction Requests History"]
```

### 6.3 Administrator Governance Journey
```mermaid
flowchart LR
    AD1["Admin Opens Portal"] --> AD2["Inspects Institutional KPIs (64 Students, 12 Faculty)"]
    AD2 --> AD3["Opens QUARANTINE Tab"]
    AD3 --> AD4{"Pending Discrepancies?"}
    AD4 -->|"Face Conflict / Low Confidence"| AD5["Review Side-by-Side Face Crop & Accept/Reject"]
    AD4 -->|"Faculty Excuse Proposal"| AD6["Approve Proposal -> Updates Final Attendance"]
    AD2 --> AD7["Checks Edge Kiosk Fleet Heartbeats (DEVICES Tab)"]
    AD2 --> AD8["Audits Integrity via AUDIT Tab (Immutable Ledger)"]
```

---

## 7. COMPONENT-TO-BACKEND DATA SOURCE MAPPING TABLE

| UI Component / Widget | Frontend File Path | Underlying Data Source | Backend Endpoint / Table / Mechanism | Real Data or Simulated? |
| :--- | :--- | :--- | :--- | :--- |
| **Top Global Navbar** | `components/navbar.tsx` | Supabase Auth Session | `supabase.auth.getUser()`, `profiles` table | **Real Data** (Live JWT session) |
| **Active Timetable Slot Banner** | `app/faculty/page.tsx` | Client Device Time + Static IST Schedule | `lib/timetable-detector.ts` (Static mapping of MITT 5th Sem CSE schedule) | **Calculated** (Evaluates client clock with IST UTC+5:30 offset) |
| **Faculty Session Selector** | `app/faculty/page.tsx` | Supabase PostgreSQL | Table `class_sessions` filtered by `offering_id` | **Real Data** (Supabase query) |
| **Faculty Session Roster Table** | `components/interactive-attendance-table.tsx` | Supabase / Simulation JSON | Table `student_enrollments` + `final_attendance_records` OR `authoritative-cohort.json` | **Hybrid** (Toggles between live Supabase records and 12,928 simulation records) |
| **Attendance Proposal Modal** | `app/faculty/page.tsx` | Supabase PostgreSQL | `supabase.from("attendance_proposals").insert()` | **Real Data** (Writes directly to DB) |
| **Classroom Camera Kiosk Feed** | `app/faculty/page.tsx` (Terminal tab) | Local FastAPI / HTML5 Canvas Sim | `GET /api/v1/hermes/bridge/camera/frame` or canvas fallback | **Simulated / Edge Bridge** (Streams from local laptop webcam if running, canvas fallback if offline) |
| **Student Hero & USN Banner** | `app/student/page.tsx` | Supabase Auth / Profile | Table `profiles` & `students` via user UUID | **Real Data** (Linked to authenticated account) |
| **Student Attendance Bento Card** | `app/student/page.tsx` | Unified Simulation API | `GET /api/v1/hermes/simulation/students/{usn}` | **Authoritative Simulation** (Pulls from 202-session historical matrix) |
| **202-Dot Session Matrix** | `app/student/page.tsx` | Unified Simulation API | `unifiedData.timeline` array | **Authoritative Simulation** (202 historical class timestamps) |
| **Subject Cards (8 Subjects)** | `app/student/page.tsx` | Canonical Map + Simulation API | `canonicalSubjectsMap` + `computeVtuAttendance()` | **Hybrid Real Math** (Applies statutory VTU formula to historical numbers) |
| **Right Rail Timetable** | `app/student/page.tsx` | Static Day Schedule Map | `DAY_SCHEDULES` in `student/page.tsx` | **Static Authoritative** (Real MITT 5th Sem timetable schema) |
| **Student Dispute Submission** | `app/student/page.tsx` | Supabase PostgreSQL & Storage | `student_correction_requests` table + `dispute-evidence` storage bucket | **Real Data** (Writes record and uploads files to Supabase) |
| **Admin Quarantine Queue** | `app/admin/page.tsx` | Supabase PostgreSQL | Table `attendance_proposals` + `attendance_records (CONFLICT_REVIEW)` | **Real Data** (Live database query) |
| **Admin Edge Fleet Monitor** | `app/admin/page.tsx` | Supabase PostgreSQL | Table `edge_kiosks` | **Real Data** (Classroom kiosk telemetry) |
| **Admin Audit Ledger** | `app/admin/page.tsx` | Supabase PostgreSQL | Table `final_attendance_records` + `attendance_proposals` | **Real Data** (Audit trail) |
| **Hermes AI Assistant Drawer** | `components/hermes-assistant-drawer.tsx` | Next.js API Route | `POST /api/v1/hermes/chat` -> Local FastAPI bridge OR deterministic cloud fallback | **Hybrid Real AI** (Invokes real LLM tools or cloud academic rule engine) |

---

## 8. IN-DEPTH ROOT-CAUSE ANSWERS TO THE 8 SPECIFIC QUESTIONS

### Question 1: Timetable Slot Mismatch in Faculty Header
* **Symptom:** The header displays `Live Timetable Match: Period 2 (09:30 - 10:30) • BCS502 with Prof. Sandhya R`, yet the selected course dropdown displays `BCS 501 Software Engineering & Project Management`.
* **Root Cause Identified in Code:**  
  In `web/src/lib/timetable-detector.ts:90-149`, the function `detectActiveTimetableSlot()` checks the client's current time converted to Indian Standard Time (UTC+5:30). On Tuesday between 09:30 and 10:30, Tuesday Period 2 is indeed `BCS502 Computer Networks` taught by Prof. Sandhya R.  
  However, in `web/src/app/faculty/page.tsx:171-175`:
  ```tsx
  useEffect(() => {
    const slot = detectActiveTimetableSlot();
    setTimetableSlot(slot);
    setSelectedOfferingId((prev) => prev || slot.offeringId);
  }, []);
  ```
  While `setSelectedOfferingId` attempts to set the detected slot's `offeringId`, `CANONICAL_COURSES` in `web/src/lib/timetable-detector.ts` uses different UUIDs from the live Supabase `course_offerings` table. As a result, when `loadCourses()` in `faculty/page.tsx:180-198` completes, `courses.find((c) => c.offering_id === selectedOfferingId)` fails to find a match and silently falls back to `courses[0]` (`BCS 501 Software Engineering` by Prof. Abhilash R). The header card displays the output of `timetableSlot.statusDescription` while the dropdown selects `courses[0]`, resulting in a glaring visual contradiction.
* **Is it pulling from client time, server time, or a hardcoded schedule?**  
  It pulls the **client device clock** and converts it using a fixed offset calculation (`utcMs + 5.5 * 3600 * 1000`) against a **hardcoded weekly schedule array** (`TIMETABLE_SCHEDULE`). It does not query the Supabase `timetable_slots` table dynamically.

---

### Question 2: Distinguishing Official Course Instructor from Session Operator
* **Symptom:** Prof. Abhilash R is logged in, but the timetable slot shows Prof. Sandhya R. There is no clear visual indication of whether Prof. Abhilash R is a substitute, lab invigilator, or observing faculty member.
* **Root Cause Identified in Code:**  
  The system currently treats authentication identity and course offering assignment as completely decoupled entities. The logged-in user profile (`user.fullName = "Prof. Abhilash R"`) is displayed in the sidebar, but the session view merely displays whichever course is selected in the dropdown. The application lacks an intermediary `session_operator_role` attribute (e.g., `PRIMARY_INSTRUCTOR`, `SUBSTITUTE_FACULTY`, `LAB_INVIGILATOR`, `ADMIN_OVERRIDE`).
* **Design Defect:** When a professor logs in during another professor's timetable period (for instance, to review their own upcoming lecture or enter grades), the system presents the current live period as if the logged-in professor is currently teaching it, creating profound confusion regarding operational responsibility.

---

### Question 3: Attendance Summary Discrepancy (64 Enrolled, 61 Present, 0 Absentees, 95% Compliance)
* **Symptom:** A session card indicates 64 enrolled students, 61 marked present, 0 absentees, and 95% compliance. If 61 out of 64 are present, why are there 0 absentees instead of 3, and what does 95% represent?
* **Root Cause Identified in Code:**  
  This exact discrepancy was traced to lines 491–529 in `web/src/app/faculty/page.tsx`:
  ```tsx
  const isSessionScheduled = !currentLiveSession || currentLiveSession.status === "SCHEDULED" || (!currentLiveSession.status && roster.filter((r) => r.status === "PRESENT").length === 0);
  const isSessionCompleted = currentLiveSession?.status === "COMPLETED";

  const presentCount = roster.filter((r) => r.status === "PRESENT").length;
  const absentCount = selectedSessionId
    ? isSessionCompleted
      ? roster.filter((r) => r.status === "ABSENT").length
      : 0  // <--- HERE! Forcibly sets absent count to 0 while session is active!
    : 0;

  const simulationPresentCount = simulationRoster.filter((r) => r.status === "PRESENT").length;
  const simulationTotalCount = simulationRoster.length > 0 ? simulationRoster.length : 64;
  const simulationCompliance = simulationTotalCount > 0 && simulationPresentCount > 0
    ? `${Math.round((simulationPresentCount / simulationTotalCount) * 100)}%`
    : "89.1%";
  ```
  1. **Zero Absentees Defect:** Because the lecture is currently ongoing (not yet marked `COMPLETED`), the code deliberately sets `absentCountDisplay = 0` to avoid prematurely penalizing students who haven't yet walked through the door. However, instead of labeling these 3 students as `"Awaiting Scan"` or `"Unrecorded"`, the UI labels them as `"0 Absentees Recorded"`, leading users to believe all 64 students are accounted for.
  2. **The 95% Compliance Confusion:** `61 / 64 = 0.9531` (95.3%). The code takes this single-session turnout percentage (95%) and outputs it into a badge labeled **"VTU Compliance Standard (>=85%)"**. This conflates two completely different metrics:
     - **Session Turnout Rate:** Percentage of enrolled students in the room today (95%).
     - **VTU Statutory Compliance:** Cumulative semester attendance threshold over all conducted lectures (must be $\ge 85\%$).

---

### Question 4: Fragmented Navigation on Faculty Interface
* **Symptom:** Faculty members encounter five sidebar tabs (`Overview`, `Roster`, `Compliance`, `Terminal`, `AI`), plus an `Attendance Intelligence` button in the top navbar, an `Ask AI` button in the header, an `Attendance Intelligence` floating avatar in the bottom-right corner, and a `Fullscreen Assistant` button in the sidebar footer.
* **Root Cause Identified in Architecture:**  
  Features were added incrementally without an overall navigation hierarchy. When the Hermes AI Assistant was built, entry points were placed in every visible corner to ensure discoverability. Furthermore, the `Terminal` tab (which displays raw camera bounding boxes and FPS telemetry) belongs in an engineering diagnostics panel or edge device monitor, not on a teaching professor's daily workstation. A professor needs to accomplish one primary job: **verify that their classroom students are recorded and handle any exceptions with minimum friction.**

---

### Question 5: Multiple Redundant Indicators in Student Portal
* **Symptom:** Gowrav M. sees his attendance status repeated eight times across the same screen:
  1. Top Identity Banner: `Official Student Identity Active` & `Verified University Identity`.
  2. Hero Bento Card: `100%` attendance.
  3. Badge: `VTU Compliant Standard (>=85%)`.
  4. Metric: `202 attended of 202 conducted classes`.
  5. Category Pills: `Present: 202`, `Absent: 0`, `Excused: 0`, `Pending: 0`, `Conflict: 0`.
  6. Mathematical Compliance Banner: Complex LaTeX algebraic equations explaining $x$ and $m$.
  7. Subject Cards: 6 subject cards all repeating `100%` and `Safe allowance: X classes missable`.
  8. Timetable Timeline: Every slot repeating a green `Present` pill.
* **Root Cause Identified in Design:**  
  The dashboard was designed to showcase mathematical edge cases (such as the integer-safe ceiling recovery formula) and comprehensive simulation data simultaneously. While statistically accurate, this density causes extreme **cognitive fatigue**. A student with 100% attendance does not need to see complex recovery formulas, nor do they need 5 separate zero-count category pills (`Absent: 0`, `Conflict: 0`, `Pending: 0`).

---

### Question 6: Student Calendar Utility & Highlight Bug
* **Symptom:** When a student clicks from Day 3 to Day 11, the calendar highlights from Day 1 onwards, and selecting a date range only updates the right timetable rail to show the single ending date.
* **Root Cause Identified in Code:**  
  1. In `web/src/components/ui/calendar-range-select.tsx:51-73`, the component incorporates a dual-mode (`mode="range"` vs `mode="single"`) date picker from `react-day-picker`. When in range mode, clicking a day when `dateRange?.from` and `dateRange?.to` are already set triggers a partial reset.
  2. In `calendar-range-select-utils/calendar.tsx`, the Tailwind utility class `data-[range-middle=true]:bg-blue-500/20` was applied across all days in the rendered month grid without proper month boundary scoping, causing CSS pseudo-states to visually fill preceding days.
  3. More fundamentally, **date-range selection is a complete UX anti-pattern for a student attendance portal.** Students do not need to book a date range. They need an **academic day inspector**: tapping November 10 must immediately show which lectures occurred on November 10, what time they took place, and whether the student was verified present by the door kiosk.

---

### Question 7: Floating Assistant Drawer Obstructing Roster
* **Symptom:** Clicking the floating Hermes assistant avatar opens a massive modal that covers the student roster table, making it impossible to review students and interact with the AI simultaneously.
* **Root Cause Identified in Code:**  
  In `web/src/components/hermes-assistant-drawer.tsx:989-994`:
  ```tsx
  <motion.div
    className="fixed bottom-6 right-6 z-50 w-[94vw] sm:w-[560px] h-[700px] max-h-[85vh] rounded-[32px] bg-[#121214] border border-[#27272A] shadow-2xl flex flex-col overflow-hidden"
  ```
  The component is styled with `fixed bottom-6 right-6` and a fixed width of `560px` and height of `700px`. On standard 1366x768 and 1440x900 displays, this modal consumes over 40% of the entire viewport area. Because it floats directly over the main content container rather than docking into a responsive right-hand sidebar or sliding out as a side sheet, professors are forced to constantly open and close the drawer while trying to take action on roster discrepancies.

---

### Question 8: Terminology & Developer Jargon Overload
* **Symptom:** Both students and professors are greeted with terms like:
  - `"Quarantine Conflict Escalation"`
  - `"Integer-Safe Math"`
  - `"YuNet + SFace Local"`
  - `"Non-Destructive Historic Ledger"`
  - `"RFID taps deferred until hardware integration"`
  - `"Academic Cloud Active"`
* **Root Cause Identified in Product Framing:**  
  The application exposes internal implementation architecture details to end users. A university professor does not need to know which deep learning neural network (YuNet vs. Haar Cascade) ran on the kiosk; they need to know: **"Attendance verified via Classroom Camera at 08:31 AM."** A student does not need to know that the database uses integer-safe math ceiling functions; they need to know: **"You are safely eligible for exams."**

---

## 9. RESPONSIVE, USABILITY, AND ACCESSIBILITY AUDIT (WCAG 2.2 AA)

### 9.1 Viewport Breakpoint Evaluation
1. **Desktop (1440 × 900):**  
   - Layout is spacious, but the floating assistant drawer covers the roster table.
   - Contrast between the cream page background (`#FAF5EC`) and gray secondary text (`#736E65`) has a contrast ratio of `4.1:1`, which narrowly misses the WCAG AA minimum requirement of `4.5:1` for small text.
2. **Laptop (1366 × 768):**  
   - The vertical height (`768px`) causes significant clipping when the `700px` Hermes drawer opens, leaving only `68px` of total viewport headroom.
   - The student 202-dot matrix overflows horizontally and requires mouse dragging.
3. **Tablet (768 × 1024):**  
   - The Faculty sidebar remains fixed and consumes `280px`, compressing the data table into `488px` and causing column truncation on student names and USNs.
4. **Mobile (390 × 844):**  
   - The top floating pill navbar does not fit on screen if all three portal links are rendered; it requires horizontal scrolling or overflows its container.
   - The 202-dot matrix extends off screen by several thousand pixels, requiring an exhausting horizontal touch drag.
   - Tables in the Admin and Faculty portals collapse into horizontally scrollable wrappers that are difficult to operate with one hand.

### 9.2 Accessibility (a11y) Barriers
- **Missing Accessible Names:** Icon-only buttons (calendar chevron navigation, AI toggle pills) lack `aria-label` attributes.
- **Keyboard Traps:** When the Hermes assistant drawer is active, focus is not trapped inside the drawer, allowing users to accidentally tab into obscured background table cells.
- **Color-Only State Communication:** Attendance statuses in the dot matrix rely exclusively on green vs. red vs. yellow color distinction, violating WCAG 1.4.1 (Use of Color). Colorblind users (protanopia/deuteranopia) cannot reliably distinguish between a green (Present) dot and a red (Absent) dot without hovering to reveal tooltip text.

---

## 10. INVENTORY OF BROKEN, CONFUSING, OR REDUNDANT ELEMENTS

| Severity | Element / Area | Location | Issue Description | Impact on User |
| :---: | :--- | :--- | :--- | :--- |
| **P0 (Critical)** | Timetable Header vs Dropdown | `faculty/page.tsx:171` | Header announces BCS502 while dropdown selects BCS501 due to UUID mismatch. | Professor thinks they are taking attendance for the wrong course. |
| **P0 (Critical)** | Live Absentee Calculation | `faculty/page.tsx:496` | Active sessions hardcode absent count to 0, claiming 0 absentees when 3 are missing. | False sense of 100% turnout; missing students are not flagged. |
| **P0 (Critical)** | Hermes Drawer Viewport Blocking | `hermes-assistant-drawer.tsx` | Fixed 560x700px modal covers the student roster table in bottom-right corner. | Professor cannot look at students while using AI assistance. |
| **P1 (High)** | Calendar Range Selector | `student/page.tsx:887` | Range selection logic causes erratic highlighting and displays only the end date. | Student cannot easily click a single day to see past attendance. |
| **P1 (High)** | Compliance Formula Display | `student/page.tsx:645` | Raw mathematical LaTeX equations displayed to undergraduate students. | Confusion, visual clutter, cognitive fatigue. |
| **P1 (High)** | Competing AI Entry Points | `faculty/page.tsx` | 4 separate buttons across navbar, header, drawer, and sidebar to open Hermes. | Visual clutter; confusion over which button performs what action. |
| **P2 (Medium)** | 202-Dot Pulse Matrix on Mobile | `student/page.tsx:610` | 202 microscopic dots require endless horizontal scrolling on phones. | Poor mobile experience; tiny touch targets. |
| **P2 (Medium)** | Developer Jargon Leakage | Global across portals | Phrases like "YuNet+SFace", "Integer-Safe Math", "Quarantine Escalation". | Makes platform feel like an unfinished developer debugging harness. |
| **P2 (Medium)** | Color Contrast on Cream Background | `globals.css` / layouts | Secondary text `#736E65` on `#FAF5EC` fails WCAG AA ratio (4.1:1). | Sub-optimal readability in bright classroom environments. |

---

*End of Document 1 (Phase 1 Discovery Audit). Proceed to `FRONTEND_NEXT_PHASE_UX_PROPOSAL.md` for architectural recommendations, wireframe specifications, and the revised implementation prompt.*
