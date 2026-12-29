/**
 * Component: Updates UI state banners, 3-step student progress, and switches between
 * Standard Flow, Latched VERIFIED_READY panel, and ATTENDANCE_RECORDED confirmation.
 */

import { UI_STATES } from "../state.js";

export class StatusBadgeComponent {
  constructor() {
    this.body = document.body;
    this.hero = document.getElementById("stateHero");
    this.heroTitle = document.getElementById("stateHeroTitle");
    this.heroMsg = document.getElementById("stateHeroMsg");
    this.footerText = document.getElementById("footerInstructionText");

    // 4 View Cards
    this.standardFlowCard = document.getElementById("standardFlowCard");
    this.verifiedReadyCard = document.getElementById("verifiedReadyCard");
    this.attendanceRecordedCard = document.getElementById("attendanceRecordedCard");
    this.waitingNextStudentCard = document.getElementById("waitingNextStudentCard");
    this.waitingNextTitle = document.getElementById("waitingNextTitle");
    this.waitingNextMsg = document.getElementById("waitingNextMsg");

    // Alerts
    this.multiPersonAlert = document.getElementById("multiPersonAlert");
    this.multiPersonAlertText = document.getElementById("multiPersonAlertText");

    // Candidate info (Standard Flow)
    this.studentName = document.getElementById("studentNameDisplay");
    this.studentUsn = document.getElementById("studentUsnDisplay");

    // 3-Step Progress elements
    this.progStep1 = document.getElementById("progStep1");
    this.progStep1Status = document.getElementById("progStep1Status");
    this.progStep2 = document.getElementById("progStep2");
    this.progStep2Status = document.getElementById("progStep2Status");
    this.progStep3 = document.getElementById("progStep3");
    this.progStep3Status = document.getElementById("progStep3Status");

    // Latched VERIFIED_READY elements
    this.verifiedName = document.getElementById("verifiedStudentName");
    this.verifiedUsn = document.getElementById("verifiedStudentUsn");
    this.latchSeconds = document.getElementById("latchSeconds");

    // ATTENDANCE_RECORDED elements
    this.recordedStudentInfo = document.getElementById("recordedStudentInfo");
    this.recordedTimeStr = document.getElementById("recordedTimeStr");
    this.resetTimerCount = document.getElementById("resetTimerCount");
  }

