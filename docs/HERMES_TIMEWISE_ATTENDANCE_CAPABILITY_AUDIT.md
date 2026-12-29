# SMART ATTENDANCE — HERMES ATTENDANCE INTELLIGENCE CAPABILITY AUDIT
## Real Query Engine & MCP Tool Evaluation Across 20 Faculty Natural-Language Queries

**Project:** Smart Attendance Monitoring & Academic Intelligence Platform  
**Target Environments:** Production Web (`smart-attendance-ops-one.vercel.app`), Local Edge Workstation, Hermes AI MCP Engine  
**Current Academic System Date:** November 17, 2026 (Tuesday)  
**Timezone:** `Asia/Kolkata` (IST = UTC+05:30)  
**Auditor Persona:** Senior AI Systems Engineer & Academic Database Architect  
**Document Classification:** Hermes MCP Tools & Natural Language Query Capability Audit (Phase 6.2 Deliverable 3)

---

## 1. HERMES QUERY ENGINE ARCHITECTURE OVERVIEW

The Hermes Academic Intelligence engine operates through a dual-channel architecture:
1. **Model Context Protocol (MCP) Server (`app/services/hermes/mcp_server.py`):**  
   Exposes 30 specialized academic tools over STDIO / FastMCP to the Hermes Agent. Tools query `v_attendance_unified` and `v_sessions_unified` via the shared `AttendanceQueryEngine` in `app/services/hermes/attendance_query_service.py`.
2. **Next.js Cloud & Local Bridge Fallback (`web/src/lib/hermes/chat-handler.ts`):**  
   Intercepts `POST /api/v1/hermes/chat`. If the local laptop Python bridge (`http://127.0.0.1:8000`) is offline, it provides deterministic cloud responses using `lib/authoritative-cohort.json` and `v_attendance_unified`.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        HERMES ATTENDANCE INTELLIGENCE FLOW                             │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ Faculty Natural Language Query (e.g. "Who arrived late in Computer Networks today?")  │
│                                           │                                            │
│                                           ▼                                            │
│                   parse_natural_date_query() & resolve_subject_terms()                 │
│                                           │                                            │
│                     ┌─────────────────────┴─────────────────────┐                      │
│                     ▼                                           ▼                      │
│        [Cloud Supabase PostgREST]                    [Local SQLite Engine]             │
│         public.v_attendance_unified                   data/attendance.db               │
│         public.v_sessions_unified                     (Offline Stale Fallback)         │
│                     │                                           │                      │
│                     └─────────────────────┬─────────────────────┘                      │
│                                           ▼                                            │
│               AttendanceQueryEngine.execute_query() [Exact Row-Set Math]               │
│                                           │                                            │
│        ┌──────────────────────────────────┴──────────────────────────────────┐         │
│        ▼                                                                     ▼         │
│ Summary & Breakdown Metrics                                         Granular Records   │
│ • Conducted Sessions (214 Term Total)                               • Student USN/Name │
│ • Present / Absent / Excused Counts                                 • Normalized Status│
│ • Distinct Absent Students vs. Absence Events                       • True Check-In    │
│ • Safe Missable Margin / Recovery Classes                           • Biometric Device │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. TIMESTAMP CORRECTNESS & TIMEZONE-AWARE QUERY RULES

### 2.1 Scheduled Slot vs. Actual Check-In Separation
- **Scheduled Lecture Slot:** A fixed timetable boundary (e.g., Period 1: `08:30:00` to `09:30:00 IST`). It is identical for all 64 enrolled students.
- **Genuine Biometric Check-In Instant:** The actual physical instant recorded by an active edge kiosk camera when a student is recognized (e.g., `2026-11-08T13:53:51.144311+00:00`).

### 2.2 Timezone-Aware Comparison for Punctuality & Late Arrivals
To prevent erroneous comparisons between raw UTC timestamps and local timetable clock times:
1. **Combine Session Date & Scheduled IST Time:**
   ```python
   scheduled_start_ist = datetime.fromisoformat(f"{session_date}T{start_time}+05:30")
   ```
2. **Convert Check-In Instant to `Asia/Kolkata`:**
   ```python
   check_in_dt = datetime.fromisoformat(check_in_time)
   check_in_ist = check_in_dt.astimezone(ZoneInfo("Asia/Kolkata"))
   ```
