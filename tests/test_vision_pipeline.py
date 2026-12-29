"""
Comprehensive Vision & Biometrics Pipeline Test Suite.
Tests Camera Sources, CameraManager failover, ZXing-C++ Barcode Reader,
and OpenCV Zoo YuNet + SFace Face Recognition with Presentation Attack Detection.
"""

from pathlib import Path

import cv2
import numpy as np
import pytest
import zxingcpp

from app.core.models.events import LivenessOutcome
from app.services.barcode_reader import ZXingBarcodeReader
from app.services.camera_sources.android_camera import AndroidCameraSource
from app.services.camera_sources.camera_manager import CameraManager
from app.services.camera_sources.iphone_camera import IPhoneCameraSource
from app.services.camera_sources.laptop_webcam import LaptopWebcamSource
from app.services.camera_sources.synthetic_source import SyntheticCameraSource
from app.services.face_recognition import OpenCVYuNetSFaceProvider

SAMPLE_FACE_A = Path("models/sample_face.jpg")
SAMPLE_FACE_B = Path("models/sample_student_b.jpg")


# ============================================================================
# 1. CAMERA SOURCES & MANAGER TESTS
# ============================================================================
def test_synthetic_camera_source_fps_and_metadata():
    """Verify SyntheticCameraSource generates deterministic frames and metadata."""
    cam = SyntheticCameraSource(width=640, height=480, fps=30, embed_barcode="TEST-BARCODE-01")
    assert cam.open() is True
    success, frame, meta = cam.read_frame()

    assert success is True
    assert frame is not None
    assert frame.shape == (480, 640, 3)
    assert meta is not None
    assert meta.width == 640
    assert meta.height == 480
    assert meta.source_name == "SyntheticCameraSource"

    health = cam.get_health_metrics()
    assert health["is_connected"] is True
    assert health["total_frames"] >= 1
    cam.release()
    assert cam.is_connected is False


def test_laptop_webcam_graceful_missing_device():
    """Verify LaptopWebcamSource gracefully handles non-existent camera index."""
    cam = LaptopWebcamSource(device_index=999)
    # DirectShow index 999 should not open
    opened = cam.open()
    assert opened is False
    assert cam.is_connected is False
    success, frame, meta = cam.read_frame()
    assert success is False
    assert frame is None
    assert meta is None
    cam.release()


def test_android_camera_source_lifecycle():
    """Verify AndroidCameraSource initialization and metrics."""
    cam = AndroidCameraSource(stream_url="http://127.0.0.1:9999/video")
    # Will fail to connect to unused port
    opened = cam.open()
    assert opened is False
    assert cam.is_connected is False
    metrics = cam.get_health_metrics()
    assert metrics["source_type"] == "AndroidPhone_Stream"
    assert metrics["is_connected"] is False
    cam.release()


def test_iphone_camera_source_lifecycle():
    """Verify IPhoneCameraSource initialization, offline handling, and metrics."""
    cam = IPhoneCameraSource(stream_url="http://127.0.0.1:9998/video", fallback_urls=[])
    opened = cam.open()
    assert opened is False
    assert cam.is_connected is False
    metrics = cam.get_health_metrics()
    assert metrics["source_name"] == "Apple iPhone 7 (A10 Fusion MJPEG)"
    assert metrics["is_connected"] is False
    assert metrics["total_frames"] == 0
    cam.release()


def test_camera_manager_failover_and_recovery():
    """Verify CameraManager automatically shifts to fallback when primary fails."""
    primary = LaptopWebcamSource(device_index=999)
    fallback = SyntheticCameraSource(width=320, height=240, fps=30)

    mgr = CameraManager(primary_source=primary, fallback_source=fallback)
    assert mgr.start() is True
    assert mgr.is_using_fallback is True
    assert isinstance(mgr.active_source, SyntheticCameraSource)

    # Read frame via manager
    success, frame, meta = mgr.read_frame()
    assert success is True
    assert frame.shape == (240, 320, 3)
    assert meta.source_name == "SyntheticCameraSource"

    health = mgr.get_health()
    assert health["is_using_fallback"] is True
    mgr.stop()


# ============================================================================
# 2. ZXING-C++ BARCODE READER TESTS
# ============================================================================
def test_zxing_code128_college_id_decoding():
    """Verify decoding of standard Code-128 student ID card barcode."""
    reader = ZXingBarcodeReader()
    bc = zxingcpp.create_barcode("CS2026-001", zxingcpp.BarcodeFormat.Code128)
    img = np.array(zxingcpp.write_barcode_to_image(bc, scale=3))

    result = reader.decode(img)
    assert result is not None
    payload, fmt = result
    assert payload == "CS2026-001"
    assert fmt == "Code128"


def test_zxing_code39_faculty_id_decoding():
    """Verify decoding of Code-39 faculty badge barcode."""
    reader = ZXingBarcodeReader()
    bc = zxingcpp.create_barcode("FAC-CS-101", zxingcpp.BarcodeFormat.Code39)
    img = np.array(zxingcpp.write_barcode_to_image(bc, scale=3))

    result = reader.decode(img)
    assert result is not None
    payload, fmt = result
    assert payload == "FAC-CS-101"
    assert fmt == "Code39"


