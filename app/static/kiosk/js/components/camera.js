/**
 * Component: 60fps Apple Face-ID Segmented Biometric HUD Canvas,
 * Critically-Damped Spring Landmark Mesh, Dynamic Island Capsule, and Liveness HUD.
 */

import { DIRECTION_ICONS } from "../state.js";

const PALETTE = {
  cream: [250, 245, 236],   // #FAF5EC
  gold: [252, 231, 122],    // #FCE77A
  sage: [176, 197, 138],    // #B0C58A
  rose: [242, 114, 140],    // #F2728C
  sky: [162, 189, 219],     // #A2BDDB
  obsidian: [17, 17, 19],   // #111113
};

function rgba(rgb, alpha) {
  return `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${Math.max(0, Math.min(1, alpha)).toFixed(3)})`;
}

function mixRgb(a, b, t) {
  const k = Math.max(0, Math.min(1, t));
  return [
    Math.round(a[0] + (b[0] - a[0]) * k),
    Math.round(a[1] + (b[1] - a[1]) * k),
    Math.round(a[2] + (b[2] - a[2]) * k),
  ];
}

function clamp(v, minV, maxV) {
  return Math.max(minV, Math.min(maxV, v));
}

function smoothExp(cur, target, speed, dt) {
  const factor = 1 - Math.exp(-speed * dt);
  return cur + (target - cur) * factor;
}

export class CameraComponent {
  constructor() {
    this.fpsEl = document.getElementById("telemetryFps");
    this.latEl = document.getElementById("telemetryLatency");
    this.hwEl = document.getElementById("telemetryHardware");
    this.attemptEl = document.getElementById("telemetryAttemptId");
    this.versionEl = document.getElementById("telemetryStateVersion");

    this.challengeHud = document.getElementById("floatingChallenge");
    this.challengePrompt = document.getElementById("challengePrompt");
    this.challengeSubtitle = document.getElementById("challengeSubtitle");
    this.challengeTimer = document.getElementById("challengeTimer");
    this.directionIcon = document.getElementById("challengeDirectionIcon");
    this.progressBar = document.getElementById("challengeProgressBar");

    this.step1Indicator = document.getElementById("step1Indicator");
    this.step2Indicator = document.getElementById("step2Indicator");

    this.reticleStatusText = document.getElementById("reticleStatusText");
    this.islandConfidenceBadge = document.getElementById("islandConfidenceBadge");
    this.faceTracker = document.getElementById("dynamicFaceTracker");
    this.trackerLabel = document.getElementById("trackerLabel");
    this.cameraViewport = document.querySelector(".camera-viewport");
    this.canvas = document.getElementById("biometricCanvas");
    this.ctx = this.canvas ? this.canvas.getContext("2d") : null;

    this.reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches || false;
    this.viewW = 960;
    this.viewH = 540;

    // 60fps interpolated optical tracking state
    this.stateKey = "IDLE";
    this.hasFace = false;
    this.target = {
      cx: 0.5,
      cy: 0.47,
      bw: 0.22,
      bh: 0.42,
      progress: 0.0,
      landmarks: this._defaultLandmarks(0.5, 0.47, 0.22, 0.42),
    };
    this.spring = {
      cx: 0.5,
      cy: 0.47,
      bw: 0.22,
      bh: 0.42,
      progress: 0.0,
      facePresence: 0.0,
      colorMode: 0.0,   // 0=cream, 1=gold, 2=sage, 3=rose
      pulseWave: 1.0,
      checkDraw: 0.0,
      sweepAngle: -Math.PI / 2,
      landmarks: this._defaultLandmarks(0.5, 0.47, 0.22, 0.42),
    };
    this._lastStateKey = "IDLE";
    this._lastFrameTime = performance.now();

    this._setupCanvasResize();
    if (this.ctx) {
      requestAnimationFrame((t) => this._renderLoop(t));
    }
  }

