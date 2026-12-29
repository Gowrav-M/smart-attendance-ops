/**
 * Main Kiosk Application Controller
 * Connects Obsidian Studio Edge Kiosk UI to FastAPI WebSocket telemetry, WebAudio cues & REST APIs.
 */

import { StatusBadgeComponent } from "./components/status_badge.js?v=2026.12.05.5";
import { CameraComponent } from "./components/camera.js?v=2026.12.05.5";
import { BarcodeModalComponent } from "./components/barcode_modal.js?v=2026.12.05.5";

class SoundCueEngine {
  constructor() {
    this.enabled = localStorage.getItem("kiosk_audio_enabled") !== "false";
    this.ctx = null;
    this.lastPlayedState = null;
  }

  unlock() {
    if (!this.enabled) return;
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx) {
        try {
          this.ctx = new AudioCtx();
        } catch {
          this.ctx = null;
        }
      }
    } else if (this.ctx.state === "suspended") {
      this.ctx.resume().catch(() => {});
    }
  }

  toggle() {
    this.enabled = !this.enabled;
    localStorage.setItem("kiosk_audio_enabled", String(this.enabled));
    if (this.enabled) {
      this.unlock();
      this._playToneSeq([[587.33, 0, 0.09, 0.04]]);
    }
    return this.enabled;
  }

  onStateTransition(stateKey) {
    if (!this.enabled || stateKey === this.lastPlayedState) return;
    this.lastPlayedState = stateKey;
    if (!this.ctx || this.ctx.state !== "running") return;

    if (stateKey === "VERIFIED_READY") {
      // Warm ascending two-note recognition lock chime
      this._playToneSeq([
        [523.25, 0.0, 0.14, 0.05],
        [659.25, 0.09, 0.22, 0.06],
      ]);
    } else if (stateKey === "ATTENDANCE_RECORDED" || stateKey === "VERIFIED") {
      // Harmonic confirmation chord (C5 - E5 - G5)
      this._playToneSeq([
        [523.25, 0.0, 0.16, 0.05],
        [659.25, 0.07, 0.18, 0.055],
        [783.99, 0.14, 0.28, 0.06],
      ]);
    } else if (stateKey === "SPOOF_SUSPECTED") {
      this._playToneSeq([
        [293.66, 0.0, 0.14, 0.05],
        [246.94, 0.13, 0.2, 0.05],
      ]);
    }
  }

  _playToneSeq(notes) {
    if (!this.ctx) return;
    const baseTime = this.ctx.currentTime;
    for (const [freq, offset, dur, peak] of notes) {
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, baseTime + offset);

      gain.gain.setValueAtTime(0.0001, baseTime + offset);
      gain.gain.exponentialRampToValueAtTime(peak, baseTime + offset + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, baseTime + offset + dur);

      osc.connect(gain);
      gain.connect(this.ctx.destination);
      osc.start(baseTime + offset);
      osc.stop(baseTime + offset + dur + 0.02);
    }
  }
}

class KioskApplication {
  constructor() {
    this.statusBadge = new StatusBadgeComponent();
    this.cameraComp = new CameraComponent();
    this.soundFx = new SoundCueEngine();
    this.barcodeModal = new BarcodeModalComponent((result) => this._handleBarcodeSuccess(result));

    this.liveClockEl = document.getElementById("liveClock");
    this.sessionLabel = document.getElementById("sessionLabel");
    this.subjectSelect = document.getElementById("kioskSubjectSelect");
    this.outboxLabel = document.getElementById("outboxLabel");
    this.outboxBadge = document.getElementById("outboxBadge");
    this.networkLabel = document.getElementById("networkLabel");
    this.networkBadge = document.getElementById("networkBadge");

    this.btnAuthorize = document.getElementById("btnAuthorizeAttendance");
    this.btnAuthorizeDefaultHtml = this.btnAuthorize ? this.btnAuthorize.innerHTML : "";
    this.btnReset = document.getElementById("btnResetChallenge");
    this.btnBarcode = document.getElementById("btnBarcodeFallback");
    this.btnFaculty = document.getElementById("btnFacultyReview");
    this.btnToggleDev = document.getElementById("btnToggleDevTelemetry");
    this.btnToggleAudio = document.getElementById("btnToggleAudio");
    this.audioToggleLabel = document.getElementById("audioToggleLabel");
    this.devTelemetryStrip = document.getElementById("devTelemetryStrip");

    this.ws = null;
    this.reconnectAttempts = 0;
    this.devModeActive = false;
    this.lastStateVersion = 0;
    this.currentAttemptId = null;
    this.currentChallengeId = null;
    this.currentStudentId = null;
    this.currentSessionId = null;
    this.isVerifiedReady = false;
    this.isStandby = false;
    this.isRecordingAttendance = false;
    this._autoRecordTimer = null;
    this._autoRecordedAttemptId = null;
  }

