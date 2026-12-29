# PHASE 4.1 VERIFICATION & ARCHITECTURAL REPORT
## Kiosk State-Machine Correction & Premium Institutional UI/UX Redesign
**Project:** Smart Attendance Monitoring System (IoT Based)  
**Date:** 1 November 2026  
**Status:** Completed & Validated (111 / 111 Passed Tests, 100% Ruff Clean)

---

## 1. Executive Summary & Root Cause Resolution

In the previous kiosk build, inspection of user telemetry and logs (as highlighted in the PowerShell screenshot) revealed two compounding anomalies:
1. **Repeating Liveness Challenge Loop:**
   - When a student completed verification, after 4.0s the system called `reset_verification_session()`.
   - `reset_verification_session()` invoked `liveness_service.reset_session()`, which randomly picked two fresh challenge actions.
   - Because the student was still standing in front of the camera, frame $N+1$ detected the same face, treated it as a brand-new unverified session, and issued new commands ("Turn head right", "Turn head down").
   - Frame processing repeatedly attempted to commit the verified attendance, generating hundreds of `Skipping duplicate: Student 4MN24CI014 already recorded` log lines per minute.
2. **Technical Developer Clutter in Student View:**
   - Raw debug strings ("SFace Identity & Margin Gating", `separation_margin < 0.12`, `(0.88)`, `LOCKED [OK]`, FPS, latency) overwhelmed students instead of providing an intuitive self-service attendance experience.

### Phase 4.1 Architectural Corrections Implemented:
- **Persistent `VerificationAttempt` Lifecycle:** Anchored by `attempt_id`, `challenge_id`, and `state_version`. Challenge actions are generated **once** when the student enters frame and are preserved across frames.
- **Latched `VERIFIED_READY` State:** When active liveness, passive PAD, and SFace match pass, the state latches into `VERIFIED_READY`. Attendance is **NEVER** recorded automatically without user action.
- **Monotonic Absence & Latch Timeout Policy:**
  - Latch holds for a maximum of 30.0 seconds.
  - If the student steps away (face continuously absent for $>1.5$ seconds measured via monotonic wall clock `time.monotonic()`), the latch revokes to `AWAITING_FACE`. Transient frame drops (<1.5s) are safely tolerated.
- **Explicit Two-Factor User Authorization:** Clicking `AUTHORIZE ATTENDANCE` (or pressing `[Enter]` / `[A]`) commits attendance exactly once into the local SQLite database and `edge_outbox`, transitioning to `ATTENDANCE_RECORDED`.
- **Confirmation & Auto-Reset:** `ATTENDANCE_RECORDED` displays for 6.0 seconds OR cleanly resets when the student steps away ($>1.0$s monotonic face absence).
- **Lightweight Presence Check:** During latched states, heavy MiniFASNet and SFace feature extraction are bypassed in favor of lightweight YuNet presence tracking, keeping latency low and framerates at a snappy ~30 FPS.
- **Institutional UI/UX Redesign:**
  - Removed internal developer metrics from the student interface.
  - Natural human prompts: "Please turn your head slightly to your right", "Please look slightly upward", "Please blink your eyes naturally".
  - Animated directional SVG indicators (smooth left/right/up/down arrows and blinking eye).
  - 2-Step challenge progress pill indicators.
  - Prominent emerald green `AUTHORIZE ATTENDANCE` glowing card and button.
  - Discreet `[D]` diagnostic toggle for lab faculty to view hardware FPS and cycle latency.

---

## 2. State-Machine Architecture & Lifecycle

```mermaid
stateDiagram-v2
    [*] --> IDLE : Camera Ready
    IDLE --> LIVENESS_CHALLENGE : Face Detected (Create Attempt, 2 Fixed Actions)
    
    state LIVENESS_CHALLENGE {
        Step_1 : Action 1 (e.g. Turn Right)
        Step_2 : Action 2 (e.g. Nod Down)
        Step_1 --> Step_2 : Step 1 Held (state_version++)
    }
    
    LIVENESS_CHALLENGE --> SPOOF_SUSPECTED : Presentation Attack Detected (Lockout)
    LIVENESS_CHALLENGE --> RETRY_GUIDED : Poor Lighting / Quality
    LIVENESS_CHALLENGE --> VERIFIED_READY : Liveness + PAD + SFace Matched (Latch)
    
    state VERIFIED_READY {
        Hold : Latch Held (Max 30s)
        PresCheck : Fast YuNet Presence Check
    }
    
    VERIFIED_READY --> IDLE : Face Absent > 1.5s OR 30s Timeout
    VERIFIED_READY --> ATTENDANCE_RECORDED : Explicit Click / [Enter]
    
    state ATTENDANCE_RECORDED {
        Receipt : Display Success Receipt
        Countdown : 6.0s Banner Countdown
    }
    
    ATTENDANCE_RECORDED --> IDLE : 6.0s Elapsed OR Student Steps Away (>1.0s)
```

