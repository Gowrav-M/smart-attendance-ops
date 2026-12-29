# SMART ATTENDANCE — RECONCILED DATE-WISE, TIME-WISE & SUBJECT-WISE ATTENDANCE AUDIT
## Phase 6.2 Pre-Implementation Reconciliation & Ground-Truth Baseline

**Project:** Smart Attendance Monitoring & Academic Intelligence Platform  
**Target Environments:** Production Web (`smart-attendance-ops-one.vercel.app`), Local Edge Workstation, Supabase PostgreSQL, SQLite Engine  
**Current Academic System Date:** November 17, 2026 (Tuesday)  
**Timezone:** `Asia/Kolkata` (IST = UTC+05:30)  
**Auditor Persona:** Principal Academic Database Architect & Attendance Systems Analyst  
**Document Status:** Reconciled Pre-Implementation Audit (Supersedes Preliminary Discovery)

---

## 1. RECONCILIATION SUMMARY: OLD VS. CORRECTED VALUES

Following the project owner's authoritative guidance and verified against the official MITT academic timetable:
1. **Weekday Calendar Verified:** September 1 – November 17, 2026 comprises exactly **56 weekdays**:
   - 11 Mondays, 12 Tuesdays (Sep 1 and Nov 17 are both Tuesdays), 11 Wednesdays, 11 Thursdays, 11 Fridays.
2. **Restored Working Days:** September 4, 8, 17, and 25 are treated as **regular teaching working days** with scheduled timetable lectures conducted as normal.
3. **General Holidays Excluded:** Exactly 5 official weekday Karnataka State General Holidays are excluded:
   - Sep 14 (Mon), Oct 2 (Fri), Oct 20 (Tue), Oct 21 (Wed), and Nov 10 (Tue - Deepavali).
4. **Timetable Slots & Conducted Counts:**
   - Monday (11 days $\times 5$ slots = 55): 1 holiday (Sep 14) cancelled 5 $\longrightarrow$ **50 conducted sessions**
   - Tuesday (12 days $\times 3$ slots = 36): 2 holidays (Oct 20, Nov 10) cancelled 6 $\longrightarrow$ **30 conducted sessions**
   - Wednesday (11 days $\times 5$ slots = 55): 1 holiday (Oct 21) cancelled 5 $\longrightarrow$ **50 conducted sessions**
   - Thursday (11 days $\times 4$ slots = 44): 0 holidays $\longrightarrow$ **44 conducted sessions**
   - Friday (11 days $\times 4$ slots = 44): 1 holiday (Oct 2) cancelled 4 $\longrightarrow$ **40 conducted sessions**
   - **Theoretical Slots Before Holidays:** **234 slots**
   - **Cancelled Slots (Holidays):** **20 slots**
   - **Expected Conducted Sessions:** **214 conducted sessions** ($234 - 20 = 214$)

### Summary Comparison Table: Old Preliminary Discovery vs. Corrected Reconciled Baseline

| Metric | Preliminary Discovery (Old) | Corrected Reconciled Baseline | Reason for Variance / Mathematical Basis |
| :--- | :---: | :---: | :--- |
| **Total Calendar Days (Sep 1 – Nov 17)** | 78 | **78** | Unchanged |
| **Total Weekdays (Mon – Fri)** | 56 | **56** | 11 Mon, 12 Tue, 11 Wed, 11 Thu, 11 Fri |
| **Weekend Days (Sat – Sun)** | 22 | **22** | Unchanged (No regular theory classes) |
| **Excluded Weekday Holidays** | 8 days | **5 days** | Sep 4, 8, 17, 25 restored; Nov 10 (Deepavali) excluded. |
| **Net Teaching Working Days** | 48 days | **51 days** | $56 - 5 = \mathbf{51}$ teaching days ($+3$ net days). |
| **Total Theoretical Slots** | 230 slots | **234 slots** | Correct day-of-week multiplier ($55 + 36 + 55 + 44 + 44$). |
| **Holiday Cancelled Slots** | 16 slots | **20 slots** | Exactly 20 slots across the 5 general holidays. |
| **Total Conducted Theory Sessions** | 202 sessions | **214 sessions** | $234 - 20 = \mathbf{214 \text{ conducted sessions}}$. |
| **Total Cohort Student Records** | 12,928 records | **13,696 records** | $214 \text{ sessions} \times 64 \text{ students} = \mathbf{13,696}$ ($+768$ records). |
| **Verified Cohort Membership** | 64 students | **64 students** | 1 repeater, 59 regular (skipping 010 & 035), 4 lateral. |
| **Supabase Cloud Current State** | 173 sessions / 11,072 recs | **173 sessions / 11,072 recs** | Missing 41 sessions (to reach 214) or 29 sessions (to reach 202). |
| **Planning Horizon (Nov 18–Dec 17)**| 89 scheduled sessions | **89 scheduled sessions** | 21 teaching weekdays, 1 holiday (Nov 27 Kanakadasa Jayanti). |
| **Cumulative Term Total by Dec 17** | 291 sessions | **303 sessions** | **214 conducted + 89 planned** (Not 303 conducted). |

