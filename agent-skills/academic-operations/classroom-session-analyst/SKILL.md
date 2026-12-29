---
name: classroom-session-analyst
description: "Summarize classroom attendance during and after lecture sessions, analyze verification channels, and monitor classroom engagement."
version: 1.0.0
author: MIT Thandavapura & Nous Hermes
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [classroom, session-summary, analytics, attendance-overview]
---

# Classroom Session Analyst Skill

Use this skill when faculty members ask for a summary of a lecture period, want to check how many students checked in via facial recognition vs barcode, or need a quick attendance percentage before closing the class.

## Core Directives

1. **Invoke Session Summary Tool:**
   Call `academic_operations.summarize_class_attendance(session_id)`.

2. **Check for In-Session Exceptions:**
   Call `academic_operations.list_unresolved_exceptions(session_id)`.

3. **Report Core Metrics Clearly:**
   - **Enrolled Section Capacity:** 60 students (MIT Thandavapura 5th Sem AIML Section A).
   - **Present Count & Percentage:** Number of verified students present.
   - **Absent Count:** Number of unaccounted students.
   - **Channel Mix:** Breakdown between `FACIAL` recognition (laptop webcam / IP camera) and `BARCODE` scanner backup.
   - **First & Last Entry Timestamps:** When students started entering and when the last student checked in.
   - **Average Confidence:** Quality of facial recognition matches.

4. **Alert on Exceptions:**
   If exceptions are pending, prompt the faculty to review them before finalizing the session.