  init() {
    this._startLiveClock();
    this._syncAudioBadge();
    this._bindControls();
    this._initCameraWatchdog();
    this._connectWebSocket();
    this._pollSessionSubject();
    setInterval(() => this._pollSessionSubject(), 15000);
    this._pollOutboxStatus();
    setInterval(() => this._pollOutboxStatus(), 10000);
    console.log("[SmartAttendance] Obsidian Studio Kiosk UI Initialized.");
  }

  _syncAudioBadge() {
    if (this.btnToggleAudio) {
      this.btnToggleAudio.classList.toggle("active", this.soundFx.enabled);
    }
    if (this.audioToggleLabel) {
      this.audioToggleLabel.textContent = this.soundFx.enabled ? "SOUND ON" : "MUTED";
    }
  }

  _initCameraWatchdog() {
    const streamImg = document.getElementById("cameraStream");
    if (!streamImg) return;
    streamImg.onerror = () => {
      console.warn("[Kiosk] Live camera stream dropped. Reconnecting in 1.2s...");
      setTimeout(() => {
        streamImg.src = "/api/v1/kiosk/stream?t=" + Date.now();
      }, 1200);
    };
  }

  _startLiveClock() {
    const updateTime = () => {
      const now = new Date();
      if (this.liveClockEl) {
        this.liveClockEl.textContent = now.toLocaleTimeString("en-US", {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          hour12: true,
        });
      }
    };
    updateTime();
    setInterval(updateTime, 1000);
  }

  _toggleDevTelemetry() {
    this.devModeActive = !this.devModeActive;
    document.body.classList.toggle("dev-inspector-active", this.devModeActive);
    if (this.devTelemetryStrip) {
      this.devTelemetryStrip.style.display = this.devModeActive ? "flex" : "none";
    }
    if (this.btnToggleDev) {
      this.btnToggleDev.classList.toggle("active", this.devModeActive);
    }
  }