---

## 2. THE THREE ATTENDANCE LEVELS & TEMPORAL INTEGRITY

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        THREE-TIER ATTENDANCE HIERARCHY                                 │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ LEVEL A: SEMESTER-LEVEL VTU COMPLIANCE                                                 │
│ • Conducted Sessions per Subject (41 SE, 40 CN, 42 ToC, 40 USP, 31 RM, 20 EV)          │
│ • Attended Classes (e.g. 214/214 for Gowrav M., variable for cohort)                   │
│ • Unexcused Absences vs. Approved Excusals (Medical / OD / Sports)                     │
│ • Cumulative VTU Compliance Percentage (Statutory Minimum: 85.0%, Condonation: 75.0%)   │
│ • Consecutive Recovery Classes Required vs. Safe Missable Margin                       │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ LEVEL B: SESSION-LEVEL ACADEMIC TIMETABLE EVENTS                                       │
│ • Exact Academic Date (YYYY-MM-DD) & Verified Period Index (Period 1 to 5)             │
│ • Subject Code & Title (BCS 501, BCS502, BCS503, BAI515A, BRMK557, BCS508)            │
│ • Assigned Course Instructor vs. Actual Session Operator (Primary vs. Substitute)      │
│ • Classroom (CSE-502 / Room 302) & Section (5A)                                        │
│ • Scheduled Period Window (e.g. Period 1: 08:30–09:30, Period 3: 11:00–12:00 IST)      │
│ • Session Status: SCHEDULED -> IN_PROGRESS -> COMPLETED                                │
│ • Enrolled Roster (64 students) & Finalization Audit Timestamp                         │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ LEVEL C: INDIVIDUAL BIOMETRIC CHECK-IN TIMESTAMPS                                      │
│ • Student Identity: Full Name, Verified USN (4MN24CI014), Department, Section          │
│ • Actual Physical Arrival Instant (e.g. 2026-11-08T13:53:51.144311+00:00 UTC)         │
│ • Punctuality Classification: ON_TIME vs. LATE (Timezone-aware comparison vs IST slot) │
│ • Verification Modality: Kiosk Face Biometric (YuNet+SFace), RFID, Manual Override     │
│ • Match Confidence Score (e.g. 0.9247) & Cryptographic Device UUID                    │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### Critical Separation: Scheduled Lecture Time vs. Check-In Timestamp
- **Scheduled Lecture Time:** A fixed property of the academic timetable slot (e.g., `08:30:00 IST` to `09:30:00 IST`). It is identical for all 64 enrolled students.
- **Individual Check-In Instant:** A distinct physical event recorded only when an active door kiosk recognizes a student (e.g., `2026-11-08T13:53:51.144311+00:00`).
- **Resolution of Historical Contradictions:**
  - Historical workbook imports or simulated records must **never** be presented as authentic physical kiosk events.
  - In `v_attendance_unified`, historical records have `check_in_time = NULL` or `verification_method = 'HISTORICAL_LEDGER'`.
  - Authentic arrival seconds exist strictly for live door kiosk records in `final_attendance_records`.

### Punctuality & Late-Arrival Query Correctness Rules:
1. **Full Timezone-Aware Comparison:**  
   To determine if an arrival is late, construct the scheduled start instant in `Asia/Kolkata` (IST = UTC+05:30):
   $$\text{scheduled\_start\_ist} = \text{datetime.fromisoformat}(f"\{\text{session\_date}\}T\{\text{start\_time}\}+05:30")$$
   Convert the recorded kiosk check-in timestamp (`check_in_time`) to `Asia/Kolkata`:
   $$\text{check\_in\_ist} = \text{check\_in\_dt.astimezone}(\text{ZoneInfo}("Asia/Kolkata"))$$
   Calculate latency:
   $$\Delta t = (\text{check\_in\_ist} - \text{scheduled\_start\_ist}).\text{total\_seconds}()$$
2. **Prohibition of Raw UTC vs. Local Time Comparisons:**  
   Never compare raw UTC clock strings (e.g., `13:53:51`) directly against local timetable TIME columns (e.g., `08:30:00`).