  update(telemetry) {
    const stateKey = telemetry.ui_state || "IDLE";
    const stateMeta = UI_STATES[stateKey] || UI_STATES.IDLE;

    // 1. Global body CSS state class (preserve non-state classes like dev-inspector-active)
    for (const cls of Array.from(this.body.classList)) {
      if (cls.startsWith("state-")) {
        this.body.classList.remove(cls);
      }
    }
    this.body.classList.add(`state-${stateKey}`);

    // 2. Hero Banner Update
    if (this.hero) this.hero.className = `state-hero ${stateMeta.heroClass}`;
    const movement = telemetry.barcode_movement;
    if (this.heroTitle) {
      if (movement && movement.action === "CHECKED_OUT") {
        this.heroTitle.textContent = `Checked Out (${movement.exit_count || 1}x)`;
      } else if (movement && movement.action === "RE_ENTERED") {
        this.heroTitle.textContent = "Re-Entered Class";
      } else if (movement && movement.action === "AUTO_ABSENT_MAX_EXITS") {
        this.heroTitle.textContent = "Marked Absent (>2 Exits)";
      } else if (telemetry.is_standby && (stateKey === "VERIFIED_READY" || telemetry.stage === "VERIFIED_READY")) {
        this.heroTitle.textContent = "Standby Preview — Identity Verified";
      } else if (telemetry.is_standby && stateKey === "IDLE") {
        this.heroTitle.textContent = "Standby — No Active Class Scheduled";
      } else {
        this.heroTitle.textContent = stateMeta.title;
      }
    }
    if (this.heroMsg) {
      if (telemetry.is_standby && (stateKey === "VERIFIED_READY" || telemetry.stage === "VERIFIED_READY")) {
        const who = telemetry.student_name || telemetry.student_id || "Student";
        this.heroMsg.textContent = `Live recognition test passed for ${who}. Attendance is NOT logged because no class is active right now.`;
      } else if (telemetry.is_standby && stateKey === "IDLE") {
        this.heroMsg.textContent = "Camera stays active for instant registration testing. Schedule or switch to a class in Admin/Faculty Portal to log attendance.";
      } else {
        this.heroMsg.textContent = movement?.message
          ? movement.message
          : telemetry.retry_guidance
          ? `${stateMeta.message} Hint: ${telemetry.retry_guidance}`
          : (telemetry.status_message || stateMeta.message);
      }
    }
    if (this.footerText) this.footerText.textContent = stateMeta.footerHint;

    // Multi-Person Alert Banner (Phase 4.2)
    if (this.multiPersonAlert) {
      const isMulti = (telemetry.faces_count && telemetry.faces_count > 1) ||
                      (telemetry.status_message && telemetry.status_message.includes("Multiple people"));
      if (isMulti) {
        this.multiPersonAlert.style.display = "flex";
        if (this.multiPersonAlertText && telemetry.status_message && telemetry.status_message.includes("Multiple people")) {
          this.multiPersonAlertText.textContent = telemetry.status_message;
        }
      } else {
        this.multiPersonAlert.style.display = "none";
      }
    }

    // 3. View Switcher Logic: WAITING_FOR_NEXT vs VERIFIED_READY vs ATTENDANCE_RECORDED vs STANDARD
    if (
      stateKey === "WAITING_FOR_NEXT_STUDENT" ||
      telemetry.stage === "WAITING_FOR_NEXT_STUDENT" ||
      telemetry.is_waiting_for_next
    ) {
      this._showWaitingNextStudent(telemetry);
    } else if (stateKey === "VERIFIED_READY" || telemetry.stage === "VERIFIED_READY") {
      this._showVerifiedReady(telemetry);
    } else if (
      stateKey === "ATTENDANCE_RECORDED" ||
      stateKey === "VERIFIED" ||
      telemetry.stage === "ATTENDANCE_RECORDED"
    ) {
      this._showAttendanceRecorded(telemetry);
    } else {
      this._showStandardFlow(telemetry, stateKey);
    }
  }

  _showWaitingNextStudent(telemetry) {
    if (this.standardFlowCard) this.standardFlowCard.style.display = "none";
    if (this.verifiedReadyCard) this.verifiedReadyCard.style.display = "none";
    if (this.attendanceRecordedCard) this.attendanceRecordedCard.style.display = "none";
    if (this.waitingNextStudentCard) this.waitingNextStudentCard.style.display = "flex";

    if (this.waitingNextTitle) {
      this.waitingNextTitle.textContent = "Waiting for Next Student";
    }
    if (this.waitingNextMsg) {
      this.waitingNextMsg.textContent = telemetry.status_message ||
        "Attendance has been recorded. Please step aside to allow the next student to approach.";
    }
  }

  _showVerifiedReady(telemetry) {
    if (this.standardFlowCard) this.standardFlowCard.style.display = "none";
    if (this.attendanceRecordedCard) this.attendanceRecordedCard.style.display = "none";
    if (this.waitingNextStudentCard) this.waitingNextStudentCard.style.display = "none";
    if (this.verifiedReadyCard) this.verifiedReadyCard.style.display = "flex";

    const usn = telemetry.student_id || "---";
    const name = telemetry.student_name || usn;
    if (this.verifiedName) {
      this.verifiedName.textContent = name;
    }
    if (this.verifiedUsn) {
      this.verifiedUsn.textContent = usn;
    }
    if (this.latchSeconds) {
      const rem = telemetry.remaining_seconds != null ? telemetry.remaining_seconds : 30.0;
      this.latchSeconds.textContent = rem.toFixed(1);
    }
  }

