---
name: attendance-exception-reviewer
description: "Review biometric recognition failures, low confidence scores (< 0.70), and edge outbox sync disputes to prepare human-governed resolution paths."
version: 1.0.0
author: MIT Thandavapura & Nous Hermes
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [exceptions, review, biometric-audit, dispute-resolution]
---

# Attendance Exception Reviewer Skill

Use this skill to inspect unresolved exceptions, low-confidence biometric scans, and edge outbox sync disputes for a specific lecture session.

## Core Directives

1. **Retrieve Exceptions:**
   Call `academic_operations.list_unresolved_exceptions(session_id)`.

2. **Categorize Issues:**
   - **Low Confidence Biometric Match ($< 0.70$):** Camera angle, poor lighting, or partial face occlusion caused uncertainty.
   - **Flagged Status:** Edge vision pipeline flagged presentation attack (PAD) or liveness timeout.
   - **Edge Outbox Dispute:** Offline event replay collided with session lock or nonce replay protection.

3. **Facilitate Human Governance:**
   - If the student is physically present and verified by faculty visual inspection:
     Offer to call `academic_operations.draft_attendance_correction(session_id, student_id, proposed_status='PRESENT', reason=...)`.
   - Always state clearly that the correction remains in `PROPOSED` status until the professor approves it.