3. **Configurable Grace Period:**  
   A student is classified as `LATE` if $\Delta t > (\text{grace\_period\_minutes} \times 60)$. The grace period is configurable (default 0 minutes for strict audits, or 5 minutes upon confirmed institutional policy).
4. **Historical Guard:**  
   Late-arrival queries must automatically exclude records where `check_in_time IS NULL`.

---

## 3. AUDIT OF ALL DATABASE TABLES & DATA SOURCES (12 CRITERIA)

| Source Name & Storage Engine | Date Range | Total Sessions | Total Records | Students & USNs | Has Session Times? | Has Genuine Check-in? | Finalization State | True Academic Provenance |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **SQLite `demo_simulated_sessions/att`** | Sep 1 – Nov 17 | 202 *(to become 214)* | 12,928 *(to become 13,696)* | 64 verified USNs | Yes (Official Timetable) | No (Simulated Jitter) | All COMPLETED | Reconstructed Historical Simulation |
| **Supabase `demo_simulated_sessions/att`** | Sep 1 – Nov 06 | 173 | 11,072 | 64 verified USNs | Yes (Official Timetable) | No (Simulated Jitter) | All COMPLETED | Reconstructed Simulation (Missing Nov 7–17) |
| **SQLite `attendance_records`** | Sep 1 – Oct 30 | ~140 | 8,830 | 60 verified USNs | Yes (Period Index) | No (Period Start Used) | Approved Imports | Historical Lecturer Workbook Import |
| **SQLite `aggregate_summaries`** | Sep 1 – Oct 15 | N/A | 384 | 64 verified USNs | No (Totals Only) | No | Approved IA-1 | Official 1st IA Aggregate Report |
| **Supabase `final_attendance_records`** | Nov 01 – Nov 08 | 8 | 5 | 3 students | Yes | **Yes (Genuine Kiosk)** | 2 COMPLETED, 1 IN_PROGRESS | Live Biometric Kiosk Scans |
| **Static `demo-simulation-data.json`** | Sep 1 – Nov 17 | 202 | 12,928 | 64 verified USNs | Yes (Official Timetable) | No (Simulated Jitter) | Bundled Cache | Reconstructed Historical Simulation |

---

## 4. RECONCILIATION OF LIVE-CAMERA ENTRIES: 10 SQLITE VS. 5 FINAL_ATTENDANCE_RECORDS