3. **Calculate Latency:**
   ```python
   delta_seconds = (check_in_ist - scheduled_start_ist).total_seconds()
   ```
4. **Prohibition of Raw String Comparisons:**  
   Never compare raw UTC clock strings (e.g., `13:53:51`) directly against local timetable TIME columns (e.g., `08:30:00`).
5. **Configurable Institutional Grace Period:**  
   A student is classified as `LATE` if:
   $$\text{delta\_seconds} > (\text{grace\_period\_minutes} \times 60)$$
   The grace period defaults to `0` minutes for strict audit inspection, and is configurable upon confirmation of institutional policy (e.g., 5-minute bell tolerance).
6. **Historical Data Guard:**  
   Historical reconstructed records have `check_in_time = NULL` or `verification_method = 'HISTORICAL_LEDGER'`. They must be excluded from late-arrival queries with an explicit disclosure:  
   *"Arrival timestamps were not recorded prior to kiosk hardware deployment in November 2026."*

---

## 3. SYSTEMATIC EVALUATION OF THE 20 CORE FACULTY QUESTIONS

### Category A: Student-Specific Queries

#### Question 1: "Show Gowrav M's attendance for Computer Networks."
- **Tool Exists?** Yes: `do_get_student_attendance_timeline(student_id, start_date, end_date)`.
- **Database Queried:** `public.v_attendance_unified` filtered by `student_usn = '4MN24CI014'` and `subject_code ILIKE '%BCS502%'`.
- **Individual Records Returned?** Yes. All 40 conducted sessions of Computer Networks are retrieved.
- **Missing Fields:** None. Returns `session_date`, `start_time`, `status`, `check_in_time`, `verification_method`.
- **Reliability:** **Signature Defect in `mcp_server.py:1269`.** The tool lacks an explicit `course_code` parameter. Callers must filter via `AttendanceQueryEngine.execute_query(student_usn='4MN24CI014', subject_term='BCS502')`.

#### Question 2: "On November 10, what time did Gowrav enter the classroom?"
- **Tool Exists?** Yes: `AttendanceQueryEngine.execute_query(start_date='2026-11-10', end_date='2026-11-10', student_usn='4MN24CI014')`.
- **Database Queried:** `v_attendance_unified` and institutional holiday calendar.
- **Academic Reality:** **November 10, 2026 was Deepavali (Official Karnataka State General Holiday).** Zero classes were conducted on this date.
- **Hermes Behavior:** Hermes must recognize the state holiday and respond:
  > *"No attendance records exist for November 10, 2026 because the college was closed for Deepavali (Karnataka General Holiday). No lectures were conducted."*

#### Question 3: "Show all classes attended by USN 4MN24CI014 between November 1 and November 15."
- **Tool Exists?** Yes: `do_get_attendance_between_dates(start_date='2026-11-01', end_date='2026-11-15')`.
- **Database Queried:** `v_attendance_unified`.
- **Individual Records Returned?** Yes. Returns all 37 conducted sessions across the 6 subjects in that 15-day window.
- **Reliability:** High. Correctly filters by USN, respects date bounds, and groups by subject.

#### Question 4: "Show Gowrav's complete attendance timeline for all six subjects."
- **Tool Exists?** Yes: `do_get_student_attendance_timeline('4MN24CI014', '2026-09-01', '2026-11-17')`.
- **Database Queried:** `v_attendance_unified`.
- **Individual Records Returned?** Yes. Full 214-session chronological timeline (100% attendance).
- **Reliability:** Reliable in local SQLite (214 records). On Cloud Supabase, returns 173 records due to November 6 sync lag.

---

### Category B: Date-Specific Queries

#### Question 5: "Who was absent on November 5?"
- **Tool Exists?** Yes: `do_get_attendance_by_date(date='2026-11-05')`.
- **Database Queried:** `v_attendance_unified` and `v_sessions_unified`.
- **Individual Records Returned?** Yes. On November 5 (Thursday), 4 sessions were conducted (SE, RM, ToC, ToC).
- **Reliability:** High. Distinct absent students are cleanly distinguished from total absence events.

