/**
 * Authoritative UI States and Directional Visuals for the Classroom Attendance Kiosk
 */

export const UI_STATES = {
  IDLE: {
    heroClass: "hero-IDLE",
    title: "Ready for Check-In",
    message: "Step into frame and look toward the camera lens under natural room light.",
    footerHint: "Stand comfortably in front of the camera to start fast biometric check-in.",
  },
  CAMERA_UNAVAILABLE: {
    heroClass: "hero-SPOOF_SUSPECTED",
    title: "Camera Unavailable",
    message: "The classroom camera is disconnected or in use. Please notify your instructor.",
    footerHint: "Hardware status: Physical DirectShow camera stream unavailable.",
  },
  FACE_DETECTED: {
    heroClass: "hero-AUTHENTICATING",
    title: "Face Aligned",
    message: "Hold steady for a moment while framing and image clarity are confirmed.",
    footerHint: "Keep a natural expression and avoid strong backlight directly behind you.",
  },
  POOR_QUALITY: {
    heroClass: "hero-POOR_QUALITY",
    title: "Adjust Framing or Light",
    message: "The image is soft or backlit. Move slightly closer into even lighting.",
    footerHint: "Tip: Face toward room lighting so your eyes and eyebrows stay clearly visible.",
  },
  LIVENESS_CHALLENGE: {
    heroClass: "hero-LIVENESS_CHALLENGE",
    title: "Quick Turn Check",
    message: "Follow the slight left or right turn prompt shown on the camera feed.",
    footerHint: "Give one slight turn left or right before the countdown finishes.",
  },
  AUTHENTICATING: {
    heroClass: "hero-AUTHENTICATING",
    title: "Confirming Live Face",
    message: "Running 4-frame anti-spoof guard and matching against Section 5A registry...",
    footerHint: "Multi-frame MiniFASNet + SFace verification — keep looking naturally.",
  },
  VERIFIED_READY: {
    heroClass: "hero-VERIFIED_READY",
    title: "Identity Confirmed",
    message: "Checks passed. Auto-logging attendance now (or press Enter).",
    footerHint: "Auto-recording present mark — or press [Enter] to commit immediately.",
  },
  ATTENDANCE_RECORDED: {
    heroClass: "hero-ATTENDANCE_RECORDED",
    title: "Attendance Recorded",
    message: "You are marked PRESENT for this session. Have a great lecture!",
    footerHint: "Check-in saved securely to local durable ledger. Ready for the next student.",
  },
  VERIFIED: {
    heroClass: "hero-ATTENDANCE_RECORDED",
    title: "Attendance Confirmed",
    message: "Biometric verification succeeded and present status has been logged.",
    footerHint: "Recorded PRESENT. You may proceed to your seat.",
  },
  UNKNOWN_FACE: {
    heroClass: "hero-POOR_QUALITY",
    title: "Face Not Matched",
    message: "No match found in the Section 5A enrolled biometric gallery.",
    footerHint: "Retry in better lighting or use Barcode ID [B] if not yet enrolled.",
  },
  AMBIGUOUS: {
    heroClass: "hero-AMBIGUOUS",
    title: "Center Your Face",
    message: "Confidence too close to call cleanly. Look directly at the camera lens.",
    footerHint: "Remove hats or glare and hold steady centered in the optical ring.",
  },
  SPOOF_SUSPECTED: {
    heroClass: "hero-SPOOF_SUSPECTED",
    title: "Verification Paused",
    message: "Flat image or screen replay pattern detected. Automated check-in paused.",
    footerHint: "Security policy: Please contact your faculty instructor for assistance.",
  },
  BARCODE_FALLBACK: {
    heroClass: "hero-BARCODE_FALLBACK",
    title: "Use College ID Barcode",
    message: "Scan your physical student ID card or enter your USN via Barcode ID [B].",
    footerHint: "Press [B] or click Barcode ID to enter your institutional USN.",
  },
  FACULTY_REVIEW: {
    heroClass: "hero-SPOOF_SUSPECTED",
    title: "Instructor Review Required",
    message: "Verification could not be completed automatically. Please see your instructor.",
    footerHint: "Event logged cleanly. Manual faculty confirmation needed.",
  },
  OFFLINE: {
    heroClass: "hero-IDLE",
    title: "Offline Edge Mode",
    message: "Network offline. Verified attendance is queued safely in the local outbox.",
    footerHint: "Offline-first resilience active: queued marks sync automatically later.",
  },
  SYNC_PENDING: {
    heroClass: "hero-IDLE",
    title: "Syncing with Cloud",
    message: "Connection restored. Uploading queued check-ins from local outbox.",
    footerHint: "Durable outbox synchronization in progress.",
  },
  WAITING_FOR_NEXT_STUDENT: {
    heroClass: "hero-WAITING_FOR_NEXT_STUDENT",
    title: "Please Step Aside",
    message: "Attendance logged. Step out of frame briefly for the next student.",
    footerHint: "Frame clears automatically after 1.5 seconds of empty view.",
  },
  CHECKED_OUT: {
    heroClass: "hero-AMBIGUOUS",
    title: "Mid-Class Check-Out",
    message: "ID card scanned. Leaving classroom — return within the period to avoid Early Exit flag.",
    footerHint: "Scan ID barcode again on return (>2 exits automatically marks Absent).",
  },
  RE_ENTERED: {
    heroClass: "hero-ATTENDANCE_RECORDED",
    title: "Re-Entered Classroom",
    message: "Welcome back! Your re-entry and active stay duration have been updated.",
    footerHint: "Stay in class until period completion to keep >=75% duration compliance.",
  },
  AUTO_ABSENT_MAX_EXITS: {
    heroClass: "hero-SPOOF_SUSPECTED",
    title: "Marked Absent (>2 Exits)",
    message: "More than 2 check-outs recorded in a single period. Attendance updated to ABSENT.",
    footerHint: "See your course faculty if an emergency exception is required.",
  },
  ERROR: {
    heroClass: "hero-SPOOF_SUSPECTED",
    title: "Temporary Notice",
    message: "A momentary check-in interruption occurred. Please step back and retry.",
    footerHint: "Reset with [R] or notify your lab instructor if needed.",
  },
};

export const DIRECTION_ICONS = {
  TURN_LEFT: `<svg class="arrow-anim arrow-left" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><line x1="19" y1="12" x2="5" y2="12"></line><polyline points="12 19 5 12 12 5"></polyline></svg>`,
  TURN_RIGHT: `<svg class="arrow-anim arrow-right" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><line x1="5" y1="12" x2="19" y2="12"></line><polyline points="12 5 19 12 12 19"></polyline></svg>`,
  TILT_UP: `<svg class="arrow-anim arrow-up" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="19" x2="12" y2="5"></line><polyline points="5 12 12 5 19 12"></polyline></svg>`,
  TILT_DOWN: `<svg class="arrow-anim arrow-down" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19"></line><polyline points="19 12 12 19 5 12"></polyline></svg>`,
};
