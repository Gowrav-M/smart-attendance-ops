# Official College Identity & Academic Source Master Report

**Institution:** VTU Affiliated Engineering College  
**Department:** Computer Science & Engineering (Artificial Intelligence / Information Technology)  
**Academic Year:** 2026–2027  
**Academic Term:** 5th Semester (Section A)  
**Database Reference:** `smart-attendance-platform` (`ncltsecnaxetotcjuddj`, AWS Mumbai)  
**Date:** November 2, 2026  

---

## 1. Student Identity & Email Convention

### 1.1 College Email Standard
The college **does not issue `.edu` or `.edu.in` domain email addresses** to students.  
Official student Google accounts are provisioned under the standard Gmail domain following an authoritative institutional naming formula:

$$\text{Student Email} = \text{LOWER}(\text{USN}) + \text{"@gmail.com"}$$

### 1.2 Canonical Student Profile
- **Full Legal Name:** Gowrav M.
- **University Seat Number (USN):** `4MN24CI014`
- **Canonical Student Email:** `student014@example.edu`
- **Current Academic Standing:** 5th Semester, Section A, Department of Computer Science & Engineering
- **Database UUID:** `25fb581e-5d1a-438e-8b84-16c701947e2c`
- **Isolated Testing Identity:** `ops@institution.example.edu` (Used exclusively during early prototyping; queued for identity unlinking via Supabase `linkIdentity`).

---

## 2. Official 5th Semester Subject Master Data

All subjects from the confirmed 2026–2027 timetable are seeded in `public.subjects` under department `d75131c5-78e1-4091-aaff-2b8521b9d19f`.

| Sl. No. | Subject Code | Subject Name | Credits | Min Attendance | Primary Faculty In-Charge | Status in Database |
|---|---|---|---|---|---|---|
| 1 | **BCS 501** | Software Engineering & Project Management | 4 | 85.0% | Prof. Sandhya R. | `ACTIVE` |
| 2 | **BCS 503** | Computer Networks | 4 | 85.0% | Prof. Sandhya R. | `ACTIVE` |
| 3 | **BCS 503** | Theory of Computation | 4 | 85.0% | Prof. Shreenidhi N Koppal | `ACTIVE` |
| 4 | **BAIL 504** | Data Visualization Lab | 2 | 85.0% | Prof. Abhilash R / Mr. Vinay Kumar V K | `ACTIVE` |
| 5 | **BAI515A** | Unix System Programming | 3 | 85.0% | Mamatha | `ACTIVE` |
| 6 | **BAI586** | Mini Project | 2 | 85.0% | Prof. Gowthami CN / Prof. Kusma R | `ACTIVE` |
| 7 | **BRMK557** | Research Methodology and IPR | 3 | 85.0% | Prof. Kusma R | `ACTIVE` |
| 8 | **BCS508** | Environmental Studies and E-waste Management | 2 | 85.0% | Dr. Sunil C | `ACTIVE` |
| 9 | **TRAIN501** | Placement and Training | 1 | 85.0% | Training Placement Officer | `ACTIVE` |
| 10 | **BPEK559** | Physical Education (MUSIC / Sports) | 1 | 85.0% | Physical Education Director | `ACTIVE` |
| 11 | **NPTEL501** | NPTEL Videos / Self-Study MOOC | 1 | 85.0% | Self-Study Co-ordinator | `SOURCE_REVIEW_REQUIRED` (Inactive) |

### 2.1 The BCS 503 Code Disambiguation
Under the VTU scheme, code `BCS 503` is shared between *Computer Networks* and *Theory of Computation*.  
- **Schema Resolution:** Natural composite key `UNIQUE (department_id, code, name)` allows both subjects to exist in `public.subjects` with distinct UUID primary keys (`subject_id`).
- **Course Offering Disambiguation:** Each subject is linked to distinct `course_offerings`, allowing independent faculty assignment, attendance records, and VTU calculations.

---

## 3. Official Faculty Identities & Timetable Allocations

The timetable identifies 8 faculty members for Section A. Per strict project security guidelines, **faculty Gmail addresses must never be fabricated or guessed**. Full faculty account provisioning and course offering assignment is scheduled for Phase 5.3 once personal Gmail credentials are authenticated.

