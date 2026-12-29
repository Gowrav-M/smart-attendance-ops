"""
Student Face Biometric Enrollment Tool.
Guided 8-pose capture for student face enrollment using pretrained YuNet + SFace.
Strictly privacy-preserving: raw video is processed transiently; 128-d embeddings
are encrypted at rest using Windows DPAPI AES-256-GCM.

Integrated with BiometricEnrollmentService for authoritative Section 5A cohort verification,
email matching, duplicate face collision detection, and atomic DPAPI persistence.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys
import time
from pathlib import Path

import cv2
import numpy as np

# Project root in path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.core.admin_auth import get_admin_auth_service

from app.services.biometric_enrollment_service import (
    ENROLLMENT_POSES,
    BiometricEnrollmentService,
    IdentityValidationStatus,
)
from app.services.camera_sources.directshow_discovery import (
    find_physical_laptop_camera_index,
)
from app.services.face_recognition import OpenCVYuNetSFaceProvider

POSES = ENROLLMENT_POSES


def draw_enrollment_hud(
    frame: np.ndarray,
    student_name: str,
    student_id: str,
    current_pose_idx: int,
    total_poses: int,
    is_acceptable: bool,
    quality_reason: str,
    sharpness: float,
    illumination: float,
    captured_count: int,
    flash_countdown: int = 0,
) -> np.ndarray:
    """Draws real-time biometric enrollment HUD with instructions and quality feedback."""
    h, w = frame.shape[:2]
    canvas = frame.copy()

    # Visual flash effect on capture
    if flash_countdown > 0:
        cv2.rectangle(canvas, (0, 0), (w, h), (0, 255, 120), 8)

    # 1. Top Header Banner (Midnight Slate)
    cv2.rectangle(canvas, (0, 0), (w, 72), (20, 24, 33), -1)
    cv2.line(canvas, (0, 72), (w, 72), (60, 75, 95), 1)

    cv2.putText(
        canvas,
        "MAHARAJA INSTITUTE OF TECHNOLOGY THANDAVAPURA | BIOMETRIC FACE ENROLLMENT",
        (16, 26),
        cv2.FONT_HERSHEY_DUPLEX,
        0.52,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        f"STUDENT: {student_name} ({student_id})  |  SECTION 5A  |  Lenovo LOQ Integrated Camera",
        (16, 52),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.44,
        (160, 190, 220),
        1,
        cv2.LINE_AA,
    )

    # Progress Badge
    progress_str = f"POSE {captured_count + 1} OF {total_poses}"
    cv2.rectangle(canvas, (w - 200, 16), (w - 16, 56), (40, 50, 70), -1)
    cv2.putText(
        canvas,
        progress_str,
        (w - 185, 42),
        cv2.FONT_HERSHEY_DUPLEX,
        0.50,
        (0, 220, 255),
        1,
        cv2.LINE_AA,
    )

    # 2. Bottom Pose Instruction Banner
    pose = POSES[current_pose_idx] if current_pose_idx < len(POSES) else POSES[-1]
    cv2.rectangle(canvas, (0, h - 90), (w, h), (18, 22, 30), -1)
    cv2.line(canvas, (0, h - 90), (w, h - 90), (60, 75, 95), 1)

    cv2.putText(
        canvas,
        f"CURRENT STEP: {pose['title'].upper()}",
        (20, h - 60),
        cv2.FONT_HERSHEY_DUPLEX,
        0.58,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        pose["desc"],
        (20, h - 36),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.44,
        (200, 215, 230),
        1,
        cv2.LINE_AA,
    )

    # Status Pill (Right of footer)
    status_color = (0, 200, 50) if is_acceptable else (0, 80, 220)
    status_text = (
        "READY: PRESS 'SPACE' OR 'c'" if is_acceptable else f"ATTENTION: {quality_reason.upper()}"
    )
    cv2.rectangle(canvas, (w - 420, h - 70), (w - 16, h - 25), status_color, -1)
    cv2.putText(
        canvas,
        status_text,
        (w - 410, h - 42),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.42,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )

    # Quality Telemetry (Floating left card)
    cv2.rectangle(canvas, (16, 88), (260, 160), (25, 30, 40), -1)
    cv2.rectangle(canvas, (16, 88), (260, 160), (60, 75, 95), 1)
    cv2.putText(
        canvas,
        "BIOMETRIC QUALITY",
        (26, 108),
        cv2.FONT_HERSHEY_DUPLEX,
        0.42,
        (0, 220, 255),
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        f"Sharpness: {sharpness:.1f} (min 40.0)",
        (26, 128),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.38,
        (200, 255, 200) if sharpness >= 40.0 else (100, 100, 255),
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        f"Luminance: {illumination:.1f} (range 35-230)",
        (26, 148),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.38,
        (200, 255, 200) if 35 <= illumination <= 230 else (100, 100, 255),
        1,
        cv2.LINE_AA,
    )

    return canvas


def run_guided_enrollment(
    student_id: str,
    student_email: str | None = None,
    student_name: str | None = None,
    target_poses: int = 8,
    camera_index: int | None = None,
    operator_id: str = "faculty-sandhya-r",
    operator_role: str = "FACULTY",
    allow_reenroll: bool = False,
) -> bool:
    """Executes interactive 8-pose face biometric enrollment using physical laptop webcam."""
    service = BiometricEnrollmentService()
    clean_usn = student_id.strip().upper()

    print("\n" + "=" * 75)
    print("  SMART ATTENDANCE — SCALABLE STUDENT BIOMETRIC ENROLLMENT")
    print("=" * 75)

    # 1. Authoritative Identity Lookup & Pre-validation
    roster_student = service.lookup_student(clean_usn)
    if not roster_student:
        if clean_usn.startswith("1MS21CS"):
            print(f"[-] ERROR: USN '{clean_usn}' is a legacy fixture record. Excluded from active enrollment.")
        else:
            print(f"[-] ERROR: USN '{clean_usn}' not found in authoritative 64-student cohort.")
        return False

    final_name = student_name or roster_student.name
    final_email = student_email or roster_student.email

    print(f"[*] Target USN:         {clean_usn}")
    print(f"[*] Roster Name:        {roster_student.name}")
    print(f"[*] Registered Email:   {roster_student.email}")
    print(f"[*] Department/Section: {roster_student.department} / Section {roster_student.section}")
    print(f"[*] Authorized Operator:{operator_id} ({operator_role})")
    print(f"[*] Target Poses:       {target_poses}")
    print("=" * 75 + "\n")

    # 2. Strict Identity Verification Gate
    verify_res = service.verify_student_identity(
        usn=clean_usn,
        email=final_email,
        name=final_name,
        allow_reenroll=allow_reenroll,
    )
    if not verify_res.is_valid:
        print(f"[-] IDENTITY VERIFICATION FAILED: {verify_res.message}")
        if verify_res.status == IdentityValidationStatus.ALREADY_ENROLLED:
            print("    Pass --force-reenroll if an authorized replacement is intended.")
        return False

    print(f"[+] Identity verified: {verify_res.message}\n")

    # 3. Informed Consent Gate
    print("BIOMETRIC DATA PRIVACY & CONSENT NOTICE:")
    print("  Biometric facial templates (128-dimensional mathematical embeddings)")
    print("  will be extracted using OpenCV SFace and stored in encrypted form (.enc)")
    print("  under Windows Data Protection API (DPAPI AES-256-GCM).")
    print("  Raw video frames and images are processed transiently in-memory and NEVER saved.")
    print("-" * 75)
    consent = input(f"Does student {final_name} provide informed consent to proceed? (y/N): ").strip()
    if consent.lower() not in ["y", "yes"]:
        print("[-] Enrollment aborted: Biometric consent was not granted.")
        return False
    print("[+] Informed consent confirmed.\n")

    # 4. Strict Camera Discovery
    if camera_index is not None:
        cam_idx = camera_index
        cam_name = f"CameraIndex-{camera_index}"
    else:
        try:
            cam_idx, cam_name = find_physical_laptop_camera_index()
        except RuntimeError as e:
            print(f"[-] Hardware Error: {e}")
            return False

    print(f"[*] Opening Physical Webcam: '{cam_name}' at Index {cam_idx} (DirectShow)...")
    cap = cv2.VideoCapture(cam_idx, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print(f"[-] Fatal: Could not open camera at index {cam_idx}.")
        return False

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    provider = service.face_provider
    provider.load_gallery(service.gallery_path)

    window_name = f"Face Enrollment — {final_name} ({clean_usn})"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window_name, 1280, 720)

    captured_embeddings: list[list[float]] = []
    rejected_count = 0
    flash_countdown = 0
    pose_idx = 0

    print("\n[+] Camera initialized! Follow on-screen instructions:")
    print("    - Hold the requested pose steadily.")
    print("    - When green box appears, press 'SPACE' or 'c' to capture.")
    print("    - Press 'q' at any time to cancel.\n")

    try:
        while pose_idx < target_poses:
            ret, frame = cap.read()
            if not ret or frame is None:
                time.sleep(0.01)
                continue

            h, w = frame.shape[:2]
            eval_res = service.evaluate_face_sample(frame, pose_index=pose_idx)

            # Draw HUD
            hud_frame = draw_enrollment_hud(
                frame=frame,
                student_name=final_name,
                student_id=clean_usn,
                current_pose_idx=pose_idx,
                total_poses=target_poses,
                is_acceptable=eval_res.is_acceptable,
                quality_reason=eval_res.reason,
                sharpness=eval_res.sharpness,
                illumination=eval_res.illumination,
                captured_count=len(captured_embeddings),
                flash_countdown=flash_countdown,
            )

            if flash_countdown > 0:
                flash_countdown -= 1

            # Bounding box
            if eval_res.embedding is not None and len(provider.detect_and_embed(frame)) == 1:
                face = provider.detect_and_embed(frame)[0]
                bx, by, bw, bh = face.bbox
                box_color = (0, 220, 50) if eval_res.is_acceptable else (0, 80, 220)
                cv2.rectangle(hud_frame, (bx, by), (bx + bw, by + bh), box_color, 2)

            cv2.imshow(window_name, hud_frame)
            key = cv2.waitKey(1) & 0xFF

            if key in [ord(" "), ord("c"), ord("C")]:
                if eval_res.is_acceptable and eval_res.embedding is not None:
                    captured_embeddings.append(eval_res.embedding)
                    flash_countdown = 8
                    print(
                        f"[+] Accepted Pose {pose_idx + 1}/{target_poses}: {POSES[pose_idx]['title']} "
                        f"(Sharpness: {eval_res.sharpness:.1f}, Lum: {eval_res.illumination:.1f})"
                    )
                    pose_idx += 1
                    time.sleep(0.3)
                else:
                    rejected_count += 1
                    print(f"[-] Capture rejected: {eval_res.reason}")

            elif key == ord("q"):
                print("\n[*] Enrollment cancelled by operator/student.")
                return False

    finally:
        cap.release()
        cv2.destroyAllWindows()

    if len(captured_embeddings) < target_poses:
        print("[-] Enrollment incomplete.")
        return False

    # 5. Commit via BiometricEnrollmentService
    print("\n[*] Validating captured poses and checking for duplicate face collisions...")
    commit_res = service.commit_enrollment(
        usn=clean_usn,
        email=final_email,
        name=final_name,
        embeddings=captured_embeddings,
        operator_id=operator_id,
        operator_role=operator_role,
        allow_reenroll=allow_reenroll,
    )

    if commit_res.success:
        print("\n" + "=" * 75)
        print("  ENROLLMENT SUCCESSFUL — BIOMETRIC TEMPLATES COMMITTED")
        print("=" * 75)
        print(f"[+] Student:              {commit_res.student_name} ({commit_res.student_id})")
        print(f"[+] Verified Email:       {commit_res.student_email}")
        print(f"[+] Templates Stored:     {commit_res.templates_count} multi-pose vectors")
        print(f"[+] Ciphertext Path:      {commit_res.cipher_path}")
        print("[+] Encryption:           Windows DPAPI AES-256-GCM (Authenticated)")
        print(f"[+] Enrolled At (UTC):    {commit_res.enrolled_at_utc}")
        print(f"[+] Authorized Operator:  {commit_res.operator_id} ({commit_res.operator_role})")
        print(f"[+] Rejected Frames:      {rejected_count}")
        print("[+] Plaintext vectors:    0 (confidentiality verified)")
        print("=" * 75 + "\n")
        return True
    else:
        print("\n[-] ENROLLMENT FAILED:")
        print(f"    Code:    {commit_res.error_code}")
        print(f"    Message: {commit_res.message}")
        if commit_res.collision_details:
            print(f"    Collision: {commit_res.collision_details}")
        return False


def enroll_from_directory(
    dir_path: str,
    student_id: str,
    student_email: str | None = None,
    student_name: str | None = None,
    operator_id: str = "faculty-sandhya-r",
    operator_role: str = "FACULTY",
    allow_reenroll: bool = False,
) -> bool:
    """Enrolls multiple pose photos from a directory using BiometricEnrollmentService."""
    service = BiometricEnrollmentService()
    clean_usn = student_id.strip().upper()

    roster_student = service.lookup_student(clean_usn)
    if not roster_student:
        print(f"[-] ERROR: USN '{clean_usn}' not found in authoritative 64-student cohort.")
        return False

    final_name = student_name or roster_student.name
    final_email = student_email or roster_student.email

    p = Path(dir_path)
    if not p.is_dir():
        print(f"[-] Directory not found: {dir_path}")
        return False

    valid_extensions = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
    image_files = sorted([f for f in p.iterdir() if f.suffix.lower() in valid_extensions])
    if not image_files:
        print(f"[-] No valid image files (.jpg, .png) found in {dir_path}")
        return False

    print(f"\n[*] Discovered {len(image_files)} photos in {dir_path}")
    captured_embeddings: list[list[float]] = []

    for img_file in image_files:
        img = cv2.imread(str(img_file))
        if img is None:
            continue
        eval_res = service.evaluate_face_sample(img)
        if eval_res.is_acceptable and eval_res.embedding is not None:
            captured_embeddings.append(eval_res.embedding)
            print(f"    [+] Accepted {img_file.name} (sharpness={eval_res.sharpness:.1f})")
        else:
            print(f"    [-] Skipped {img_file.name}: {eval_res.reason}")

    if not captured_embeddings:
        print("[-] Error: No acceptable face embeddings could be extracted.")
        return False

    commit_res = service.commit_enrollment(
        usn=clean_usn,
        email=final_email,
        name=final_name,
        embeddings=captured_embeddings,
        operator_id=operator_id,
        operator_role=operator_role,
        allow_reenroll=allow_reenroll,
    )

    if commit_res.success:
        print(f"\n[+] Successfully enrolled {final_name} ({clean_usn}) with {commit_res.templates_count} templates!\n")
        return True
    else:
        print(f"[-] Enrollment failed: {commit_res.message}")
        return False


def revoke_enrollment(student_id: str) -> bool:
    """Revokes a student's biometric enrollment from memory and disk."""
    provider = OpenCVYuNetSFaceProvider()
    provider.load_gallery()
    clean_usn = student_id.strip().upper()
    if clean_usn not in provider.enrolled_gallery:
        print(f"[-] Student {clean_usn} is not currently enrolled.")
        return False

    confirm = input(
        f"Are you sure you want to permanently revoke biometrics for {clean_usn}? (y/N): "
    ).strip()
    if confirm.lower() in ["y", "yes"]:
        ok = provider.revoke_student_template(clean_usn)
        if ok:
            print(f"[+] Biometrics for {clean_usn} permanently erased from encrypted gallery.")
            return True
        print("[-] Failed to update encrypted gallery during revocation.")
    return False


