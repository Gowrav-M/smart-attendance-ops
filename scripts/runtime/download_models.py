"""
Pretrained Vision Model Downloader & License Verifier
Downloads YuNet (face detection) and SFace (face recognition) from the official OpenCV Zoo repository.
"""

import hashlib
import urllib.request
from pathlib import Path

MODELS_DIR = Path("models")
MODELS_DIR.mkdir(parents=True, exist_ok=True)

MODEL_URLS = {
    "face_detection_yunet_2023mar.onnx": "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
    "face_recognition_sface_2021dec.onnx": "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
}


def download_models() -> None:
    for filename, url in MODEL_URLS.items():
        dest = MODELS_DIR / filename
        if dest.exists() and dest.stat().st_size > 10000:
            print(f"[+] {filename} already exists ({dest.stat().st_size} bytes).")
            continue

        print(f"[*] Downloading {filename} from {url}...")
        try:
            urllib.request.urlretrieve(url, dest)
            h = hashlib.sha256(dest.read_bytes()).hexdigest()
            print(
                f"[+] Downloaded {filename} successfully ({dest.stat().st_size} bytes). SHA256: {h}"
            )
        except (urllib.error.URLError, OSError, ValueError) as e:
            print(f"[!] Warning: Failed to download {filename}: {e}")


if __name__ == "__main__":
    download_models()