---

## 3. VerificationAttempt Data Model

```python
@dataclass
class VerificationAttempt:
    attempt_id: str  # e.g. "att-a1b2c3d4"
    challenge_id: str  # e.g. "chal-e5f6g7h8"
    session_id: str  # e.g. "CSE-AIML-502-SANDHYA"
    created_at_mono: float  # time.monotonic() creation stamp
    last_face_seen_mono: float  # time.monotonic() of last confirmed face frame
    step1_action: ChallengeAction  # Predetermined Action 1 (sampled once)
    step2_action: ChallengeAction  # Predetermined Action 2 (sampled once)
    step1_done: bool = False
    step2_done: bool = False
    liveness_completed: bool = False
    is_verified_ready: bool = False
    verified_ready_at_mono: float | None = None
    is_attendance_recorded: bool = False
    recorded_at_mono: float | None = None
    student_id: str | None = None
    student_name: str | None = None
    similarity_score: float = 0.0
    pad_score: float = 0.0
    face_bbox: list[int] | None = None
    state_version: int = 1
```

---

## 4. Test Verification Matrix (16 Behaviors Validated)

| # | Behavioral Invariant | Test File & Function | Status |
|---|----------------------|-----------------------|--------|
| 1 | Attempt creation with unique `attempt_id` & `challenge_id` | `test_attempt_lifecycle_persists_challenge_actions` | **PASS** |
| 2 | Challenge actions sampled ONCE per attempt and preserved across video frames | `test_attempt_lifecycle_persists_challenge_actions` | **PASS** |
| 3 | Step 1 progress advances `step1_done = True` & increments `state_version` | `test_step1_and_step2_progress_versioning` | **PASS** |
| 4 | Step 2 completion marks `step2_done = True` & `liveness_completed = True` | `test_step1_and_step2_progress_versioning` | **PASS** |
| 5 | Liveness + PAD + SFace match transitions into `VERIFIED_READY` | `test_verified_ready_latches_without_looping` | **PASS** |
| 6 | In `VERIFIED_READY`, `ready_to_authorize == True` and `attendance_recorded == False` | `test_verified_ready_latches_without_looping` | **PASS** |
| 7 | Repeated frames in `VERIFIED_READY` do NOT loop, re-randomize, or auto-record | `test_verified_ready_latches_without_looping` | **PASS** |
| 8 | Monotonic $>1.5$s face absence revokes `VERIFIED_READY` to `AWAITING_FACE` | `test_verified_ready_revokes_after_monotonic_face_absence` | **PASS** |
| 9 | Brief face absence $<1.5$s (e.g. blinks, minor head dip) preserves latch | `test_verified_ready_revokes_after_monotonic_face_absence` | **PASS** |
| 10 | Monotonic 30s latch timeout revokes `VERIFIED_READY` to `AWAITING_FACE` | `test_verified_ready_revokes_after_30s_latch_timeout` | **PASS** |
| 11 | Explicit authorization transitions attempt to `ATTENDANCE_RECORDED` | `test_mark_attendance_recorded_and_auto_transition` | **PASS** |
| 12 | In `ATTENDANCE_RECORDED`, student absence $>1.0$s cleanly resets to `AWAITING_FACE` | `test_mark_attendance_recorded_and_auto_transition` | **PASS** |
| 13 | In `ATTENDANCE_RECORDED`, 6.0s timeout cleanly resets to `AWAITING_FACE` | `test_mark_attendance_recorded_and_auto_transition` | **PASS** |
| 14 | Presentation attack (spoof) fails closed and resets attempt | `test_spoof_detection_resets_attempt_and_fails_closed` | **PASS** |
| 15 | Presentation attack strictly prohibits barcode fallback (403 Forbidden) | `test_barcode_fallback_locked_out_on_spoof_suspected` | **PASS** |
| 16 | REST API `/api/v1/kiosk/record` records attendance idempotently | `test_kiosk_record_api_endpoint` | **PASS** |

---

## 5. Summary of Automated Test Suite

- Total tests collected: **111**
- Total tests passed: **111 (100%)**
- Execution duration: **17.83 seconds**
- Linter status: **`uv run ruff check .` → All checks passed!**

---

## 6. Supabase Isolation Policy Confirmation

In strict compliance with the project directives:
- No existing Supabase databases or project tables (such as `"DBMS"`) were modified, queried, or altered.
- All Phase 4 and Phase 4.1 kiosk features operate fully offline-first using local SQLite and the tamper-evident SQLite outbox pattern.
- Any future Supabase cloud migration will be provisioned in an isolated, dedicated project.
