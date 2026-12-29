# SMART ATTENDANCE — RECONCILED HISTORICAL & FUTURE SESSION DATA PLAN
## Subject-Wise Historical Coverage (Sept 1 – Nov 17) & Timetable Planning Horizon (Nov 18 – Dec 17, 2026)

**Project:** Smart Attendance Monitoring & Academic Intelligence Platform  
**Target Environments:** Production Web (`smart-attendance-ops-one.vercel.app`), Local Edge Workstation, Supabase PostgreSQL, SQLite Engine  
**Current Academic System Date:** November 17, 2026 (Tuesday)  
**Timezone:** `Asia/Kolkata` (IST = UTC+05:30)  
**Auditor Persona:** Senior Academic Database Architect & Timetable Systems Analyst  
**Document Classification:** Reconciled Historical Attendance & Horizon Extension Specification (Phase 6.2 Deliverable 2)

---

## 1. RECONCILED HISTORICAL COVERAGE (SEPTEMBER 1, 2026 – NOVEMBER 17, 2026)

### 1.1 Academic Term Parameters & Weekday Calculations

The term parameters for September 1 to November 17, 2026 (78 calendar days) are derived with mathematical rigor:
- **Total Calendar Days:** 78 days
- **Total Weekend Days (Saturday/Sunday):** 22 days (No regular theory classes scheduled)
- **Total Possible Weekdays (Monday–Friday):** **56 days**
  - **Mondays (11 days):** Sep 7, 14, 21, 28; Oct 5, 12, 19, 26; Nov 2, 9, 16
  - **Tuesdays (12 days):** Sep 1, 8, 15, 22, 29; Oct 6, 13, 20, 27; Nov 3, 10, 17 *(Sep 1 and Nov 17 are both Tuesdays)*
  - **Wednesdays (11 days):** Sep 2, 9, 16, 23, 30; Oct 7, 14, 21, 28; Nov 4, 11
  - **Thursdays (11 days):** Sep 3, 10, 17, 24; Oct 1, 8, 15, 22, 29; Nov 5, 12
  - **Fridays (11 days):** Sep 4, 11, 18, 25; Oct 2, 9, 16, 23, 30; Nov 6, 13

#### Holiday Policy & Restored Working Days:
- **Working Days Restored per Owner Instruction:** September 4, September 8, September 17, and September 25 are treated as **regular working days** with scheduled classes conducted as normal.
- **Weekday General Holidays Excluded (5 days):** September 14, October 2, October 20, October 21, and November 10 (Deepavali).
- **Net Teaching Working Days:** $56 - 5 = \mathbf{51 \text{ days}}$.

---

### 1.2 Weekday Timetable Slots, Cancelled Slots & Conducted Sessions

The official timetable allocates weekly theory slots: Monday 5, Tuesday 3, Wednesday 5, Thursday 4, and Friday 4 (Total 21 slots/week).

| Day of Week | Total Weekdays in Window | Theory Slots per Day | Total Planned Slots | General Holidays in Window | Slots Cancelled by Holidays | Net Conducted Sessions |
| :--- | :---: | :---: | :---: | :--- | :---: | :---: |
| **Monday** | 11 | 5 | 55 | Sep 14 (Ganesh Chaturthi) | 5 | **50** |
| **Tuesday** | 12 | 3 | 36 | Oct 20 (Mahanavami) & Nov 10 (Deepavali) | 6 | **30** |
| **Wednesday**| 11 | 5 | 55 | Oct 21 (Vijayadashami) | 5 | **50** |
| **Thursday** | 11 | 4 | 44 | *(None)* | 0 | **44** |
| **Friday** | 11 | 4 | 44 | Oct 2 (Gandhi Jayanti) | 4 | **40** |
| **TOTALS** | **56** | **21** | **234** | **5 General Holidays** | **20** | **214** |

$$\text{Conducted Sessions} = \text{Planned Slots (234)} - \text{Holiday Cancelled Slots (20)} = \mathbf{214 \text{ sessions}}$$
$$\text{Total Student Records} = 214 \text{ sessions} \times 64 \text{ students} = \mathbf{13,696 \text{ records}}$$