def test_zxing_no_barcode_returns_none():
    """Verify reader returns None without exceptions when no barcode is present."""
    reader = ZXingBarcodeReader()
    blank = np.zeros((200, 200, 3), dtype=np.uint8)
    assert reader.decode(blank) is None
    assert reader.decode(None) is None


# ============================================================================
# 3. OPENCV YUNET + SFACE BIOMETRIC RECOGNITION TESTS
# ============================================================================
@pytest.fixture(scope="module")
def face_provider() -> OpenCVYuNetSFaceProvider:
    return OpenCVYuNetSFaceProvider()


def test_face_detection_and_landmark_localization(face_provider: OpenCVYuNetSFaceProvider):
    """Verify YuNet detects face, extracts bounding box, and 5 landmarks."""
    assert SAMPLE_FACE_A.exists(), "Sample face A not found"
    img = cv2.imread(str(SAMPLE_FACE_A))
    results = face_provider.detect_and_embed(img)

    assert len(results) == 1
    res = results[0]
    assert len(res.bbox) == 4  # [x, y, w, h]
    assert res.bbox[2] > 50 and res.bbox[3] > 50
    assert len(res.landmarks) == 5  # 5 facial landmarks
    assert res.confidence >= 0.70
    assert len(res.embedding_vector) == 128


def test_quality_rejection_blurry_and_small_face(face_provider: OpenCVYuNetSFaceProvider):
    """Verify quality filter rejects severely blurred or tiny crops."""
    # Blurry face crop
    blurry = np.full((100, 100, 3), 120, dtype=np.uint8)  # Zero Laplacian variance
    q_pass, _score, reason = face_provider.evaluate_quality(blurry)
    assert q_pass is False
    assert "blurry" in reason.lower()

    # Tiny face crop
    tiny = np.full((30, 30, 3), 150, dtype=np.uint8)
    q_pass_t, _, reason_t = face_provider.evaluate_quality(tiny)
    assert q_pass_t is False
    assert "too small" in reason_t.lower()


def test_liveness_presentation_attack_detection(face_provider: OpenCVYuNetSFaceProvider):
    """Verify PAD distinguishes bona fide human skin from flat 2D paper spoof attacks."""
    img_a = cv2.imread(str(SAMPLE_FACE_A))
    res_a = face_provider.detect_and_embed(img_a)
    assert len(res_a) == 1
    # Bona fide photo with natural skin chrominance
    assert res_a[0].liveness_outcome == LivenessOutcome.BONA_FIDE
    assert res_a[0].liveness_score >= 0.75

    # Simulated monochrome paper print spoof attack
    gray = cv2.cvtColor(img_a, cv2.COLOR_BGR2GRAY)
    spoof_paper = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    res_spoof = face_provider.detect_and_embed(spoof_paper)
    assert len(res_spoof) == 1
    assert res_spoof[0].liveness_outcome == LivenessOutcome.SPOOF_DETECTED
    assert res_spoof[0].liveness_score < 0.40


def test_two_student_consenting_biometric_demonstration(face_provider: OpenCVYuNetSFaceProvider):
    """
    Demonstration with two distinct consenting test students:
    1. Student A (Alice) enrollment & identification.
    2. Student B (Bob) enrollment & identification.
    3. Cross-identity rejection (Alice does not match Bob).
    4. Unknown visitor rejection.
    """
    img_a = cv2.imread(str(SAMPLE_FACE_A))
    img_b = cv2.imread(str(SAMPLE_FACE_B))

    res_a = face_provider.detect_and_embed(img_a)
    res_b = face_provider.detect_and_embed(img_b)
    assert len(res_a) >= 1
    assert len(res_b) >= 1

    emb_alice = res_a[0].embedding_vector
    emb_bob = res_b[0].embedding_vector

    # 1. Enroll Student Alice and Student Bob
    assert face_provider.enroll_student("student-alice-001", emb_alice) is True
    assert face_provider.enroll_student("student-bob-002", emb_bob) is True

    # 2. Genuine Student Alice query -> identifies Alice
    matched_id, score = face_provider.identify_face(emb_alice)
    assert matched_id == "student-alice-001"
    assert score >= 0.90  # Identical or near-identical matching

    # 3. Genuine Student Bob query -> identifies Bob
    matched_id_b, score_b = face_provider.identify_face(emb_bob)
    assert matched_id_b == "student-bob-002"
    assert score_b >= 0.90

    # 4. Unknown visitor embedding -> no match
    unknown_embedding = (np.random.randn(128) / 10.0).tolist()
    matched_unknown, unknown_score = face_provider.identify_face(unknown_embedding)
    assert matched_unknown is None
    assert unknown_score < face_provider.SIMILARITY_THRESHOLD