#### Question 6: "Who was present in the 9:30 AM lecture on November 5?"
- **Tool Exists?** Yes: `do_get_attendance_by_time_slot(date='2026-11-05', time_slot='09:30:00')`.
- **Database Queried:** `v_attendance_unified` joined with `v_sessions_unified`.
- **Individual Records Returned?** Yes. Identifies Period 2 (`BRMK557 Research Methodology`, 09:30–10:30) and lists present students.
- **Reliability:** High.

#### Question 7: "Show all attendance records on November 12."
- **Tool Exists?** Yes: `do_get_attendance_by_date(date='2026-11-12')`.
- **Database Queried:** `v_attendance_unified`.
- **Individual Records Returned?** Yes in local SQLite (256 individual records across 4 sessions for 64 students).
- **Reliability:** Reliable on local engine.

#### Question 8: "Who entered after the scheduled class start time?"
- **Tool Exists?** **NO STANDALONE TOOL EXISTS.**
- **Database Queried:** N/A (Requires timezone-aware timestamp comparison).
- **Requirement:** Implement `do_get_late_arrivals(date, course_code, tolerance_minutes)`.

---

### Category C: Subject-Specific Queries

#### Question 9: "Who was unexcused absent in ToC during the second week of October?"
- **Tool Exists?** Yes: `do_get_subject_absence_analysis(course_code='ToC', query_expression='second week of October')`.
- **Database Queried:** `v_attendance_unified`.
- **Individual Records Returned?** Yes. Natural date parser converts *"second week of October"* to `2026-10-05` to `2026-10-11`. Subject alias resolver maps `ToC` to `BCS503`.
- **Reliability:** Very High.

#### Question 10: "Show every student present in BCS502 on November 13."
- **Tool Exists?** Yes: `AttendanceQueryEngine.execute_query(start_date='2026-11-13', end_date='2026-11-13', subject_term='BCS502', attendance_status='PRESENT')`.
- **Database Queried:** `v_attendance_unified`.
- **Individual Records Returned?** Yes (in local SQLite: 61 present students).
- **Reliability:** High on local SQLite; pending sync on Supabase Cloud.

#### Question 11: "Compare Computer Networks and Theory of Computation attendance."
- **Tool Exists?** Yes: `do_get_course_attendance_analysis` called for each course.
- **Database Queried:** `v_attendance_unified` grouped by `subject_code`.
- **Reliability:** **Minor Bug in MCP wrapper.** `do_get_course_attendance_analysis` expects `db_path` as a `Path` object; when passed a string, it raises `'str' object has no attribute 'exists'`. Direct `AttendanceQueryEngine` calls execute cleanly.

#### Question 12: "How many lectures were conducted for Software Engineering in November?"
- **Tool Exists?** Yes: `AttendanceQueryEngine.execute_query(start_date='2026-11-01', end_date='2026-11-30', subject_term='BCS 501')`.
- **Database Queried:** `v_sessions_unified`.
- **Individual Records Returned?** Returns 10 conducted sessions (Nov 1 to Nov 17) on local SQLite.
- **Reliability:** High.

---

### Category D: Time-Specific Queries

#### Question 13: "Who checked in between 9:30 AM and 10:30 AM?"
- **Tool Exists?** Yes: `do_get_attendance_by_time_slot(date, '09:30:00')`.
- **Database Queried:** `v_attendance_unified`.
- **Individual Records Returned?** Yes. Matches Period 2 sessions across dates.
- **Reliability:** High for scheduled slot matching; limited for arbitrary non-period time windows.

#### Question 14: "How many students arrived late?"
- **Tool Exists?** **NO TOOL.** (See Section 2 and 4).
- **Requirement:** Implement `do_get_late_arrivals`.

#### Question 15: "Show students whose actual check-in occurred after scheduled start time."
- **Tool Exists?** **NO TOOL.** (See Section 2 and 4).
- **Requirement:** Implement `do_get_late_arrivals`.

#### Question 16: "Compare attendance for Period 1 versus Period 2."
- **Tool Exists?** Yes: `do_compare_attendance_periods(date_range, period1_start, period1_end, period2_start, period2_end)`.
- **Database Queried:** `v_attendance_unified`.
- **Reliability:** Requires 4 explicit time strings (`08:30`, `09:30`, etc.). Needs auto-lookup when passed period indices (`"1"`, `"2"`).

