---
name: attendance-investigator
description: "Investigate attendance discrepancies, duplicate check-ins, barcode vs biometric mismatch, and edge synchronization anomalies in lecture sessions."
version: 1.0.0
author: MIT Thandavapura & Nous Hermes
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [attendance, investigation, anomalies, biometric, barcode, vtu]
---

# Attendance Investigator Skill

Use this skill when a faculty member, student, or administrator asks to investigate an attendance record, verify whether a student attended a class, examine duplicate scans, or resolve edge synchronization discrepancies.

## Core Directives

1. **Investigate Before Concluding:**
   Always call the tool `academic_operations.investigate_attendance_anomaly(session_id, student_id)`.

2. **Evaluate Multiple Dimensions:**
   - **Records Count:** If zero, the student was not recorded by either facial recognition or barcode kiosk.
   - **Biometric Confidence:** If score is $< 0.70$, identify it as a low-confidence match requiring manual verification.
   - **Channel Verification:** Distinguish whether the scan arrived via `FACIAL`, `BARCODE`, or `RFID`.
   - **Outbox Sync Disputes:** Check if the event was queued offline in `edge_outbox` with a dispute reason.

3. **Present Clear Evidence:**
   Format the investigation summary with:
   - Student USN and Name
   - Session ID and Course
   - Timestamp of scan(s) (UTC and converted IST)
   - Match confidence score and channel
   - Anomaly Classification: `NORMAL_VERIFIED_ATTENDANCE`, `DUPLICATE_SCAN_ATTEMPT`, `LOW_CONFIDENCE_BIOMETRIC_MATCH`, or `NO_ATTENDANCE_RECORD_FOUND`
   - Suggested Next Step (e.g. Faculty visual confirmation or drafting a correction proposal)
