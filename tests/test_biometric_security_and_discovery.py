"""
Tests for DirectShow Hardware Camera Discovery, Windows DPAPI Biometric Encryption,
and Face Biometric Gallery Persistence/Revocation.
"""

from pathlib import Path

import numpy as np

from app.core.security import (
    decrypt_biometric_gallery,
    decrypt_biometric_template,
    encrypt_biometric_gallery,
    encrypt_biometric_template,
    generate_biometric_encryption_key,
    get_or_create_dpapi_biometric_key,
)
from app.services.camera_sources.directshow_discovery import (
    find_physical_laptop_camera_index,
)
from app.services.face_recognition import OpenCVYuNetSFaceProvider


def test_dpapi_key_generation_and_recovery(tmp_path: Path):
    """Verifies DPAPI master key generation, persistence, and unprotection."""
    key_file = tmp_path / "test_key.dpapi"
    key1 = get_or_create_dpapi_biometric_key(key_file)
    assert len(key1) == 32
    assert key_file.exists()

    # Second call recovers exact same decrypted key
    key2 = get_or_create_dpapi_biometric_key(key_file)
    assert key1 == key2


def test_biometric_template_aes_gcm_roundtrip():
    """Verifies 128-d float embedding vector AES-256-GCM encryption and decryption."""
    key = generate_biometric_encryption_key()
    original_vector = [float(x) / 100.0 for x in range(128)]

    encrypted = encrypt_biometric_template(original_vector, key)
    assert len(encrypted) > len(original_vector) * 4
    assert encrypted != original_vector

    decrypted = decrypt_biometric_template(encrypted, key)
    assert len(decrypted) == 128
    for orig, dec in zip(original_vector, decrypted, strict=True):
        assert abs(orig - dec) < 1e-6


def test_biometric_gallery_encryption_and_revocation(tmp_path: Path):
    """Verifies multi-student template gallery DPAPI AES-256-GCM encryption and right-to-erasure revocation."""
    key = generate_biometric_encryption_key()
    gallery_data = {
        "4MN24CI014": [[0.1] * 128, [0.2] * 128],
        "4MN24CI099": [[0.5] * 128],
    }

    encrypted_payload = encrypt_biometric_gallery(gallery_data, key)
    assert isinstance(encrypted_payload, bytes)

    decrypted = decrypt_biometric_gallery(encrypted_payload, key)
    assert "4MN24CI014" in decrypted
    assert len(decrypted["4MN24CI014"]) == 2
    assert "4MN24CI099" in decrypted

    # Test with OpenCVYuNetSFaceProvider save/load/revoke
    enc_path = tmp_path / "enrolled_faces.enc"
    provider = OpenCVYuNetSFaceProvider()
    provider.enrolled_gallery = {
        "4MN24CI014": [np.full(128, 0.1, dtype=np.float32), np.full(128, 0.2, dtype=np.float32)],
        "4MN24CI099": [np.full(128, 0.5, dtype=np.float32)],
    }

    # Save to encrypted file
    saved = provider.save_gallery(enc_path)
    assert saved is True
    assert enc_path.exists()

    # Load back in new provider instance
    new_provider = OpenCVYuNetSFaceProvider()
    loaded_count = new_provider.load_gallery(enc_path)
    assert loaded_count == 2
    assert "4MN24CI014" in new_provider.enrolled_gallery
    assert len(new_provider.enrolled_gallery["4MN24CI014"]) == 2

    # Revoke student 4MN24CI099
    revoked = new_provider.revoke_student_template("4MN24CI099", enc_path)
    assert revoked is True
    assert "4MN24CI099" not in new_provider.enrolled_gallery

    # Verify on-disk persistence of revocation
    verify_provider = OpenCVYuNetSFaceProvider()
    verify_provider.load_gallery(enc_path)
    assert "4MN24CI099" not in verify_provider.enrolled_gallery
    assert "4MN24CI014" in verify_provider.enrolled_gallery


def test_directshow_discovery_filters_prohibited_cameras(monkeypatch):
    """Verifies that virtual cameras and Motorola Smart Connect are strictly rejected."""
    mock_devices = [
        "Smart Connect Camera",
        "OBS Virtual Camera",
        "DroidCam Source 1",
        "Integrated Camera",
    ]
    monkeypatch.setattr(
        "app.services.camera_sources.directshow_discovery.get_directshow_device_names",
        lambda: mock_devices,
    )

    idx, name = find_physical_laptop_camera_index()
    assert idx == 3
    assert name == "Integrated Camera"


def test_directshow_discovery_fails_if_only_virtual_devices(monkeypatch):
    """Verifies that an exception is raised when only virtual devices exist, preventing fallback."""
    mock_devices = ["Smart Connect Camera", "OBS Virtual Camera"]
    monkeypatch.setattr(
        "app.services.camera_sources.directshow_discovery.get_directshow_device_names",
        lambda: mock_devices,
    )

    try:
        find_physical_laptop_camera_index()
        assert False, "Should have raised RuntimeError"
    except RuntimeError as e:
        assert "Strict Hardware Check Failed" in str(e)