  _defaultLandmarks(cx, cy, bw, bh) {
    const x0 = cx - bw * 0.5;
    const y0 = cy - bh * 0.5;
    return [
      [x0 + bw * 0.34, y0 + bh * 0.38], // Right eye
      [x0 + bw * 0.66, y0 + bh * 0.38], // Left eye
      [x0 + bw * 0.50, y0 + bh * 0.56], // Nose tip
      [x0 + bw * 0.38, y0 + bh * 0.74], // Right mouth corner
      [x0 + bw * 0.62, y0 + bh * 0.74], // Left mouth corner
    ];
  }

  _setupCanvasResize() {
    const syncSize = () => {
      if (!this.canvas || !this.cameraViewport) return;
      const rect = this.cameraViewport.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.viewW = rect.width;
      this.viewH = rect.height;
      this.canvas.width = Math.round(rect.width * dpr);
      this.canvas.height = Math.round(rect.height * dpr);
      if (this.ctx) {
        this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      }
    };
    syncSize();
    if (typeof ResizeObserver !== "undefined" && this.cameraViewport) {
      this._ro = new ResizeObserver(syncSize);
      this._ro.observe(this.cameraViewport);
    } else {
      window.addEventListener("resize", syncSize);
    }
  }

  update(telemetry) {
    // 1. Diagnostic Telemetry Strip
    if (this.fpsEl) this.fpsEl.textContent = (telemetry.fps || 30.0).toFixed(1);
    if (this.latEl) this.latEl.textContent = `${(telemetry.cycle_ms || 23.4).toFixed(1)}ms`;
    if (this.hwEl && telemetry.camera_name) this.hwEl.textContent = telemetry.camera_name;
    if (this.attemptEl) this.attemptEl.textContent = telemetry.attempt_id || "---";
    if (this.versionEl) this.versionEl.textContent = `v${telemetry.state_version || 1}`;

    const state = telemetry.ui_state || "IDLE";
    this.stateKey = state;

    // Trigger celebration shockwave & checkmark trace cleanly on verification transition
    if (state !== this._lastStateKey) {
      if (state === "VERIFIED_READY" || state === "ATTENDANCE_RECORDED" || state === "VERIFIED") {
        this.spring.pulseWave = 0.0;
        this.spring.checkDraw = 0.0;
      } else if (state === "IDLE" || state === "WAITING_FOR_NEXT_STUDENT") {
        this.spring.checkDraw = 0.0;
      }
      this._lastStateKey = state;
    }

    // 2. Morphing Dynamic Island Capsule Labels (Clean institutional wording)
    if (this.reticleStatusText) {
      if (state === "IDLE") {
        this.reticleStatusText.textContent = "Ready for Check-In";
      } else if (state === "FACE_DETECTED") {
        this.reticleStatusText.textContent = "Centering Biometrics...";
      } else if (state === "LIVENESS_CHALLENGE") {
        const isSingle = telemetry.liveness_step === "1/1";
        const step = isSingle ? "1/1" : (telemetry.step1_done ? "2/2" : "1/2");
        const activeAct = isSingle || !telemetry.step1_done ? telemetry.step1_action : telemetry.step2_action;
        const actLabel = this._humanActionName(activeAct);
        this.reticleStatusText.textContent = actLabel ? `${actLabel} • ${step}` : `Quick Check ${step}`;
      } else if (state === "AUTHENTICATING") {
        if (telemetry.liveness_step && String(telemetry.liveness_step).startsWith("PAD_")) {
          const prog = String(telemetry.liveness_step).replace("PAD_", "");
          this.reticleStatusText.textContent = `Anti-Spoof Check • ${prog}`;
        } else {
          this.reticleStatusText.textContent = "Matching Identity...";
        }
      } else if (state === "VERIFIED_READY") {
        this.reticleStatusText.textContent = telemetry.student_name
          ? `${telemetry.student_name} Verified`
          : "Identity Confirmed";
      } else if (state === "ATTENDANCE_RECORDED" || state === "VERIFIED") {
        this.reticleStatusText.textContent = "Checked In • Present";
      } else if (state === "WAITING_FOR_NEXT_STUDENT") {
        this.reticleStatusText.textContent = "Please Step Aside";
      } else if (state === "SPOOF_SUSPECTED") {
        this.reticleStatusText.textContent = "Security Alert";
      } else {
        this.reticleStatusText.textContent = state.replace(/_/g, " ");
      }
    }

    if (this.islandConfidenceBadge) {
      if ((state === "VERIFIED_READY" || state === "ATTENDANCE_RECORDED") && telemetry.similarity_score > 0) {
        this.islandConfidenceBadge.textContent = `${Math.round(telemetry.similarity_score * 100)}% MATCH`;
        this.islandConfidenceBadge.style.display = "inline-block";
      } else if (state === "LIVENESS_CHALLENGE" && telemetry.remaining_seconds != null) {
        this.islandConfidenceBadge.textContent = `${Number(telemetry.remaining_seconds).toFixed(0)}s`;
        this.islandConfidenceBadge.style.display = "inline-block";
      } else {
        this.islandConfidenceBadge.style.display = "none";
      }
    }

    // 3. Target Bounding Box, Normalized 5-Point Landmarks & Progress
    const fw = telemetry.frame_width || 1280;
    const fh = telemetry.frame_height || 720;

    if (telemetry.face_bbox && Array.isArray(telemetry.face_bbox) && telemetry.face_bbox.length === 4) {
      const [bx, by, bw, bh] = telemetry.face_bbox;
      this.hasFace = true;
      this.target.cx = clamp((bx + bw * 0.5) / fw, 0.12, 0.88);
      this.target.cy = clamp((by + bh * 0.5) / fh, 0.14, 0.86);
      this.target.bw = clamp(bw / fw, 0.08, 0.65);
      this.target.bh = clamp(bh / fh, 0.12, 0.78);

      if (Array.isArray(telemetry.face_landmarks) && telemetry.face_landmarks.length === 5) {
        this.target.landmarks = telemetry.face_landmarks.map(([lx, ly]) => [
          clamp(lx / fw, 0.02, 0.98),
          clamp(ly / fh, 0.02, 0.98),
        ]);
      } else {
        this.target.landmarks = this._defaultLandmarks(
          this.target.cx,
          this.target.cy,
          this.target.bw,
          this.target.bh
        );
      }

      // Sync optional Inspector debug tracker
      if (this.faceTracker) {
        this.faceTracker.dataset.hasBox = "true";
        this.faceTracker.style.left = `${clamp((bx / fw) * 100, 0, 95)}%`;
        this.faceTracker.style.top = `${clamp((by / fh) * 100, 0, 95)}%`;
        this.faceTracker.style.width = `${clamp((bw / fw) * 100, 5, 90)}%`;
        this.faceTracker.style.height = `${clamp((bh / fh) * 100, 5, 90)}%`;
        if (this.trackerLabel) {
          if (telemetry.student_name && telemetry.ready_to_authorize) {
            this.trackerLabel.textContent = `${telemetry.student_name} • ${((telemetry.similarity_score || 0.85) * 100).toFixed(0)}%`;
          } else if (telemetry.student_id) {
            this.trackerLabel.textContent = `${telemetry.student_id}`;
          } else {
            this.trackerLabel.textContent = "FACE LOCKED";
          }
        }
      }
    } else {
      this.hasFace = false;
      this.target.cx = 0.5;
      this.target.cy = 0.47;
      this.target.bw = 0.22;
      this.target.bh = 0.42;
      this.target.landmarks = this._defaultLandmarks(0.5, 0.47, 0.22, 0.42);
      if (this.faceTracker) {
        this.faceTracker.dataset.hasBox = "false";
      }
    }

    // Ring completion progress
    if (state === "VERIFIED_READY" || state === "ATTENDANCE_RECORDED" || state === "VERIFIED") {
      this.target.progress = 1.0;
    } else if (state === "AUTHENTICATING") {
      this.target.progress = 0.92;
    } else if (state === "LIVENESS_CHALLENGE") {
      this.target.progress = telemetry.step1_done ? 0.68 : 0.34;
    } else if (state === "FACE_DETECTED") {
      this.target.progress = 0.16;
    } else {
      this.target.progress = 0.0;
    }

    // 4. Floating Obsidian Guidance HUD
    const isChallenging =
      state === "LIVENESS_CHALLENGE" || telemetry.stage === "LIVENESS_EVALUATING";

    if (isChallenging && this.challengeHud) {
      this.challengeHud.style.display = "flex";
      this.challengePrompt.textContent = telemetry.liveness_prompt || "Turn your head gently";

      const isSingle = telemetry.liveness_step === "1/1";
      const currentStep = isSingle ? "1" : (telemetry.step1_done ? "2" : "1");
      const totalSteps = isSingle ? "1" : "2";
      this.challengeSubtitle.textContent = `Quick Turn Check • Step ${currentStep} of ${totalSteps}`;

      const rem = telemetry.remaining_seconds != null ? telemetry.remaining_seconds : 12.0;
      this.challengeTimer.textContent = `${rem.toFixed(1)}s`;

      const activeAction = (isSingle || !telemetry.step1_done) ? telemetry.step1_action : telemetry.step2_action;
      if (this.directionIcon && activeAction) {
        this.directionIcon.innerHTML = DIRECTION_ICONS[activeAction] || DIRECTION_ICONS.TURN_RIGHT;
      }

      if (this.step1Indicator && this.step2Indicator) {
        if (isSingle) {
          this.step1Indicator.className = "step-pill step-active";
          this.step1Indicator.textContent = "Slight Turn";
          this.step2Indicator.style.display = "none";
        } else {
          this.step2Indicator.style.display = "";
          if (telemetry.step1_done) {
            this.step1Indicator.className = "step-pill step-done";
            this.step1Indicator.textContent = "Step 1 ✓";
            this.step2Indicator.className = "step-pill step-active";
            this.step2Indicator.textContent = "Step 2";
          } else {
            this.step1Indicator.className = "step-pill step-active";
            this.step1Indicator.textContent = "Step 1";
            this.step2Indicator.className = "step-pill step-pending";
            this.step2Indicator.textContent = "Step 2";
          }
        }
      }

      if (this.progressBar) {
        const maxWindow = isSingle ? 12.0 : 18.0;
        const pct = clamp(((maxWindow - rem) / maxWindow) * 100, 8, 100);
        this.progressBar.style.width = `${pct}%`;
      }
    } else if (this.challengeHud) {
      this.challengeHud.style.display = "none";
    }
  }