  _bindControls() {
    const unlockOnce = () => {
      this.soundFx.unlock();
      window.removeEventListener("pointerdown", unlockOnce);
      window.removeEventListener("keydown", unlockOnce);
    };
    window.addEventListener("pointerdown", unlockOnce);
    window.addEventListener("keydown", unlockOnce);

    this.btnAuthorize?.addEventListener("click", () => this._recordAttendance());
    this.btnReset?.addEventListener("click", () => this._resetChallenge());
    this.btnBarcode?.addEventListener("click", () => this.barcodeModal.open());
    this.btnToggleDev?.addEventListener("click", () => this._toggleDevTelemetry());
    this.subjectSelect?.addEventListener("change", (e) => {
      this._selectKioskSubject(e.target.value);
      e.target.blur();
    });
    this.btnToggleAudio?.addEventListener("click", () => {
      this.soundFx.toggle();
      this._syncAudioBadge();
    });
    this.btnFaculty?.addEventListener("click", () => {
      alert("Faculty review request dispatched to Room 502 instructor console.");
    });

    // Global capture-phase shortcuts so [Enter] authorizes immediately without cursor/focus hijacking
    document.addEventListener(
      "keydown",
      (e) => {
        if (this.barcodeModal?.isOpen()) {
          if (e.key === "Escape") {
            e.preventDefault();
            this.barcodeModal.close();
          }
          return;
        }

        const activeEl = document.activeElement;
        const tag = activeEl ? activeEl.tagName : "";
        if (tag === "INPUT" || tag === "TEXTAREA") {
          return;
        }

        const isEnter = e.key === "Enter" || e.code === "NumpadEnter";
        if (isEnter) {
          if (this.isVerifiedReady) {
            e.preventDefault();
            e.stopPropagation();
            if (!e.repeat && !this.isRecordingAttendance) {
              this._recordAttendance();
            }
          }
          return;
        }

        if (e.key === "a" || e.key === "A") {
          if (this.isVerifiedReady && !e.repeat && !this.isRecordingAttendance) {
            e.preventDefault();
            e.stopPropagation();
            this._recordAttendance();
          }
        } else if (e.key === "d" || e.key === "D") {
          this._toggleDevTelemetry();
        } else if (e.key === "m" || e.key === "M") {
          this.soundFx.toggle();
          this._syncAudioBadge();
        } else if (e.key === "r" || e.key === "R") {
          this._resetChallenge();
        } else if (e.key === "b" || e.key === "B") {
          e.preventDefault();
          this.barcodeModal.open();
        }
      },
      { capture: true }
    );
  }