A cross-table query was executed to determine whether the 10 entries in `attendance_records` (`provenance = 'LIVE_CAMERA_ATTENDANCE'`) and the 5 records in `final_attendance_records` are duplicates or distinct events:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        LIVE-CAMERA RECONCILIATION ARCHITECTURE                         │
├──────────────────────────────────────────┬─────────────────────────────────────────────┤
│ LOCAL EDGE OPERATIONAL LEDGER            │ ADJUDICATED CLOUD FINAL RECORDS             │
│ Table: attendance_records (10 rows)      │ Table: final_attendance_records (5 rows)     │
│ • Local kiosk recognition events         │ • Cloud-synchronized authoritative records  │
│ • 10 scans of Gowrav M. (4MN24CI014)     │ • 1 absence finalization (Priya Sharma)     │
│ • Dates: Nov 8, 11, 12, 14, 2026         │ • 3 teacher manual overrides (Nov 1, Nov 3) │
│ • Channels: FACE_BIOMETRIC, LIVENESS     │ • 1 authentic biometric kiosk scan (Nov 8)  │
└──────────────────────────────────────────┴─────────────────────────────────────────────┘
```

### Exact Findings:
1. **They are DISTINCT architectural tiers, not duplicate rows.**
2. **`attendance_records` (10 rows):** Represents the raw local camera capture stream managed by `app/services/attendance_recorder.py`. When a face is matched at the laptop camera/kiosk, a raw event is logged. All 10 entries belong to Gowrav M. (`4MN24CI014`) from test kiosk runs on Nov 8, 11, 12, and 14 (e.g., event `064748ca` on Nov 12 with snapshot `data\scans\attendance_4MN24CI014_1794497507.jpg`).
3. **`final_attendance_records` (5 rows):** Represents the formal adjudicated cloud attendance table. It contains:
   - Record 1: Priya Sharma (`1MS21CS045`), Nov 1, `SYSTEM_ABSENCE_FINALIZATION`
   - Records 2 & 3: Gaurav M. (`1MS21CS001`), Nov 3, `TEACHER_MANUAL_OVERRIDE`
   - Record 4: Gowrav M. (`4MN24CI014`), Nov 3, `TEACHER_MANUAL_OVERRIDE`
   - Record 5: Gowrav M. (`4MN24CI014`), Nov 8 at `13:53:51.144311+00:00`, `FACE_MATCH_WITH_LIVENESS`, `device_id = 66d1d05f-42ef-4623-8b35-b2debfcf0985`, `event_id = evt-test-92279845`.
4. **Resolution in Unified View:** In `v_attendance_unified`, `final_attendance_records` is queried with **Precedence Rank 1**, while simulated/historical records are queried with **Precedence Rank 2**. The raw edge logging table `attendance_records` is not directly unioned into `v_attendance_unified`, which prevents double-counting.

---

## 5. EXACT 64-STUDENT ROSTER RECONCILIATION

Inspection of [`authoritative-cohort.json`](file:///d:/mini-project/web/src/lib/authoritative-cohort.json) confirms exactly **64 enrolled students**:
- **1 Repeater Student:** `4MN23CI042` (Student 01)
- **59 Regular Batch Students (Range 001–061):**  
  The numerical range 1 to 61 contains 61 numbers. Exactly **2 numbers are unassigned/excluded**:
  - `4MN24CI010` (Unassigned / Not enrolled in Section 5A)
  - `4MN24CI035` (Unassigned / Not enrolled in Section 5A)  
  Thus, $61 - 2 = \mathbf{59 \text{ regular students}}$ enrolled.
- **4 Lateral Entry Students:**  
  `4MN25CI400` (Student 60), `4MN25CI401` (Student 61), `4MN25CI404` (Student 62), `4MN25CI405` (Student 63). (Note: `402` and `403` are not enrolled in Section 5A).
- **Total Cohort Size:** $1 + 59 + 4 = \mathbf{64 \text{ students}}$.

### Complete Canonical Roster (64 Students):
```
01. 4MN23CI042 - Student 01           33. 4MN24CI033 - Student 32
02. 4MN24CI001 - Student 02          34. 4MN24CI034 - Student 33
03. 4MN24CI002 - Student 03                   35. 4MN24CI036 - Student 34
04. 4MN24CI003 - Student 04                36. 4MN24CI037 - Student 35
05. 4MN24CI004 - Student 05             37. 4MN24CI038 - Student 36
06. 4MN24CI005 - Student 06                 38. 4MN24CI039 - Student 37
07. 4MN24CI006 - Student 07           39. 4MN24CI040 - Student 38
08. 4MN24CI007 - Student 08              40. 4MN24CI041 - Student 39
09. 4MN24CI008 - Student 09            41. 4MN24CI042 - Student 40
10. 4MN24CI009 - Student 10              42. 4MN24CI043 - Student 41
11. 4MN24CI011 - Student 11           43. 4MN24CI044 - Student 42
12. 4MN24CI012 - Student 12                 44. 4MN24CI045 - Student 43
13. 4MN24CI013 - Student 13            45. 4MN24CI046 - Student 44
14. 4MN24CI014 - GOWRAV M                46. 4MN24CI047 - Student 45
15. 4MN24CI015 - Student 14      47. 4MN24CI048 - Student 46
16. 4MN24CI016 - Student 15               48. 4MN24CI049 - Student 47
17. 4MN24CI017 - Student 16               49. 4MN24CI050 - Student 48
18. 4MN24CI018 - Student 17               50. 4MN24CI051 - Student 49
19. 4MN24CI019 - Student 18             51. 4MN24CI052 - Student 50
20. 4MN24CI020 - Student 19         52. 4MN24CI053 - Student 51
21. 4MN24CI021 - Student 20             53. 4MN24CI054 - Student 52
22. 4MN24CI022 - Student 21              54. 4MN24CI055 - Student 53
23. 4MN24CI023 - Student 22              55. 4MN24CI056 - Student 54
24. 4MN24CI024 - Student 23             56. 4MN24CI057 - Student 55
25. 4MN24CI025 - Student 24         57. 4MN24CI058 - Student 56
26. 4MN24CI026 - Student 25                58. 4MN24CI059 - Student 57
27. 4MN24CI027 - Student 26                 59. 4MN24CI060 - Student 58
28. 4MN24CI028 - Student 27        60. 4MN24CI061 - Student 59
29. 4MN24CI029 - Student 28         61. 4MN25CI400 - Student 60
30. 4MN24CI030 - Student 29               62. 4MN25CI401 - Student 61
31. 4MN24CI031 - Student 30             63. 4MN25CI404 - Student 62
32. 4MN24CI032 - Student 31                 64. 4MN25CI405 - Student 63
```

---

*End of Reconciled Document 1 (Attendance Date, Time & Coverage Audit).*