  _humanActionName(act) {
    if (!act) return "";
    const s = String(act).toUpperCase();
    if (s.includes("LEFT")) return "Turn Slightly Left";
    if (s.includes("RIGHT")) return "Turn Slightly Right";
    if (s.includes("UP")) return "Tilt Slightly Up";
    if (s.includes("DOWN")) return "Tilt Slightly Down";
    return "";
  }

  _resolveColorForState(state) {
    if (state === "VERIFIED_READY" || state === "ATTENDANCE_RECORDED" || state === "VERIFIED") {
      return PALETTE.sage;
    }
    if (state === "SPOOF_SUSPECTED") {
      return PALETTE.rose;
    }
    if (
      state === "FACE_DETECTED" ||
      state === "LIVENESS_CHALLENGE" ||
      state === "AUTHENTICATING" ||
      state === "POOR_QUALITY" ||
      state === "AMBIGUOUS"
    ) {
      return PALETTE.gold;
    }
    return PALETTE.cream;
  }

  _renderLoop(now) {
    const dt = clamp((now - this._lastFrameTime) / 1000, 0.001, 0.05);
    this._lastFrameTime = now;
    const sp = this.spring;

    // Critically-damped exponential spring tracking
    const posSpeed = this.reducedMotion ? 40 : 12.5;
    sp.cx = smoothExp(sp.cx, this.target.cx, posSpeed, dt);
    sp.cy = smoothExp(sp.cy, this.target.cy, posSpeed, dt);
    sp.bw = smoothExp(sp.bw, this.target.bw, posSpeed, dt);
    sp.bh = smoothExp(sp.bh, this.target.bh, posSpeed, dt);
    sp.progress = smoothExp(sp.progress, this.target.progress, 9.0, dt);
    sp.facePresence = smoothExp(sp.facePresence, this.hasFace ? 1.0 : 0.0, 10.0, dt);

    for (let i = 0; i < 5; i++) {
      sp.landmarks[i][0] = smoothExp(sp.landmarks[i][0], this.target.landmarks[i][0], 15.0, dt);
      sp.landmarks[i][1] = smoothExp(sp.landmarks[i][1], this.target.landmarks[i][1], 15.0, dt);
    }

    if (!this.reducedMotion) {
      sp.sweepAngle = (sp.sweepAngle + dt * 2.1) % (Math.PI * 2);
      if (sp.pulseWave < 1.0) {
        sp.pulseWave = Math.min(1.0, sp.pulseWave + dt * 1.45);
      }
      if (
        this.stateKey === "VERIFIED_READY" ||
        this.stateKey === "ATTENDANCE_RECORDED" ||
        this.stateKey === "VERIFIED"
      ) {
        sp.checkDraw = Math.min(1.0, sp.checkDraw + dt * 3.2);
      }
    } else {
      sp.pulseWave = 1.0;
      sp.checkDraw = 1.0;
    }

    this._drawBiometricOverlay(now / 1000);
    requestAnimationFrame((t) => this._renderLoop(t));
  }