  _connectWebSocket() {
    const protocol = location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${location.host}/api/v1/kiosk/ws`;

    this.ws = new WebSocket(wsUrl);

    this.ws.onopen = () => {
      this.reconnectAttempts = 0;
      this.networkBadge.className = "badge badge-online";
      this.networkLabel.textContent = "EDGE ONLINE";
    };

    this.ws.onmessage = (event) => {
      try {
        const telemetry = JSON.parse(event.data);
        const newAttemptId = telemetry.attempt_id || null;
        if (newAttemptId !== this.currentAttemptId) {
          this.currentAttemptId = newAttemptId;
          this.lastStateVersion = 0;
          this._clearAutoRecordTimer();
          this._autoRecordedAttemptId = null;
          if (this.btnAuthorize && this.btnAuthorizeDefaultHtml) {
            this.btnAuthorize.disabled = false;
            this.btnAuthorize.style.background = "";
            this.btnAuthorize.boxShadow = "";
            this.btnAuthorize.innerHTML = this.btnAuthorizeDefaultHtml;
          }
        }

        if (telemetry.state_version != null) {
          if (telemetry.state_version < this.lastStateVersion) {
            return;
          }
          this.lastStateVersion = telemetry.state_version;
        }
        if (telemetry.challenge_id) this.currentChallengeId = telemetry.challenge_id;
        if (telemetry.student_id) this.currentStudentId = telemetry.student_id;
        if (telemetry.session_id) this.currentSessionId = telemetry.session_id;

        const wasReady = this.isVerifiedReady;
        this.isStandby = Boolean(telemetry.is_standby);
        const stage = telemetry.stage || telemetry.ui_state;
        const readyNow = Boolean(
          telemetry.ready_to_authorize ||
            telemetry.ui_state === "VERIFIED_READY" ||
            stage === "VERIFIED_READY"
        );
        this.isVerifiedReady = readyNow;

        this.statusBadge.update(telemetry);
        this.cameraComp.update(telemetry);
        this.soundFx.onStateTransition(telemetry.ui_state || "IDLE");

        if (readyNow && this.isStandby && this.btnAuthorize) {
          this._clearAutoRecordTimer();
          this.btnAuthorize.disabled = true;
          const mainLabel = this.btnAuthorize.querySelector(".btn-main-label");
          if (mainLabel) mainLabel.textContent = "STANDBY — NO ACTIVE CLASS (PREVIEW)";
        } else if (!wasReady && readyNow && this.btnAuthorize && !this.barcodeModal?.isOpen()) {
          this.btnAuthorize.focus({ preventScroll: true });
          const targetAttemptId = telemetry.attempt_id || this.currentAttemptId || "active";
          if (
            !this.isRecordingAttendance &&
            this._autoRecordedAttemptId !== targetAttemptId
          ) {
            this._clearAutoRecordTimer();
            this._autoRecordTimer = setTimeout(() => {
              this._autoRecordTimer = null;
              if (this.isVerifiedReady && !this.isStandby && !this.isRecordingAttendance && !this.barcodeModal?.isOpen()) {
                this._autoRecordedAttemptId = targetAttemptId;
                this._recordAttendance();
              }
            }, 300);
          }
        } else if (!readyNow) {
          this._clearAutoRecordTimer();
        }
      } catch (err) {
        console.error("Error parsing telemetry frame:", err);
      }
    };

    this.ws.onclose = () => {
      this.networkBadge.className = "badge badge-offline";
      this.networkLabel.textContent = "DISCONNECTED";
      const delay = Math.min(5000, 1000 * Math.pow(1.5, this.reconnectAttempts++));
      setTimeout(() => this._connectWebSocket(), delay);
    };

    this.ws.onerror = (err) => {
      console.warn("[WS] Socket error:", err);
    };
  }

  _clearAutoRecordTimer() {
    if (this._autoRecordTimer) {
      clearTimeout(this._autoRecordTimer);
      this._autoRecordTimer = null;
    }
  }

  async _resetChallenge() {
    try {
      this._clearAutoRecordTimer();
      this._autoRecordedAttemptId = null;
      this.isVerifiedReady = false;
      this.lastStateVersion = 0;
      this.currentAttemptId = null;
      if (this.btnAuthorize && this.btnAuthorizeDefaultHtml) {
        this.btnAuthorize.disabled = false;
        this.btnAuthorize.style.background = "";
        this.btnAuthorize.style.boxShadow = "";
        this.btnAuthorize.innerHTML = this.btnAuthorizeDefaultHtml;
      }
      await fetch("/api/v1/kiosk/reset", { method: "POST" });
    } catch (e) {
      console.error("Reset failed:", e);
    }
  }

  async _recordAttendance() {
    if (this.isRecordingAttendance || this.isStandby) return;
    this._clearAutoRecordTimer();
    this.isRecordingAttendance = true;
    try {
      const payload = {
        attempt_id: this.currentAttemptId,
        challenge_id: this.currentChallengeId,
        student_id: this.currentStudentId,
        session_id: this.currentSessionId,
      };
      const mainLabel = this.btnAuthorize?.querySelector(".btn-main-label");
      if (this.btnAuthorize) {
        this.btnAuthorize.disabled = true;
        if (mainLabel) mainLabel.textContent = "RECORDING ATTENDANCE...";
      }

      const resp = await fetch("/api/v1/kiosk/record", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (resp.ok) {
        this.isVerifiedReady = false;
        const alreadyRecorded = data.action === "ALREADY_RECORDED";
        if (this.btnAuthorize) {
          if (mainLabel) {
            mainLabel.textContent = alreadyRecorded
              ? "✓ ALREADY MARKED PRESENT"
              : "✓ ATTENDANCE LOGGED";
          }
          this.btnAuthorize.style.background = alreadyRecorded ? "#a2bddb" : "#c5db9e";
          this.btnAuthorize.style.boxShadow = alreadyRecorded
            ? "0 14px 36px rgba(162, 189, 219, 0.40)"
            : "0 14px 36px rgba(176, 197, 138, 0.45)";
        }
        const heroMsg = document.getElementById("stateHeroMsg");
        if (alreadyRecorded && heroMsg) {
          heroMsg.textContent = data.message || "Already marked present for this session — duplicate ignored.";
        }
        this._pollOutboxStatus();
      } else {
        const msg = data.detail || "Could not record attendance.";
        if (this.btnAuthorize) {
          if (mainLabel) mainLabel.textContent = `⚠ ${msg.substring(0, 48)}`;
          this.btnAuthorize.style.background = "#f2728c";
          setTimeout(() => {
            this.btnAuthorize.disabled = false;
            this.btnAuthorize.style.background = "";
            this.btnAuthorize.innerHTML = this.btnAuthorizeDefaultHtml;
          }, 3000);
          return;
        }
        alert(msg);
      }
    } catch (e) {
      console.error("Record failed:", e);
      if (this.btnAuthorize) {
        const mainLabel = this.btnAuthorize.querySelector(".btn-main-label");
        if (mainLabel) mainLabel.textContent = "⚠ NETWORK ERROR";
        this.btnAuthorize.style.background = "#f2728c";
        setTimeout(() => {
          this.btnAuthorize.disabled = false;
          this.btnAuthorize.style.background = "";
          this.btnAuthorize.innerHTML = this.btnAuthorizeDefaultHtml;
        }, 3000);
      }
    } finally {
      this.isRecordingAttendance = false;
    }
  }

  async _pollOutboxStatus() {
    try {
      const resp = await fetch("/api/v1/outbox/status");
      if (resp.ok) {
        const data = await resp.json();
        const pending = data.unsynced_count || 0;
        if (this.outboxLabel) {
          this.outboxLabel.textContent = `OUTBOX: ${pending} PENDING`;
        }
        if (this.outboxBadge) {
          this.outboxBadge.className = pending > 0 ? "badge badge-offline" : "badge badge-outbox";
        }
      }
    } catch {
      // Offline mode
    }
  }

  async _pollSessionSubject() {
    try {
      const resp = await fetch("/api/v1/kiosk/subjects");
      if (!resp.ok) return;
      const data = await resp.json();
      const s = data.active_session || {};
      this.isStandby = Boolean(s.is_standby || data.is_standby);

      if (this.subjectSelect && Array.isArray(data.subjects) && data.subjects.length > 0) {
        const dynamicKey = data.subjects.map((sub) => sub.subject_code).join("|");
        if (this._lastSubjectsKey !== dynamicKey) {
          this._lastSubjectsKey = dynamicKey;
          this.subjectSelect.innerHTML = [
            '<option value="AUTO">Auto (Live Schedule)</option>',
            '<option value="STANDBY">Standby (Preview Only)</option>',
            ...data.subjects.map((sub) => {
              const label = `${sub.subject_code} • ${sub.subject_name || sub.subject_code}`;
              return `<option value="${sub.subject_code}">${label}</option>`;
            }),
          ].join("");
        }
      }

      if (this.sessionLabel) {
        if (this.isStandby || !s.subject_code) {
          this.sessionLabel.textContent = `Standby • No Active Class • ${s.classroom || "Room CS-502"}`;
        } else {
          const modeTag = s.is_override ? "MANUAL" : "LIVE";
          const facTag = s.faculty_name ? ` • ${s.faculty_name}` : "";
          this.sessionLabel.textContent = `${s.subject_code} • ${s.subject_name || ""}${facTag} (${modeTag})`;
        }
      }
      if (this.subjectSelect && data.selected_subject_code) {
        this.subjectSelect.value = data.selected_subject_code;
      }
      if (s.effective_session_id) {
        this.currentSessionId = s.effective_session_id;
      }
    } catch {
      // Offline fallback
    }
  }

  async _selectKioskSubject(subjectCode) {
    try {
      const resp = await fetch("/api/v1/kiosk/subject", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ subject_code: subjectCode }),
      });
      if (resp.ok) {
        await this._pollSessionSubject();
      }
    } catch (err) {
      console.warn("[Kiosk] Subject switch failed:", err);
    }
  }

  _handleBarcodeSuccess(result) {
    this.soundFx.onStateTransition("ATTENDANCE_RECORDED");
    alert(`Success: ${result.message}`);
    this._pollOutboxStatus();
  }
}

window.addEventListener("DOMContentLoaded", () => {
  const app = new KioskApplication();
  window.kioskApp = app;
  app.init();
});