---

### 1.3 Per-Subject Schedule Reconciliation (Canonical 6 Courses)

Every scheduled slot is derived directly from the date-period-subject matrix without manual adjustments:

| Course Code | Subject Title | Assigned Faculty | Timetable Weekly Slots | Planned Slots (56 Weekdays) | Cancelled Slots (5 Holidays) | Net Conducted Sessions | Cohort Size | Total Historical Records |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **BAI515A** | Unix System Programming | Mamatha N B (MNB) | 4 | 44 | 4 | **40** | 64 | 2,560 |
| **BCS 501** | Software Engineering & Project Management | Prof. Abhilash R (AR) | 4 | 45 | 4 | **41** | 64 | 2,624 |
| **BCS502** | Computer Networks | Prof. Sandhya R (SR) | 4 | 45 | 5 | **40** | 64 | 2,560 |
| **BCS503** | Theory of Computation | Prof. Shreenidhi N Koppal (SNK) | 4 | 45 | 3 | **42** | 64 | 2,688 |
| **BCS508** | Environmental Studies and E-waste | Prof. Kusma R (KR) | 2 | 22 | 2 | **20** | 64 | 1,280 |
| **BRMK557** | Research Methodology and IPR | Prof. Gowthami CN (GCN) | 3 | 33 | 2 | **31** | 64 | 1,984 |
| **TOTALS** | **5th Semester Theory Core** | **6 Teaching Staff** | **21** | **234** | **20** | **214** | **64** | **13,696** |

#### Detailed Verification of the 20 Cancelled Slots:
1. **2026-09-14 (Monday - Ganesh Chaturthi) — 5 slots cancelled:**
   - Period 1 (08:30–09:30): `BRMK557` (Prof. Gowthami CN)
   - Period 2 (09:30–10:30): `BCS508` (Prof. Kusma R)
   - Period 3 (11:00–12:00): `BCS 501` (Prof. Abhilash R)
   - Period 4 (12:00–13:00): `BCS502` (Prof. Sandhya R)
   - Period 5 (13:45–14:35): `BAI515A` (Mamatha N B)
2. **2026-10-02 (Friday - Gandhi Jayanti) — 4 slots cancelled:**
   - Period 1 (08:30–09:30): `BCS502` (Prof. Sandhya R)
   - Period 2 (09:30–10:30): `BAI515A` (Mamatha N B)
   - Period 3 (11:00–12:00): `BCS508` (Prof. Kusma R)
   - Period 4 (12:00–13:00): `BCS503` (Prof. Shreenidhi N Koppal)
3. **2026-10-20 (Tuesday - Mahanavami) — 3 slots cancelled:**
   - Period 1 (08:30–09:30): `BCS503` (Prof. Shreenidhi N Koppal)
   - Period 2 (09:30–10:30): `BCS502` (Prof. Sandhya R)
   - Period 3 (11:00–12:00): `BCS 501` (Prof. Abhilash R)
4. **2026-10-21 (Wednesday - Vijayadashami) — 5 slots cancelled:**
   - Period 1 (08:30–09:30): `BAI515A` (Mamatha N B)
   - Period 2 (09:30–10:30): `BCS502` (Prof. Sandhya R)
   - Period 3 (11:00–12:00): `BRMK557` (Prof. Gowthami CN)
   - Period 4 (12:00–13:00): `BCS 501` (Prof. Abhilash R)
   - Period 5 (13:45–14:35): `BAI515A` (Mamatha N B)
5. **2026-11-10 (Tuesday - Deepavali) — 3 slots cancelled:**
   - Period 1 (08:30–09:30): `BCS503` (Prof. Shreenidhi N Koppal)
   - Period 2 (09:30–10:30): `BCS502` (Prof. Sandhya R)
   - Period 3 (11:00–12:00): `BCS 501` (Prof. Abhilash R)

---

### 1.4 Timetable Period Numbering & Break Recesses