---

### Category E: Range-Based Queries

#### Question 17: "Who was absent during the previous week?"
- **Tool Exists?** Yes: `parse_natural_date_query("last week")` + `execute_query(attendance_status="ABSENT")`.
- **Database Queried:** `v_attendance_unified`.
- **Individual Records Returned?** Yes.
- **Reliability:** High.

#### Question 18: "Compare November 2–6 with November 9–13."
- **Tool Exists?** Yes: Running `execute_query` for each date range.
- **Database Queried:** `v_attendance_unified`.
- **Individual Records Returned?** Yes:
  - Week 10 (Nov 2–6): 20 sessions conducted (all 5 weekdays were teaching days).
  - Week 11 (Nov 9–13): 17 sessions conducted (Nov 10 was Deepavali holiday: Mon 4, Tue 0, Wed 5, Thu 4, Fri 4 = 17 sessions).
- **Reliability:** High on local SQLite.

#### Question 19: "Show all subject-wise attendance between September 1 and November 17."
- **Tool Exists?** Yes: `AttendanceQueryEngine.execute_query(start_date='2026-09-01', end_date='2026-11-17')`.
- **Database Queried:** `v_attendance_unified` and `v_sessions_unified`.
- **Individual Records Returned?** Yes. Returns full 214 sessions, 13,696 records, and subject breakdown across all 6 courses.
- **Reliability:** High on local SQLite.

#### Question 20: "Show upcoming classes through December 17."
- **Tool Exists?** Query engine supports future dates, but **89 FUTURE SESSIONS ARE PENDING SEED IN DATABASE**.
- **Database Queried:** `v_sessions_unified`.
- **Requirement:** Phase 6.2 implementation must seed the 89 scheduled sessions through December 17 with `status = 'SCHEDULED'` and zero attendance records.

---

## 4. MCP TOOL DEFECT FIX SPECIFICATIONS & ACCEPTANCE TESTS

### Defect 1: `do_get_student_attendance_timeline` Missing Course Code Parameter
- **Location:** `app/services/hermes/mcp_server.py:1269`
- **Fix:** Add `course_code: str | None = None` to function signature and forward to `AttendanceQueryEngine.execute_query`.
- **Acceptance Test:** Execute `do_get_student_attendance_timeline("4MN24CI014", course_code="BCS502")`. Returns exactly 40 records for Computer Networks without raising HTTP 400.

### Defect 2: String vs. Path Typecast in `do_get_course_attendance_analysis`
- **Location:** `app/services/hermes/mcp_server.py:1290`
- **Fix:** Normalize `db_path = Path(db_path) if isinstance(db_path, str) else db_path`.
- **Acceptance Test:** Execute `do_get_course_attendance_analysis("BCS502", db_path="data/attendance.db")`. Succeeds without attribute error.

### Defect 3: Dedicated Late-Arrivals Tool
- **Fix:** Implement `do_get_late_arrivals(date: str, course_code: str | None = None, grace_period_minutes: int = 0, db_path: Path | str | None = None)` utilizing full timezone-aware timestamp comparison.
- **Acceptance Test:** Execute `do_get_late_arrivals("2026-11-08", grace_period_minutes=0)`. Correctly compares `check_in_ist` against `scheduled_start_ist` and lists students arriving after scheduled start.

### Defect 4: Period Index Lookup in `do_compare_attendance_periods`
- **Location:** `app/services/hermes/mcp_server.py:1330`
- **Fix:** Add automatic timetable period lookup dictionary (`"1"` $\longrightarrow$ `08:30–09:30`, `"2"` $\longrightarrow$ `09:30–10:30`, `"3"` $\longrightarrow$ `11:00–12:00`, etc.).
- **Acceptance Test:** Execute `do_compare_attendance_periods("2026-11-01 to 2026-11-15", period1="1", period2="2")`. Executes cleanly with integer strings.

### Defect 5: Default Query Horizon Cutoff
- **Location:** `app/services/hermes/attendance_query_service.py:18`
- **Fix:** Extend default query horizon to `2026-12-17`.
- **Acceptance Test:** Calling query engine without date bounds sets `end_date = "2026-12-17"`.

---

*End of Reconciled Document 3 (Hermes Timewise Attendance Capability Audit).*