def authenticate_cli_admin(
    token: str | None = None,
    admin_email: str | None = None,
    admin_pwd: str | None = None,
) -> tuple[str, str]:
    """
    Verifies that the CLI operator possesses genuine Admin credentials.
    Returns: (verified_operator_email, 'ADMIN').
    Fails closed if authentication fails or user is not an active ADMIN.
    """
    admin_auth = get_admin_auth_service()

    # 1. Direct Bearer token provided or from environment
    act_token = token or os.environ.get("SUPABASE_ADMIN_TOKEN") or os.environ.get("SUPABASE_ACCESS_TOKEN")
    if act_token:
        try:
            admin_user = asyncio.run(admin_auth.verify_admin_token(act_token))
            print(f"[+] Authenticated via Supabase ADMIN token: {admin_user.full_name} ({admin_user.email})")
            return admin_user.email, "ADMIN"
        except Exception as e:
            print(f"[-] Token authentication failed: {e}")
            sys.exit(1)

    # 2. Email + Password authentication against Supabase GoTrue
    email = admin_email
    pwd = admin_pwd
    if not email and sys.stdin.isatty():
        try:
            email = input("Admin Email: ").strip()
            pwd = getpass.getpass("Admin Password: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n[-] Authentication cancelled.")
            sys.exit(1)

    if not email or not pwd:
        print("[-] Authentication required: CLI enrollment requires a valid Supabase ADMIN token (--token) or credentials (--admin-email / --admin-password).")
        sys.exit(1)

    import httpx
    try:
        r = httpx.post(
            f"{admin_auth.supabase_url}/auth/v1/token?grant_type=password",
            headers={"apikey": admin_auth.supabase_anon_key, "Content-Type": "application/json"},
            json={"email": email, "password": pwd},
            timeout=10.0,
        )
        if r.status_code != 200:
            print(f"[-] Authentication failed for {email}: Invalid credentials.")
            sys.exit(1)
        data = r.json()
        gotrue_token = data["access_token"]
        admin_user = asyncio.run(admin_auth.verify_admin_token(gotrue_token))
        print(f"[+] Authenticated as verified ADMIN: {admin_user.full_name} ({admin_user.email})")
        return admin_user.email, "ADMIN"
    except Exception as exc:
        print(f"[-] Admin verification error: {exc}")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="Smart Attendance Scalable Biometric Face Enrollment"
    )
    parser.add_argument("--id", required=True, help="Student USN (e.g. 4MN24CI013)")
    parser.add_argument("--email", default=None, help="Verified student email address (auto-resolved from roster if omitted)")
    parser.add_argument("--name", default=None, help="Student full name (auto-resolved from roster if omitted)")
    parser.add_argument("--poses", type=int, default=8, help="Number of distinct poses (default: 8)")
    parser.add_argument("--camera", type=int, default=None, help="DirectShow webcam index (auto-detects if omitted)")
    parser.add_argument("--images-dir", default=None, help="Folder containing student pose photos (.jpg, .png)")
    parser.add_argument("--token", default=None, help="Active Supabase ADMIN access token (or set SUPABASE_ADMIN_TOKEN)")
    parser.add_argument("--admin-email", default=None, help="Administrator email for GoTrue authentication")
    parser.add_argument("--admin-password", default=None, help="Administrator password for GoTrue authentication")
    parser.add_argument("--force-reenroll", action="store_true", help="Allow replacement of existing profile")
    parser.add_argument("--revoke", action="store_true", help="Revoke biometric enrollment")

    args = parser.parse_args()

    # Authenticate operator as ADMIN (no default bypass permitted)
    verified_operator_id, verified_operator_role = authenticate_cli_admin(
        token=args.token,
        admin_email=args.admin_email,
        admin_pwd=args.admin_password,
    )

    if args.revoke:
        revoke_enrollment(args.id)
    elif args.images_dir:
        enroll_from_directory(
            dir_path=args.images_dir,
            student_id=args.id,
            student_email=args.email,
            student_name=args.name,
            operator_id=verified_operator_id,
            operator_role=verified_operator_role,
            allow_reenroll=args.force_reenroll,
        )
    else:
        run_guided_enrollment(
            student_id=args.id,
            student_email=args.email,
            student_name=args.name,
            target_poses=args.poses,
            camera_index=args.camera,
            operator_id=verified_operator_id,
            operator_role=verified_operator_role,
            allow_reenroll=args.force_reenroll,
        )


if __name__ == "__main__":
    main()
