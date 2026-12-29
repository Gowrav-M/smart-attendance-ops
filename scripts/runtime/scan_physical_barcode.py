"""
Interactive College ID Card Barcode / QR Code Scanner.
Uses the Laptop Built-in Webcam (DirectShow) or Android Stream to scan the physical college ID.
"""

import argparse
import sys
import time
from pathlib import Path

import cv2

# Ensure project root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.services.barcode_reader import ZXingBarcodeReader


def run_scanner(camera_source: str | int = 0) -> None:
    reader = ZXingBarcodeReader()

    # Parse camera source (int for webcam index, str for stream URL)
    device_arg: int | str = camera_source
    if isinstance(camera_source, str) and camera_source.isdigit():
        device_arg = int(camera_source)

    print("\n=======================================================")
    print(" MAHARAJA INSTITUTE OF TECHNOLOGY - COLLEGE ID SCANNER")
    print("=======================================================")
    print(f"[*] Opening camera source: {device_arg}")

    if isinstance(device_arg, int):
        cap = cv2.VideoCapture(device_arg, cv2.CAP_DSHOW)
    else:
        cap = cv2.VideoCapture(device_arg)

    if not cap.isOpened():
        print(f"[!] ERROR: Could not open camera {device_arg}.")
        print(
            "    If using laptop camera, ensure no other app (Zoom, Teams, Camera app) is using it."
        )
        print("    If using phone stream, ensure the URL is reachable.")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    output_dir = Path("data/scans")
    output_dir.mkdir(parents=True, exist_ok=True)

    print("\n[+] Camera connected successfully!")
    print("[*] INSTRUCTIONS:")
    print("    1. Hold your physical ID card ~15 to 25 cm in front of the lens.")
    print("    2. Make sure the 1D barcode or QR code is well-lit and not covered by fingers.")
    print("    3. A green bounding banner will appear once decoded.")
    print("    4. Press 'q' in the camera window to close at any time.\n")

    decoded_payload: str | None = None
    decoded_format: str | None = None
    detection_count = 0

    while True:
        ret, frame = cap.read()
        if not ret or frame is None:
            time.sleep(0.05)
            continue

        h, w = frame.shape[:2]

        # Scan for barcode / QR code
        result = reader.decode(frame)

        if result:
            decoded_payload, decoded_format = result
            detection_count += 1

            # Draw green detection banner
            cv2.rectangle(frame, (40, h - 120), (w - 40, h - 30), (0, 180, 0), -1)
            text_str = f"DECODED: {decoded_payload}  [{decoded_format}]"
            cv2.putText(
                frame,
                text_str,
                (60, h - 60),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.0,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

            # Auto-save snapshot
            snapshot_path = output_dir / "latest_id_scan.jpg"
            cv2.imwrite(str(snapshot_path), frame)

            print(f"[+] DECODED: Payload='{decoded_payload}' | Format='{decoded_format}'")

            if detection_count >= 5:
                print(
                    f"\n[SUCCESS] Confirmed physical card scan: {decoded_payload} ({decoded_format})"
                )
                print(f"[+] Snapshot saved to: {snapshot_path}")
                break
        else:
            # Draw targeting reticle
            cv2.rectangle(frame, (w // 4, h // 4), (3 * w // 4, 3 * h // 4), (0, 200, 255), 2)
            cv2.putText(
                frame,
                "Position ID Barcode / QR Code inside box",
                (w // 4 - 20, h // 4 - 20),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 200, 255),
                2,
            )

        cv2.imshow("Smart Attendance - College ID Barcode Scanner (Press 'q' to exit)", frame)

        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), 27):  # 'q' or ESC
            print("\n[*] Scanner closed by user.")
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scan physical college ID barcode/QR code")
    parser.add_argument(
        "--camera",
        default="0",
        help="Webcam device index (0) or stream URL (e.g., http://192.168.1.5:8080/video)",
    )
    args = parser.parse_args()
    run_scanner(args.camera)