  _drawBiometricOverlay(tSec) {
    const ctx = this.ctx;
    if (!ctx) return;

    const W = this.viewW;
    const H = this.viewH;
    ctx.clearRect(0, 0, W, H);

    const sp = this.spring;
    const pxCx = sp.cx * W;
    const pxCy = sp.cy * H;
    const pxW = sp.bw * W;
    const pxH = sp.bh * H;

    const activeRgb = this._resolveColorForState(this.stateKey);
    const isVerified =
      this.stateKey === "VERIFIED_READY" ||
      this.stateKey === "ATTENDANCE_RECORDED" ||
      this.stateKey === "VERIFIED";
    const isActiveScan =
      this.stateKey === "FACE_DETECTED" ||
      this.stateKey === "LIVENESS_CHALLENGE" ||
      this.stateKey === "AUTHENTICATING";

    // Subtle breathing on ring radius in idle/scan
    const breathe = this.reducedMotion ? 1.0 : 1.0 + Math.sin(tSec * 2.4) * 0.015;
    const baseR = clamp(Math.max(pxW, pxH) * 0.68, 86, Math.min(W, H) * 0.40);
    const ringR = baseR * (isVerified ? 0.96 : breathe);

    // 1. Expanding Verification Shockwave Pulse
    if (sp.pulseWave < 1.0) {
      const easeOut = 1 - Math.pow(1 - sp.pulseWave, 3);
      const rippleR = ringR + easeOut * 64;
      ctx.beginPath();
      ctx.arc(pxCx, pxCy, rippleR, 0, Math.PI * 2);
      ctx.strokeStyle = rgba(PALETTE.sage, (1 - easeOut) * 0.55);
      ctx.lineWidth = 2.4;
      ctx.stroke();
    }

    // 2. Apple Face-ID 60-Segment Radial Biometric Aperture
    const TICK_COUNT = 60;
    const startAngle = -Math.PI / 2;
    const litCutoff = sp.progress * TICK_COUNT;

    ctx.save();
    ctx.lineCap = "round";
    for (let i = 0; i < TICK_COUNT; i++) {
      const frac = i / TICK_COUNT;
      const theta = startAngle + frac * Math.PI * 2;
      const cosT = Math.cos(theta);
      const sinT = Math.sin(theta);

      const isLit = i < litCutoff;
      // Optical sweep angular proximity highlight
      let sweepDist = Math.abs(Math.atan2(Math.sin(theta - sp.sweepAngle), Math.cos(theta - sp.sweepAngle)));
      const sweepGlow = isActiveScan ? Math.max(0, 1 - sweepDist / 0.55) : 0;

      let tickRgb = PALETTE.cream;
      let alpha = 0.20;
      let tickLen = 7.5;
      let tickWidth = 1.6;

      if (this.stateKey === "SPOOF_SUSPECTED") {
        tickRgb = PALETTE.rose;
        alpha = 0.4 + 0.35 * Math.abs(Math.sin(tSec * 4 + frac * 6));
        tickLen = 10.5;
        tickWidth = 2.2;
      } else if (isVerified) {
        tickRgb = PALETTE.sage;
        alpha = 0.92;
        tickLen = 11.5;
        tickWidth = 2.3;
      } else if (isLit) {
        tickRgb = PALETTE.gold;
        alpha = 0.88 + 0.12 * sweepGlow;
        tickLen = 11.0 + sweepGlow * 2.5;
        tickWidth = 2.2;
      } else if (isActiveScan) {
        tickRgb = mixRgb(PALETTE.cream, PALETTE.gold, sweepGlow);
        alpha = 0.22 + 0.58 * sweepGlow;
        tickLen = 8.0 + sweepGlow * 3.0;
        tickWidth = 1.7 + sweepGlow * 0.5;
      } else {
        // Calm idle optical shimmer
        const wave = 0.5 + 0.5 * Math.sin(tSec * 1.9 - theta * 2);
        alpha = 0.14 + 0.16 * wave;
      }

      const rInner = ringR - tickLen * 0.5;
      const rOuter = ringR + tickLen * 0.5;
      ctx.beginPath();
      ctx.moveTo(pxCx + cosT * rInner, pxCy + sinT * rInner);
      ctx.lineTo(pxCx + cosT * rOuter, pxCy + sinT * rOuter);
      ctx.strokeStyle = rgba(tickRgb, alpha);
      ctx.lineWidth = tickWidth;
      ctx.stroke();
    }
    ctx.restore();

    // 3. Soft Inner Optical Sweep Halo (when scanning)
    if (isActiveScan && !this.reducedMotion) {
      ctx.save();
      ctx.beginPath();
      ctx.arc(pxCx, pxCy, ringR - 14, sp.sweepAngle - 0.65, sp.sweepAngle + 0.2);
      ctx.strokeStyle = rgba(PALETTE.gold, 0.52);
      ctx.lineWidth = 2.2;
      ctx.lineCap = "round";
      ctx.stroke();
      ctx.restore();
    }

    // 4. Rounded Corner Snap Brackets + Real 5-Point Facial Landmark Lattice (when face detected)
    if (sp.facePresence > 0.04) {
      const boxPadX = pxW * 0.54;
      const boxPadY = pxH * 0.56;
      const left = pxCx - boxPadX;
      const top = pxCy - boxPadY;
      const bw = boxPadX * 2;
      const bh = boxPadY * 2;
      const cornerLen = clamp(Math.min(bw, bh) * 0.18, 14, 28);
      const cornerR = 10;

      ctx.save();
      ctx.strokeStyle = rgba(activeRgb, 0.72 * sp.facePresence);
      ctx.lineWidth = 2.2;
      ctx.lineCap = "round";

      // Top-left bracket
      ctx.beginPath();
      ctx.moveTo(left, top + cornerLen);
      ctx.lineTo(left, top + cornerR);
      ctx.quadraticCurveTo(left, top, left + cornerR, top);
      ctx.lineTo(left + cornerLen, top);
      ctx.stroke();

      // Top-right bracket
      ctx.beginPath();
      ctx.moveTo(left + bw - cornerLen, top);
      ctx.lineTo(left + bw - cornerR, top);
      ctx.quadraticCurveTo(left + bw, top, left + bw, top + cornerR);
      ctx.lineTo(left + bw, top + cornerLen);
      ctx.stroke();

      // Bottom-left bracket
      ctx.beginPath();
      ctx.moveTo(left, top + bh - cornerLen);
      ctx.lineTo(left, top + bh - cornerR);
      ctx.quadraticCurveTo(left, top + bh, left + cornerR, top + bh);
      ctx.lineTo(left + cornerLen, top + bh);
      ctx.stroke();

      // Bottom-right bracket
      ctx.beginPath();
      ctx.moveTo(left + bw - cornerLen, top + bh);
      ctx.lineTo(left + bw - cornerR, top + bh);
      ctx.quadraticCurveTo(left + bw, top + bh, left + bw, top + bh - cornerR);
      ctx.lineTo(left + bw, top + bh - cornerLen);
      ctx.stroke();

      // 5-Point Optical Facial Landmark Lattice
      const pts = sp.landmarks.map(([nx, ny]) => [nx * W, ny * H]);
      const eyeMid = [(pts[0][0] + pts[1][0]) * 0.5, (pts[0][1] + pts[1][1]) * 0.5];
      const edges = [
        [pts[0], pts[1]],
        [eyeMid, pts[2]],
        [pts[2], pts[3]],
        [pts[2], pts[4]],
        [pts[3], pts[4]],
        [pts[0], pts[3]],
        [pts[1], pts[4]],
      ];

      const meshAlpha = (isVerified ? 0.35 : 0.45) * sp.facePresence;
      ctx.strokeStyle = rgba(activeRgb, meshAlpha);
      ctx.lineWidth = 0.9;
      for (const [p1, p2] of edges) {
        ctx.beginPath();
        ctx.moveTo(p1[0], p1[1]);
        ctx.lineTo(p2[0], p2[1]);
        ctx.stroke();
      }

      // Landmark anchor nodes
      for (const [px, py] of pts) {
        ctx.beginPath();
        ctx.arc(px, py, 4.4, 0, Math.PI * 2);
        ctx.fillStyle = rgba(activeRgb, 0.22 * sp.facePresence);
        ctx.fill();

        ctx.beginPath();
        ctx.arc(px, py, 2.0, 0, Math.PI * 2);
        ctx.fillStyle = rgba(activeRgb, 0.92 * sp.facePresence);
        ctx.fill();
      }
      ctx.restore();
    }

    // 5. Face-ID Verification Checkmark Lock Badge above Ring
    if (isVerified && sp.checkDraw > 0.02) {
      const badgeX = pxCx;
      const badgeY = Math.max(76, pxCy - ringR - 18);
      const badgeR = 16;

      ctx.save();
      ctx.beginPath();
      ctx.arc(badgeX, badgeY, badgeR, 0, Math.PI * 2);
      ctx.fillStyle = rgba(PALETTE.sage, 0.96);
      ctx.fill();

      // Progressive SVG-style checkmark draw
      const p = clamp(sp.checkDraw, 0, 1);
      ctx.strokeStyle = rgba(PALETTE.obsidian, 1.0);
      ctx.lineWidth = 2.6;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";

      ctx.beginPath();
      const x1 = badgeX - 6.5;
      const y1 = badgeY + 0.5;
      const x2 = badgeX - 1.5;
      const y2 = badgeY + 5.5;
      const x3 = badgeX + 7.0;
      const y3 = badgeY - 5.0;

      if (p <= 0.45) {
        const k = p / 0.45;
        ctx.moveTo(x1, y1);
        ctx.lineTo(x1 + (x2 - x1) * k, y1 + (y2 - y1) * k);
      } else {
        const k = (p - 0.45) / 0.55;
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.lineTo(x2 + (x3 - x2) * k, y2 + (y3 - y2) * k);
      }
      ctx.stroke();
      ctx.restore();
    }
  }
}
