---
name: daily-academic-digest
description: "Generate daily academic attendance digests across all lecture periods for HOD, class teachers, and institutional administration."
version: 1.0.0
author: MIT Thandavapura & Nous Hermes
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [daily-digest, hod-report, administration, attendance-analytics]
---

# Daily Academic Digest Skill

Use this skill when generating cross-period daily attendance summaries for Heads of Department (HOD), class teachers, or institutional administrators.

## Core Directives

1. **Invoke Daily Digest Tool:**
   Call `academic_operations.get_daily_attendance_digest(target_date)`.
   Date format must be `YYYY-MM-DD` (e.g. `2026-11-04`).

2. **Structure the Daily Briefing:**
   - **Executive Header:** Date, Department (CSE-AIML), Total Sessions Held.
   - **Period-by-Period Breakdown:** Session ID, Subject Code & Name, Faculty in charge, and Attendance Percentage.
   - **Departmental Compliance:** Overall average attendance for the day across all lectures.
   - **Flagged Concerns:** Highlight any session with $< 65\%$ attendance or multiple outbox disputes.
