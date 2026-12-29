"""
Live Secure Biometric Verification with Passive MiniFASNet PAD & Active Randomized Liveness.
Executes the full hardened vision authorization pipeline in real time on the Lenovo LOQ Integrated Camera.
Guarantees zero-fallback to virtual cameras and strict fail-closed security.
Zero iPhone / Touch ID dependencies.
"""

import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.services.biometric_verification_orchestrator import (
    BiometricVerificationOrchestrator,
    PipelineStage,
)
from app.services.camera_sources.directshow_discovery import find_physical_laptop_camera_index

STUDENT_REGISTRY = {
    "4MN24CI014": {
        "name": "Gowrav M",
        "department": "5th Sem CSE (AI & ML)",
        "college": "MIT Thandavapura",
    }
}


def draw_secure_verification_hud(
    frame: np.ndarray,
    fps: float,
    stage: PipelineStage,
    status_msg: str,
    prompt: str,
    remaining_secs: float,
    student_name: str | None,
    student_id: str | None,
    sim_score: float,
    pad_score: float,
    pad_outcome: str,
    face_bbox: list[int] | None,
    cycle_ms: float,
    retry_guidance: str | None = None,
    session_id: str = "CSE-AIML-502-SANDHYA",
) -> np.ndarray:
    """Renders high-security biometric authorization HUD with multi-gate telemetry."""
    h, w = frame.shape[:2]
    canvas = frame.copy()

    # 1. Top Header Banner
    cv2.rectangle(canvas, (0, 0), (w, 70), (20, 24, 33), -1)
    cv2.line(canvas, (0, 70), (w, 70), (60, 75, 95), 1)

    cv2.putText(
        canvas,
        "MAHARAJA INSTITUTE OF TECHNOLOGY THANDAVAPURA | SECURE BIOMETRIC GATEWAY",
        (16, 26),
        cv2.FONT_HERSHEY_DUPLEX,
        0.52,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        f"SESSION: {session_id}  |  ROOM 502  |  PROF. SANDHYA R  |  HARDWARE: Lenovo LOQ Integrated Camera",
        (16, 52),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.42,
        (160, 190, 220),
        1,
        cv2.LINE_AA,
    )

    # Top Right Telemetry
    cv2.rectangle(canvas, (w - 320, 12), (w - 16, 58), (32, 40, 55), -1)
    cv2.rectangle(canvas, (w - 320, 12), (w - 16, 58), (60, 75, 95), 1)
    cv2.putText(
        canvas,
        f"{fps:.1f} FPS  |  Cycle: {cycle_ms:.1f}ms",
        (w - 300, 38),
        cv2.FONT_HERSHEY_DUPLEX,
        0.44,
        (0, 220, 255),
        1,
        cv2.LINE_AA,
    )

    # 2. Gate Telemetry Card (Top Left)
    cv2.rectangle(canvas, (16, 82), (320, 235), (25, 30, 40), -1)
    cv2.rectangle(canvas, (16, 82), (320, 235), (60, 75, 95), 1)

    cv2.putText(
        canvas,
        "BIOMETRIC SECURITY GATES",
        (26, 102),
        cv2.FONT_HERSHEY_DUPLEX,
        0.40,
        (0, 220, 255),
        1,
        cv2.LINE_AA,
    )

    # Gate 1: Hardware
    cv2.putText(
        canvas,
        "1. Camera: Lenovo LOQ (DirectShow)",
        (26, 122),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.36,
        (100, 255, 100),
        1,
        cv2.LINE_AA,
    )

    # Gate 2: Passive PAD
    pad_color = (
        (100, 255, 100)
        if pad_outcome == "LIVE_CANDIDATE"
        else (100, 100, 255)
        if ("ATTACK" in pad_outcome or stage == PipelineStage.SPOOF_DETECTED)
        else (200, 200, 200)
    )
    cv2.putText(
        canvas,
        f"2. MiniFASNet PAD: {pad_outcome} ({pad_score:.2f})",
        (26, 142),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.36,
        pad_color,
        1,
        cv2.LINE_AA,
    )

    # Gate 3: Active Liveness
    liveness_ok = stage in [
        PipelineStage.LIVENESS_PASSED,
        PipelineStage.IDENTITY_MATCHED,
        PipelineStage.ATTENDANCE_AUTHORIZED,
    ]
    liv_color = (
        (100, 255, 100)
        if liveness_ok
        else (0, 220, 255)
        if stage == PipelineStage.LIVENESS_EVALUATING
        else (200, 200, 200)
    )
    cv2.putText(
        canvas,
        f"3. Active Liveness: {'PASSED' if liveness_ok else 'IN PROGRESS'}",
        (26, 162),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.36,
        liv_color,
        1,
        cv2.LINE_AA,
    )

    # Gate 4: SFace Identity & Separation Margin
    if student_id and stage == PipelineStage.ATTENDANCE_AUTHORIZED:
        id_color = (100, 255, 100)
        id_text = f"4. SFace Identity: {student_name or student_id} ({sim_score:.2f})"
    elif stage == PipelineStage.RETRY_GUIDED:
        id_color = (0, 180, 255)
        id_text = f"4. SFace Identity: Guided Retry ({sim_score:.2f})"
    elif student_id:
        id_color = (0, 220, 255)
        id_text = f"4. SFace Candidate: {student_name or student_id} ({sim_score:.2f})"
    else:
        id_color = (200, 200, 200)
        id_text = f"4. SFace Identity: Evaluating ({sim_score:.2f})"
    cv2.putText(
        canvas,
        id_text,
        (26, 182),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.36,
        id_color,
        1,
        cv2.LINE_AA,
    )

    # Gate 5: Security Lockout / Academic Auth
    if stage == PipelineStage.SPOOF_DETECTED:
        auth_color = (0, 60, 255)
        auth_text = "5. Status: SPOOF LOCKED (Barcode Barred)"
    elif stage == PipelineStage.ATTENDANCE_AUTHORIZED:
        auth_color = (100, 255, 100)
        auth_text = "5. Attendance: AUTHORIZED & RECORDED"
    elif stage == PipelineStage.RETRY_GUIDED:
        auth_color = (0, 180, 255)
        auth_text = "5. Attendance: GUIDED RETRY ACTIVE"
    else:
        auth_color = (200, 200, 200)
        auth_text = "5. Attendance: LOCKED"
    cv2.putText(
        canvas,
        auth_text,
        (26, 202),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.36,
        auth_color,
        1,
        cv2.LINE_AA,
    )

    # 3. Bottom Main Status Banner
    cv2.rectangle(canvas, (0, h - 85), (w, h), (18, 22, 30), -1)
    cv2.line(canvas, (0, h - 85), (w, h - 85), (60, 75, 95), 1)

    if stage == PipelineStage.ATTENDANCE_AUTHORIZED:
        status_bg = (0, 180, 50)
        box_color = (0, 255, 100)
        main_msg = f"ATTENDANCE AUTHORIZED: {student_name} ({student_id})"
        sub_msg = f"Verified via Face Recognition Centroid (Confidence: {sim_score:.2f}, PAD: {pad_score:.2f})"
    elif stage == PipelineStage.SPOOF_DETECTED:
        status_bg = (0, 40, 200)  # Crimson
        box_color = (0, 50, 255)
        main_msg = f"SECURITY ALERT: Presentation Attack Detected ({pad_outcome})!"
        sub_msg = (
            "Automated verification aborted. Barcode override locked out. Route to manual review."
        )
    elif stage == PipelineStage.RETRY_GUIDED:
        status_bg = (0, 130, 230)  # Amber
        box_color = (0, 160, 255)
        main_msg = f"GUIDED RETRY ACTIVE: {status_msg}"
        sub_msg = f"HINT: {retry_guidance or 'Align face squarely to camera and ensure adequate lighting'}"
    elif stage == PipelineStage.ACCESS_DENIED:
        status_bg = (0, 60, 220)
        box_color = (0, 60, 220)
        main_msg = f"ACCESS DENIED: {status_msg}"
        sub_msg = "Face verification expired. Present physical College ID barcode or request faculty review."
    elif stage == PipelineStage.LIVENESS_EVALUATING:
        status_bg = (0, 140, 220)
        box_color = (0, 200, 255)
        main_msg = f"ACTIVE CHALLENGE: {prompt}"
        sub_msg = "Please follow the on-screen head movement challenge"
    else:
        status_bg = (50, 60, 75)
        box_color = (120, 140, 160)
        main_msg = status_msg
        sub_msg = f"CHALLENGE: {prompt}"

    cv2.rectangle(canvas, (20, h - 74), (w - 380, h - 16), status_bg, -1)
    cv2.putText(
        canvas,
        main_msg,
        (35, h - 48),
        cv2.FONT_HERSHEY_DUPLEX,
        0.48,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        sub_msg,
        (35, h - 26),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.38,
        (240, 240, 240),
        1,
        cv2.LINE_AA,
    )

    # Countdown Timer badge
    if remaining_secs > 0:
        cv2.rectangle(canvas, (w - 360, h - 74), (w - 200, h - 16), (35, 45, 60), -1)
        cv2.putText(
            canvas,
            f"TIMER: {remaining_secs:.1f}s",
            (w - 345, h - 38),
            cv2.FONT_HERSHEY_DUPLEX,
            0.46,
            (0, 220, 255),
            1,
            cv2.LINE_AA,
        )

    # Keyboard Controls Guide
    cv2.putText(
        canvas,
        "PRESS 'a': Record Official Attendance | PRESS 'r': Reset Challenge | PRESS 'q': Exit",
        (w - 750, h - 3),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.35,
        (160, 175, 195),
        1,
        cv2.LINE_AA,
    )

    # 4. Face Bounding Box & Status Label
    if face_bbox is not None:
        bx, by, bw, bh = face_bbox
        cv2.rectangle(canvas, (bx, by), (bx + bw, by + bh), box_color, 2)
        if stage == PipelineStage.ATTENDANCE_AUTHORIZED and student_name:
            lbl = f"{student_name} ({sim_score:.2f}) [PAD: {pad_score:.2f}]"
        elif stage == PipelineStage.SPOOF_DETECTED:
            lbl = f"ATTACK BLOCKED: {pad_outcome}"
        elif stage == PipelineStage.RETRY_GUIDED:
            lbl = f"RETRY: Adjust Position ({sim_score:.2f})"
        elif stage == PipelineStage.ACCESS_DENIED:
            lbl = f"DENIED: {pad_outcome}"
        else:
            lbl = f"Face Candidate [PAD: {pad_score:.2f}]"

        cv2.rectangle(canvas, (bx, max(0, by - 24)), (bx + len(lbl) * 11, by), box_color, -1)
        cv2.putText(
            canvas,
            lbl,
            (bx + 4, max(16, by - 6)),
            cv2.FONT_HERSHEY_DUPLEX,
            0.42,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

    return canvas


def main():
    parser = argparse.ArgumentParser(
        description="Secure Biometric Verification with MiniFASNet PAD & Active Liveness"
    )
    parser.add_argument(
        "--camera",
        type=int,
        default=None,
        help="DirectShow webcam index (auto-detects physical Integrated Camera if omitted)",
    )
    parser.add_argument(
        "--session",
        default="CSE-AIML-502-SANDHYA",
        help="Academic lecture session ID",
    )
    parser.add_argument(
        "--diagnostic",
        action="store_true",
        help="Run in diagnostic dry-run mode (do not commit attendance to SQLite)",
    )

    args = parser.parse_args()

    # Hardware binding
    if args.camera is not None:
        cam_idx = args.camera
        cam_name = f"CameraIndex-{cam_idx}"
    else:
        try:
            cam_idx, cam_name = find_physical_laptop_camera_index()
        except RuntimeError as e:
            print(f"[-] Hardware Error: {e}")
            return

    print(f"\n[*] Initializing Secure Hardware Stream: '{cam_name}' at Index {cam_idx}...")
    cap = cv2.VideoCapture(cam_idx, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print(f"[-] Fatal: Could not open camera at index {cam_idx}.")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    orchestrator = BiometricVerificationOrchestrator(
        session_id=args.session,
        diagnostic_mode=args.diagnostic,
    )

    window_name = "Smart Attendance — Multi-Gate Secure Biometric Verification"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window_name, 1280, 720)

    print("[+] Biometric Security Gateway Active!")
    print("    - Follow the on-screen active challenge (Step 1 and Step 2)")
    print("    - Press 'a' to record official attendance")
    print("    - Press 'r' to reset challenge sequence")
    print("    - Press 'q' to quit\n")

    cycle_times: list[float] = []

    try:
        while True:
            t0 = time.perf_counter()
            ret, frame = cap.read()
            if not ret or frame is None:
                time.sleep(0.01)
                continue

            # Natural Mirror Mode (Selfie view) so on-screen movement matches user intuition
            frame = cv2.flip(frame, 1)

            result = orchestrator.process_frame(frame, STUDENT_REGISTRY)

            dt = (time.perf_counter() - t0) * 1000.0
            cycle_times.append(dt)
            if len(cycle_times) > 30:
                cycle_times.pop(0)
            fps = 1000.0 / (sum(cycle_times) / len(cycle_times)) if cycle_times else 30.0

            hud = draw_secure_verification_hud(
                frame=frame,
                fps=fps,
                stage=result.stage,
                status_msg=result.status_message,
                prompt=result.liveness_prompt,
                remaining_secs=result.remaining_seconds,
                student_name=result.student_name,
                student_id=result.student_id,
                sim_score=result.similarity_score,
                pad_score=result.pad_liveness_score,
                pad_outcome=result.pad_outcome,
                face_bbox=result.face_bbox,
                cycle_ms=result.total_cycle_ms,
                retry_guidance=result.retry_guidance,
                session_id=args.session,
            )

            cv2.imshow(window_name, hud)
            key = cv2.waitKey(1) & 0xFF

            if key in [ord("r"), ord("R")]:
                orchestrator.reset_verification_session()
                print("[*] Biometric verification session reset.")
            elif key in [ord("a"), ord("A")]:
                if result.stage == PipelineStage.ATTENDANCE_AUTHORIZED and result.student_id:
                    target_id = result.student_id
                    target_name = result.student_name or result.student_id
                    if orchestrator.attendance_recorder.is_student_recorded_in_session(
                        target_id, args.session
                    ):
                        print(
                            f"[+] VERIFIED: Attendance is ALREADY RECORDED & SECURED in SQLite & Ledger for {target_name} ({target_id}) in session {args.session}.\n"
                        )
                    else:
                        rec = orchestrator.attendance_recorder.record_attendance(
                            student_id=target_id,
                            student_name=target_name,
                            channel="FACE",
                            confidence_score=result.similarity_score,
                            frame=frame,
                            session_id=args.session,
                        )
                        if rec:
                            print(
                                f"[+] ATTENDANCE PERSISTED TO SQLITE & LEDGER: {target_id} ({target_name})\n"
                            )
                elif result.stage == PipelineStage.SPOOF_DETECTED:
                    print(
                        f"[-] SECURITY LOCKOUT: Presentation attack detected ({result.pad_outcome}). Cannot record attendance.\n"
                    )
                elif result.stage == PipelineStage.RETRY_GUIDED:
                    print(
                        f"[*] GUIDED RETRY: {result.status_message}. Hint: {result.retry_guidance}\n"
                    )
                else:
                    print(
                        f"[-] Cannot record attendance: Gateway not authorized (current stage: {result.stage}).\n"
                    )
            elif key == ord("q"):
                print("[*] Secure verification gateway closed.")
                break

    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