The academic schedule strictly distinguishes teaching periods from institutional recesses:
- **Period 1:** `08:30 – 09:30 AM`
- **Period 2:** `09:30 – 10:30 AM`
- **TEA BREAK (Academic Recess):** `10:30 – 11:00 AM` *(Recess — NOT Period 3)*
- **Period 3:** `11:00 – 12:00 PM`
- **Period 4:** `12:00 – 01:00 PM`
- **LUNCH BREAK (Institutional Recess):** `01:00 – 01:45 PM` *(Recess — NOT a teaching period)*
- **Period 5:** `01:45 – 02:35 PM`

---

## 2. TIMETABLE PLANNING HORIZON EXTENSION (NOVEMBER 18 – DECEMBER 17, 2026)

### 2.1 Horizon Parameters & Verification
- **Planning Window:** November 18, 2026 (Wednesday) to December 17, 2026 (Thursday).
- **Total Calendar Days:** 30 days
- **Total Weekend Days (Saturday/Sunday):** 8 days
- **Total Weekdays:** 22 days
- **Karnataka State General Holidays in Window:** **1 day**
  - **November 27, 2026 (Friday):** *Kanakadasa Jayanti* (Official Karnataka General Holiday — 0 classes)
- **Net Teaching Weekdays:** **21 days**
- **Total Planned Upcoming Sessions:** **89 sessions**

---

### 2.2 Term Cumulative Session Counts (Reporting Integrity Rule)

Under academic database reporting rules, planned future sessions must be reported separately from conducted past sessions:
- **Historical Conducted Sessions (Sep 1 – Nov 17):** **214 conducted sessions**
- **Planned Upcoming Horizon Sessions (Nov 18 – Dec 17):** **89 planned sessions**
- **Cumulative Full-Term Total by Dec 17:** **303 sessions (214 conducted + 89 planned)**
  - *Reporting Rule:* Never report 303 as "303 conducted sessions".

#### Subject Breakdown of Full-Term Sessions (303 Total):
| Course Code | Subject Title | Faculty | Conducted to Nov 17 | Planned Nov 18–Dec 17 | Cumulative Term Total by Dec 17 |
| :--- | :--- | :--- | :---: | :---: | :---: |
| **BCS 501** | Software Engineering & Project Management | Prof. Abhilash R | 41 | 18 | **59** ($41 + 18$) |
| **BCS502** | Computer Networks | Prof. Sandhya R | 40 | 16 | **56** ($40 + 16$) |
| **BCS503** | Theory of Computation | Prof. Shreenidhi N Koppal | 42 | 17 | **59** ($42 + 17$) |
| **BAI515A** | Unix System Programming | Mamatha N B | 40 | 17 | **57** ($40 + 17$) |
| **BRMK557** | Research Methodology and IPR | Prof. Gowthami CN | 31 | 14 | **45** ($31 + 14$) |
| **BCS508** | Environmental Studies and E-waste | Prof. Kusma R | 20 | 7 | **27** ($20 + 7$) |
| **TOTALS** | **5th Semester Theory Core** | | **214** | **89** | **303** ($214 + 89$) |

---

### 2.3 Strict Lifecycle & Integrity Rules for Future Sessions

1. **Rule 1: Status Initialization:**  
   Every future session between November 18 and December 17, 2026 must be initialized with:
   - `session_status = 'SCHEDULED'`
   - `record_origin = 'TIMETABLE_SCHEDULE'`
2. **Rule 2: Absolute Prohibition of Future Attendance Records:**  
   Under no circumstances shall any future `PRESENT`, `ABSENT`, or `EXCUSED` student attendance record be created prior to the actual occurrence of the class. 
   $$\text{Future Attendance Records Count} \equiv 0$$
3. **Rule 3: Real-Time Progression:**  
   Only when calendar time advances and the lecture is physically conducted does the door kiosk record arrival scans, transitioning the session to `IN_PROGRESS` and subsequently `COMPLETED`.

---

*End of Reconciled Document 2 (Historical & Future Session Data Plan).*
