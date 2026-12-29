# SMART ATTENDANCE — PHASE 6.2 IMPLEMENTATION RECOMMENDATION
## Authoritative Synthesis, Data Reality, Timetable Extension & Phased Implementation Roadmap

**Project:** Smart Attendance Monitoring & Academic Intelligence Platform  
**Target Environments:** Production Web (`smart-attendance-ops-one.vercel.app`), Local Edge Workstation, Supabase PostgreSQL, SQLite Engine  
**Current Academic System Date:** November 17, 2026 (Tuesday)  
**Timezone:** `Asia/Kolkata` (IST = UTC+05:30)  
**Auditor Persona:** Principal Academic Systems Architect & Engineering Lead  
**Document Classification:** Final Phase 6.2 Synthesis & Implementation Specification (Deliverable 5)

---

## 1. RECONCILIATION SUMMARY: OLD VS. CORRECTED BASELINE

Following the project owner's authoritative guidance and derived mathematically from the official timetable:

| Parameter | Old Preliminary Discovery | Corrected Reconciled Baseline | Mathematical & Policy Basis |
| :--- | :---: | :---: | :--- |
| **Historical Period** | Sep 1 – Nov 17, 2026 | **Sep 1 – Nov 17, 2026** | 78 calendar days total |
| **Calendar Weekdays** | 56 days | **56 days** | 11 Mon, 12 Tue, 11 Wed, 11 Thu, 11 Fri |
| **Weekend Days** | 22 days | **22 days** | Saturday and Sunday (No regular theory) |
| **Excluded Weekday Holidays** | 8 days | **5 days** | Sep 4, 8, 17, 25 restored; Nov 10 (Deepavali) excluded. |
| **Net Teaching Working Days** | 48 days | **51 days** | $56 - 5 = \mathbf{51}$ days ($+3$ net teaching days). |
| **Total Theoretical Slots** | 230 slots | **234 slots** | $11(5) + 12(3) + 11(5) + 11(4) + 11(4) = \mathbf{234}$. |
| **Holiday Cancelled Slots** | 16 slots | **20 slots** | Exactly 20 slots cancelled across 5 holidays. |
| **Conducted Theory Sessions** | 202 sessions | **214 sessions** | $234 - 20 = \mathbf{214 \text{ conducted sessions}}$. |
| **Total Cohort Attendance Records**| 12,928 records | **13,696 records** | $214 \text{ sessions} \times 64 \text{ students} = \mathbf{13,696}$ ($+768$ records). |
| **Enrolled Cohort Size** | 64 students | **64 students** | 1 repeater (`4MN23CI042`), 59 regular (skipping 010 & 035), 4 lateral. |
| **Supabase Cloud Current State** | 173 sessions / 11,072 recs | **173 sessions / 11,072 recs** | Terminates at Nov 6, 2026. Needs sync. |
| **Missing Historical Sessions (to 202)** | 29 sessions / 1,856 recs | **29 sessions / 1,856 recs** | Nov 7 – Nov 17 missing from Supabase Cloud. |
| **Full Historical Sync (to 214)** | N/A | **41 sessions / 2,624 recs** | 29 Nov sessions $+ 15$ restored days $- 3$ Nov 10 sessions. |
| **Upcoming Horizon (Nov 18–Dec 17)**| 89 scheduled sessions | **89 scheduled sessions** | 21 teaching weekdays, 1 holiday (Nov 27 Kanakadasa Jayanti). |
| **Cumulative Term Total by Dec 17** | 291 sessions | **303 sessions** | **214 conducted + 89 planned** (Not 303 conducted). |

---

## 2. PER-SUBJECT SCHEDULE RECONCILIATION

The complete date-period-subject matrix was generated across all 56 weekdays and 5 general holidays without manual adjustments:

| Course Code | Canonical Subject Title | Faculty | Weekly Slots | Planned Slots (56 Weekdays) | Cancelled Slots (5 Holidays) | Net Conducted Sessions | Cohort Records ($N \times 64$) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **BAI515A** | Unix System Programming | Mamatha N B | 4 | 44 | 4 | **40** | 2,560 |
| **BCS 501** | Software Engineering & Project Management | Prof. Abhilash R | 4 | 45 | 4 | **41** | 2,624 |
| **BCS502** | Computer Networks | Prof. Sandhya R | 4 | 45 | 5 | **40** | 2,560 |
| **BCS503** | Theory of Computation | Prof. Shreenidhi N Koppal | 4 | 45 | 3 | **42** | 2,688 |
| **BCS508** | Environmental Studies and E-waste | Prof. Kusma R | 2 | 22 | 2 | **20** | 1,280 |
| **BRMK557** | Research Methodology and IPR | Prof. Gowthami CN | 3 | 33 | 2 | **31** | 1,984 |
| **TOTALS** | **5th Semester Theory Core** | **6 Staff** | **21** | **234** | **20** | **214** | **13,696** |

---