| Faculty Name | Designated Role | Subjects Handled | Email Status |
|---|---|---|---|
| **Prof. Sandhya R.** | Assistant Professor | `BCS 501` (SEPM), `BCS 503` (CN) | *Pending Official College Submission* |
| **Prof. Shreenidhi N Koppal** | Assistant Professor | `BCS 503` (TOC) | *Pending Official College Submission* |
| **Prof. Abhilash R.** | Assistant Professor | `BAIL 504` (Data Viz Lab) | *Pending Official College Submission* |
| **Mr. Vinay Kumar V K** | Assistant Professor / Lab Instructor | `BAIL 504` (Data Viz Lab) | *Pending Official College Submission* |
| **Mamatha** | Assistant Professor | `BAI515A` (Unix System Programming) | *Pending Official College Submission* |
| **Prof. Gowthami CN** | Assistant Professor | `BAI586` (Mini Project) | *Pending Official College Submission* |
| **Prof. Kusma R.** | Assistant Professor | `BRMK557` (RM & IPR), `BAI586` (Mini Project) | *Pending Official College Submission* |
| **Dr. Sunil C** | Associate Professor | `BCS508` (Environmental Studies) | *Pending Official College Submission* |

---

## 4. Weekly Classroom Timetable Schedule (Section A)

Timetable slots run Monday through Saturday with standard 55-minute lecture slots and 110-minute laboratory blocks.

```
+-----------+---------------+---------------+---------------+---------------+---------------+---------------+
| Day       | Period 1      | Period 2      | Period 3      | Period 4      | Period 5      | Period 6      |
|           | (09:00-09:55) | (09:55-10:50) | (11:10-12:05) | (12:05-01:00) | (01:45-02:40) | (02:40-03:35) |
+-----------+---------------+---------------+---------------+---------------+---------------+---------------+
| Monday    | BCS 501       | BCS 503 (CN)  | BAI515A       | BRMK557       | TRAIN501      | TRAIN501      |
| Tuesday   | BCS 503 (TOC) | BCS 501       | BCS 503 (CN)  | BAI515A       | BCS508        | BCS508        |
| Wednesday | BAI515A       | BCS 503 (TOC) | BCS 501       | BRMK557       | [LAB: B1-BAIL 504 / B2-BAI586]|
| Thursday  | BCS 503 (CN)  | BAI515A       | BCS 503 (TOC) | BCS 501       | [LAB: B2-BAIL 504 / B1-BAI586]|
| Friday    | BCS 503 (TOC) | BCS 503 (CN)  | BRMK557       | BPEK559       | BAI586        | BAI586        |
| Saturday  | NPTEL501      | NPTEL501      | Mentoring     | Sports/Club   | --            | --            |
+-----------+---------------+---------------+---------------+---------------+---------------+---------------+
```

### 4.1 Laboratory Batch Rotation Rules (Q3 Option 3A)
- **Wednesday Afternoon (Periods 5–6):**
  - **Batch 1:** `BAIL 504` (Data Visualization Lab - Lab 3)
  - **Batch 2:** `BAI586` (Mini Project Work - Lab 4)
- **Thursday Afternoon (Periods 5–6):**
  - **Batch 1:** `BAI586` (Mini Project Work - Lab 4)
  - **Batch 2:** `BAIL 504` (Data Visualization Lab - Lab 3)
- **Safety Rule:** All student enrollments currently have `lab_batch = NULL`. When the college Registrar provides the verified 64-student batch roll, students will be assigned `BATCH_1` or `BATCH_2`. Any student attempting to mark lab attendance before assignment is rejected with `STUDENT_LAB_BATCH_UNASSIGNED`.

---

## 5. Legacy Seed Data Reconciliation Audit

| Legacy Code | Subject Title | Historical Status | Action Taken in Phase 5.2.2 |
|---|---|---|---|
| `21CS51` | Management and Entrepreneurship for IT Industry | Seed Fixture | `is_active = false`, `is_fixture = true` (Preserved in DB) |
| `21CS52` | Computer Networks and Security | Seed Fixture | `is_active = false`, `is_fixture = true` (Preserved in DB) |
| `21CS53` | Database Management System | Seed Fixture | `is_active = false`, `is_fixture = true` (Preserved in DB) |
| `21CS54` | Automata Theory and Computability | Seed Fixture | `is_active = false`, `is_fixture = true` (Preserved in DB) |
| `1MS21CS001` | Gaurav M. (Seed Test Account) | Seed Fixture | Marked as `[FIXTURE] Gaurav M.`, retained for E2E tests |

All foreign keys, historical lecture sessions, and attendance audit entries referencing these courses remain intact for audit compliance.
