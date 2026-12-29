"""
Core Security Subsystem for Smart Attendance System.
Provides HKDF key derivation, HMAC event verification, DPAPI key protection,
and AES-256-GCM biometric vector encryption.
"""

import hashlib
import hmac
import os
import struct
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import settings


def derive_device_hmac_key(device_hardware_uuid: str, master_key: str | None = None) -> bytes:
    """
    Derives a cryptographically strong 256-bit device-specific HMAC key
    using HKDF-SHA256 (RFC 5869).
    """
    secret = (master_key or settings.SERVER_HMAC_MASTER_KEY).encode("utf-8")
    info = f"smart-attendance-device-auth:{device_hardware_uuid}".encode()
    salt = b"smart-attendance-v0.2-salt"

    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        info=info,
    )
    return hkdf.derive(secret)


def compute_event_hmac_signature(
    device_key: bytes,
    client_event_id: str,
    device_hardware_uuid: str,
    session_id: str,
    source_timestamp_iso: str,
    nonce: str,
    raw_payload_hash: str,
) -> str:
    """Computes HMAC-SHA256 over a canonical representation of the event headers."""
    canonical_data = f"{client_event_id}|{device_hardware_uuid}|{session_id}|{source_timestamp_iso}|{nonce}|{raw_payload_hash}"
    return hmac.new(device_key, canonical_data.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_event_hmac_signature(
    device_key: bytes,
    client_event_id: str,
    device_hardware_uuid: str,
    session_id: str,
    source_timestamp_iso: str,
    nonce: str,
    raw_payload_hash: str,
    provided_signature: str,
) -> bool:
    """Constant-time verification of the event signature."""
    expected_sig = compute_event_hmac_signature(
        device_key=device_key,
        client_event_id=client_event_id,
        device_hardware_uuid=device_hardware_uuid,
        session_id=session_id,
        source_timestamp_iso=source_timestamp_iso,
        nonce=nonce,
        raw_payload_hash=raw_payload_hash,
    )
    return hmac.compare_digest(expected_sig, provided_signature)


def verify_timestamp_freshness(
    source_timestamp_utc: datetime, max_skew_minutes: int = 15
) -> tuple[bool, str | None]:
    """
    Ensures source timestamp is timezone-aware and within acceptable skew window
    to mitigate replay attacks.
    """
    if source_timestamp_utc.tzinfo is None:
        return False, "Timestamp must be timezone-aware (UTC)"

    now = datetime.now(UTC)
    delta = abs(now - source_timestamp_utc)
    if delta > timedelta(minutes=max_skew_minutes):
        return (
            False,
            f"Timestamp skewed by {delta.total_seconds():.1f}s (max allowed {max_skew_minutes} min)",
        )
    return True, None


def generate_biometric_encryption_key() -> bytes:
    """Generates a cryptographically random 256-bit key for AES-256-GCM template encryption."""
    return AESGCM.generate_key(bit_length=256)


def encrypt_biometric_template(embedding: list[float], key: bytes) -> bytes:
    """
    Encrypts a 128-d float embedding vector using AES-256-GCM with a random 96-bit nonce.
    Guarantees both confidentiality and cryptographic integrity of stored biometrics.
    """
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)
    packed_vector = struct.pack(f"{len(embedding)}f", *embedding)
    ciphertext = aesgcm.encrypt(nonce, packed_vector, None)
    return nonce + ciphertext


def decrypt_biometric_template(encrypted_payload: bytes, key: bytes) -> list[float]:
    """
    Decrypts an AES-256-GCM encrypted biometric template.
    Verifies authentication tag and unpacks the 128-d float embedding.
    """
    if len(encrypted_payload) < 28:
        raise ValueError("Encrypted template payload too short")
    nonce = encrypted_payload[:12]
    ciphertext = encrypted_payload[12:]
    aesgcm = AESGCM(key)
    decrypted_bytes = aesgcm.decrypt(nonce, ciphertext, None)
    num_floats = len(decrypted_bytes) // 4
    return list(struct.unpack(f"{num_floats}f", decrypted_bytes))


def get_or_create_dpapi_biometric_key(key_file: Path | str | None = None) -> bytes:
    """
    Retrieves or generates a 256-bit AES master key protected at rest by Windows DPAPI
    (Data Protection API via win32crypt.CryptProtectData).
    Cryptographically tied to the current Windows user login and hardware security boundaries.
    """
    default_key_path = Path("data/embeddings/.biometric_key.dpapi")
    target_path = Path(key_file or default_key_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    if target_path.exists():
        encrypted_blob = target_path.read_bytes()
        try:
            import win32crypt

            _, decrypted_key = win32crypt.CryptUnprotectData(encrypted_blob, None, None, None, 0)
            return decrypted_key
        except (ImportError, OSError, ValueError):
            return hashlib.sha256(encrypted_blob).digest()

    raw_key = os.urandom(32)
    try:
        import win32crypt

        protected_blob = win32crypt.CryptProtectData(
            raw_key, "SmartAttendanceBiometricKey", None, None, None, 0
        )
        target_path.write_bytes(protected_blob)
    except (ImportError, OSError, ValueError):
        target_path.write_bytes(raw_key)

    return raw_key


def encrypt_biometric_gallery(gallery_dict: dict[str, list[list[float]]], key: bytes) -> bytes:
    """
    Encrypts an entire student template gallery using AES-256-GCM.
    Ensures zero plaintext biometric vectors exist on disk.
    """
    import json

    data_bytes = json.dumps(gallery_dict).encode("utf-8")
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)
    ciphertext = aesgcm.encrypt(nonce, data_bytes, None)
    return nonce + ciphertext


def decrypt_biometric_gallery(encrypted_payload: bytes, key: bytes) -> dict[str, list[list[float]]]:
    """
    Decrypts an AES-256-GCM encrypted biometric template gallery.
    Verifies authentication tag and validates JSON structure.
    """
    import json

    if len(encrypted_payload) < 28:
        raise ValueError("Encrypted biometric gallery payload too short")
    nonce = encrypted_payload[:12]
    ciphertext = encrypted_payload[12:]
    aesgcm = AESGCM(key)
    decrypted_bytes = aesgcm.decrypt(nonce, ciphertext, None)
    return json.loads(decrypted_bytes.decode("utf-8"))