## 3. EXACT 64-STUDENT ROSTER RECONCILIATION

Inspection of [`authoritative-cohort.json`](file:///d:/mini-project/web/src/lib/authoritative-cohort.json) confirms exactly **64 enrolled students**:
- **1 Repeater Student:** `4MN23CI042` (Student 01)
- **59 Regular Batch Students (Range 001–061):**  
  The numerical range 1 to 61 contains 61 numbers. Exactly **2 numbers are unassigned/excluded**:
  - `4MN24CI010` (Unassigned / Not enrolled in Section 5A)
  - `4MN24CI035` (Unassigned / Not enrolled in Section 5A)  
  Thus, $61 - 2 = \mathbf{59 \text{ regular students}}$ enrolled.
- **4 Lateral Entry Students:**  
  `4MN25CI400` (Student 60), `4MN25CI401` (Student 61), `4MN25CI404` (Student 62), `4MN25CI405` (Student 63).
- **Total Cohort Size:** $1 + 59 + 4 = \mathbf{64 \text{ students}}$.

---

## 4. DATA PROVENANCE & PRECEDENCE MATRIX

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

### Precedence Architecture in `v_attendance_unified`:
- **Precedence Rank 1 (Adjudicated Live Records):** `final_attendance_records`  
  Contains genuine biometric door kiosk recognitions, teacher manual overrides, and system absence finalizations. Holds immutable highest precedence.
- **Precedence Rank 2 (Historical Term Dataset):** `demo_simulated_attendance`  
  Reconstructed historical sessions (Sep 1 – Nov 17). Provides complete date-wise rows matching official IA-1 percentages.
- **Deduplication Enforcement:**  
  The unified view queries with `ROW_NUMBER() OVER (PARTITION BY session_id, student_id ORDER BY precedence_rank ASC) as rnk WHERE rnk = 1`.  
  *Result:* Syncing historical records to `demo_simulated_attendance` can **NEVER** overwrite or displace `final_attendance_records`.

---

## 5. TIMESTAMP CORRECTNESS & LATE-ARRIVAL RULES

1. **Separation of Concerns:** Scheduled period start (`08:30:00 IST`) is a fixed timetable boundary. Genuine check-in timestamp (`check_in_time`) is an authentic physical kiosk recognition instant.
2. **Timezone-Aware Latency Calculation:**
   - Scheduled start: `scheduled_start_ist = datetime.fromisoformat(f"{session_date}T{start_time}+05:30")`
   - Kiosk scan: `check_in_ist = datetime.fromisoformat(check_in_time).astimezone(ZoneInfo("Asia/Kolkata"))`
   - Latency: $\Delta t = (\text{check\_in\_ist} - \text{scheduled\_start\_ist}).\text{total\_seconds}()$
3. **Prohibition:** Never compare raw UTC time strings directly against local timetable TIME columns.
4. **Configurable Grace Period:** Applied only after confirming institutional policy (defaults to 0 minutes for strict audits).
5. **Historical Integrity:** Historical reconstructed records have `check_in_time = NULL` and must be excluded from late-arrival queries.

---

## 6. CLOUD-SUPABASE SYNCHRONIZATION PLAN

### 6.1 Synchronization Scope & Reconciliation Counts
- **Current Cloud State:** Supabase Cloud holds 173 sessions up to November 6 ($11,072$ records).
- **Target Reconciled Baseline:** 214 sessions ($13,696$ records).
- **Synchronization Delta:** **41 net new sessions** ($2,624$ student records):
  - $+15$ sessions from the 4 restored working days (Sept 4, 8, 17, 25).
  - $-3$ sessions cancelled for Deepavali (Nov 10).
  - $+29$ sessions from the November 7–17 window.
  - Net: $15 - 3 + 29 = \mathbf{41 \text{ sessions}}$ ($41 \times 64 = \mathbf{2,624 \text{ student records}}$).

### 6.2 Duplicate Protection & Overwrite Prevention
- Sessions use `INSERT INTO demo_simulated_sessions ... ON CONFLICT (id) DO UPDATE SET ...`
- Attendance records use `INSERT INTO demo_simulated_attendance ... ON CONFLICT (id) DO NOTHING`
- Genuine live kiosk records in `final_attendance_records` reside in a separate table and take Precedence Rank 1 in `v_attendance_unified`, ensuring zero risk of data loss.

---

## 7. FUTURE TIMETABLE HORIZON VERIFICATION (NOV 18 – DEC 17, 2026)

- **Planning Window:** November 18, 2026 (Wednesday) to December 17, 2026 (Thursday).
- **Parameters:** 30 calendar days, 22 weekdays, 8 weekend days, 1 holiday (**Nov 27 Kanakadasa Jayanti**), 21 teaching weekdays.
- **Sessions:** Exactly **89 scheduled sessions** matching the official weekly periods.
- **Lifecycle Rule:** All 89 future sessions are initialized with `status = 'SCHEDULED'`, `record_origin = 'TIMETABLE_SCHEDULE'`, and **0 student attendance records** ($\text{Future Records} \equiv 0$).
- **Full Term Cumulative Total:** Reported strictly as **303 sessions (214 conducted + 89 planned)**.

---

## 8. RECOMMENDED PHASED IMPLEMENTATION ORDER

```mermaid
flowchart TD
    subgraph P1["Phase 1: Cloud & Local Data Alignment (P0)"]
        D1["Generate reconciled 214 historical sessions dataset"]
        D2["Generate 89 scheduled future sessions through Dec 17"]
        D3["Apply reconciled SQL to Supabase Cloud & SQLite"]
    end

    subgraph P2["Phase 2: Hermes MCP & Query Engine (P1)"]
        H1["Add course_code to do_get_student_attendance_timeline"]
        H2["Fix Path typecast in do_get_course_attendance_analysis"]
        H3["Implement timezone-aware do_get_late_arrivals(date, session_id)"]
        H4["Auto-resolve period indices in do_compare_attendance_periods"]
        H5["Extend default query horizon to 2026-12-17"]
    end

    subgraph P3["Phase 3: Student Portal Overhaul (P0)"]
        S1["Remove 200+ green dots matrix -> Elegant Subject Health Card"]
        S2["Replace Range Selector with 1-Tap Academic Calendar"]
        S3["Show Holiday Badges on Calendar (e.g. Nov 10 Deepavali)"]
        S4["Replace LaTeX formulas with plain-English buffer advice"]
        S5["Clean identity banner and elevate Today Schedule to top"]
    end

    subgraph P4["Phase 4: Faculty Workstation Streamlining (P0)"]
        F1["Auto-bind course dropdown to active timetable slot"]
        F2["Fix '0 Absentees' -> 'X Awaiting Check-In'"]
        F3["Disambiguate session turnout from VTU compliance"]
        F4["Dock Hermes Assistant to slide-out sheet"]
    end

    subgraph P5["Phase 5: Administrator Portal & Polish (P1)"]
        A1["Consolidate 8 tabs into 4 governance pillars"]
        A2["Remove internal developer jargon across all portals"]
        A3["Verify navbar contrast and scrolling across all viewports"]
    end

    P1 --> P2
    P2 --> P3
    P3 --> P4
    P4 --> P5
```

---

## 9. UPDATED ACCEPTANCE TEST SUITE

| Test ID | Domain | Action / Query | Expected Reconciled Behavior |
| :---: | :--- | :--- | :--- |
| **AT-01** | Historical Baseline | Query total conducted sessions for Sept 1 – Nov 17 | Exactly **214 conducted sessions** returned across SQLite, Supabase, and JSON. |
| **AT-02** | Holiday Policy | Query attendance on Nov 10, 2026 | Returns **0 sessions** (Deepavali Karnataka General Holiday). |
| **AT-03** | Restored Days | Query attendance on Sept 4, 8, 17, 25 | All 4 dates contain active timetable sessions and student attendance. |
| **AT-04** | Cohort Roster | Count distinct students in database | Exactly **64 verified students** (59 regular, 1 repeater, 4 lateral; 010 and 035 unassigned). |
| **AT-05** | Future Horizon | Query sessions for Nov 18 – Dec 17 | Exactly **89 scheduled sessions** with `status = 'SCHEDULED'` and **0 attendance records**. Total reported as 303 (214 conducted + 89 planned). |
| **AT-06** | Student Portal | Inspect Gowrav M.'s dashboard | Displays 100% attendance (214/214), no green dots matrix, plain-English buffer ("Safe to miss up to 32 classes"). |
| **AT-07** | Student Calendar | Click Nov 10 on Student Calendar | Displays "Institutional Holiday — Deepavali (No Classes Conducted)" without errors. |
| **AT-08** | Faculty Dropdown | Open `/faculty` during Period 2 | Dropdown auto-selects `BCS502 Computer Networks` matching Period 2 banner. |
| **AT-09** | Faculty Absentee KPI | View active lecture (61/64 present) | KPI displays "61 Present", "3 Awaiting Arrival", "Turnout: 95.3%". |
| **AT-10** | Hermes Timeline MCP | Call `do_get_student_attendance_timeline("4MN24CI014", "BCS502")` | Returns 40 Computer Networks records without HTTP 400. |
| **AT-11** | Hermes Late Arrivals | Call `do_get_late_arrivals("2026-11-08")` | Compares full timezone-aware timestamps in `Asia/Kolkata` and correctly flags late check-ins. |

---

## 10. STRICT PRE-IMPLEMENTATION STOP GATE

> [!IMPORTANT]
> **GOVERNANCE STOP GATE:**  
> All 5 Phase 6.2 audit reports are fully synchronized and mathematically reconciled.  
> **NO code edits, database imports, SQL execution, Git commits, or Vercel deployments will occur until the project owner explicitly approves this plan.**

---

*End of Document 5 (Phase 6.2 Implementation Recommendation).*