  _showAttendanceRecorded(telemetry) {
    if (this.standardFlowCard) this.standardFlowCard.style.display = "none";
    if (this.verifiedReadyCard) this.verifiedReadyCard.style.display = "none";
    if (this.waitingNextStudentCard) this.waitingNextStudentCard.style.display = "none";
    if (this.attendanceRecordedCard) this.attendanceRecordedCard.style.display = "flex";

    if (this.recordedStudentInfo) {
      const usn = telemetry.student_id || "---";
      const name = telemetry.student_name || usn;
      this.recordedStudentInfo.textContent = usn !== "---" ? `${name} (${usn})` : name;
    }
    if (this.recordedTimeStr) {
      this.recordedTimeStr.textContent = new Date().toLocaleTimeString("en-US", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: true,
      });
    }
    if (this.resetTimerCount) {
      const rem = telemetry.remaining_seconds != null ? telemetry.remaining_seconds : 6.0;
      this.resetTimerCount.textContent = rem.toFixed(1);
    }
  }

  _showStandardFlow(telemetry, stateKey) {
    if (this.verifiedReadyCard) this.verifiedReadyCard.style.display = "none";
    if (this.attendanceRecordedCard) this.attendanceRecordedCard.style.display = "none";
    if (this.waitingNextStudentCard) this.waitingNextStudentCard.style.display = "none";
    if (this.standardFlowCard) this.standardFlowCard.style.display = "block";

    // Candidate details
    if (telemetry.student_id && stateKey !== "SPOOF_SUSPECTED") {
      if (this.studentName) this.studentName.textContent = telemetry.student_name || telemetry.student_id;
      if (this.studentUsn) this.studentUsn.textContent = telemetry.student_id;
    } else {
      if (this.studentName) this.studentName.textContent = "Waiting for Student";
      if (this.studentUsn) this.studentUsn.textContent = "---";
    }

    // 3-Step Verification Checklist
    const hasFace = !!telemetry.face_bbox || stateKey !== "IDLE";
    const isChallenging = stateKey === "LIVENESS_CHALLENGE" || telemetry.stage === "LIVENESS_EVALUATING";
    const isAuthenticating = stateKey === "AUTHENTICATING" || telemetry.stage === "PAD_EVALUATING";

    // Step 1: Positioning
    if (hasFace) {
      this._setStepState(this.progStep1, this.progStep1Status, "done", "Verified");
    } else {
      this._setStepState(this.progStep1, this.progStep1Status, "active", "Aligning");
    }

    // Step 2: Neural Anti-Spoofing / Liveness Verification
    const isSingleStep = telemetry.liveness_step === "1/1";
    const padStepMatch = String(telemetry.liveness_step || "").startsWith("PAD_");
    if (padStepMatch && isAuthenticating) {
      this._setStepState(
        this.progStep2,
        this.progStep2Status,
        "active",
        String(telemetry.liveness_step).replace("PAD_", "")
      );
    } else if (isSingleStep && isChallenging) {
      this._setStepState(this.progStep2, this.progStep2Status, "active", "Slight Turn");
    } else if (telemetry.step1_done && isChallenging) {
      this._setStepState(this.progStep2, this.progStep2Status, "active", "Step 2/2");
    } else if (isChallenging) {
      this._setStepState(this.progStep2, this.progStep2Status, "active", "Step 1/2");
    } else if (isAuthenticating) {
      this._setStepState(this.progStep2, this.progStep2Status, "done", "Passed");
    } else {
      this._setStepState(this.progStep2, this.progStep2Status, "pending", "Waiting");
    }

    // Step 3: Identity Matching
    if (isAuthenticating) {
      this._setStepState(this.progStep3, this.progStep3Status, "active", "Matching");
    } else {
      this._setStepState(this.progStep3, this.progStep3Status, "pending", "Waiting");
    }
  }

  _setStepState(containerEl, tagEl, state, label) {
    if (!containerEl || !tagEl) return;
    containerEl.className = `prog-step prog-step-${state}`;
    tagEl.className = `prog-tag prog-tag-${state}`;
    tagEl.textContent = label;
  }
}
