"""
Test Suite for Cryptographic Student Device Authentication Service.
Tests enrollment, P-256 ECDSA signature verification, challenge expiration,
replay attacks, device revocation, and cross-student isolation.
"""

import base64
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.services.device_auth_service import SecureEnclaveDeviceAuthService


@pytest.fixture
def auth_service(tmp_path: Path) -> SecureEnclaveDeviceAuthService:
    return SecureEnclaveDeviceAuthService(
        default_ttl_seconds=30, store_path=tmp_path / "enrolled_devices.json"
    )


@pytest.fixture
def iphone7_keypair():
    """Simulates an ECC P-256 key pair generated inside iPhone 7 Secure Enclave."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key()
    pub_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    return private_key, pub_pem


def test_enroll_student_device(auth_service: SecureEnclaveDeviceAuthService, iphone7_keypair):
    """Verify companion device enrollment with valid NIST P-256 key."""
    _, pub_pem = iphone7_keypair
    enrolled = auth_service.enroll_student_device(
        student_id="stud-4mn24ci014",
        device_id="iphone-7-29cd9679",
        public_key_pem=pub_pem,
        device_model="iPhone 7 (iPhone9,3)",
        platform="iOS",
    )
    assert enrolled is True
    assert "iphone-7-29cd9679" in auth_service.enrolled_devices


def test_successful_challenge_signature_verification(
    auth_service: SecureEnclaveDeviceAuthService, iphone7_keypair
):
    """Verify successful verification of Touch ID biometric-gated challenge signature."""
    priv_key, pub_pem = iphone7_keypair
    auth_service.enroll_student_device(
        student_id="stud-4mn24ci014",
        device_id="iphone-7-29cd9679",
        public_key_pem=pub_pem,
    )

    # 1. Kiosk issues challenge
    chal_id, payload, _ = auth_service.issue_session_challenge("sess-cs502")

    # 2. iPhone 7 signs payload with Secure Enclave private key
    sig = priv_key.sign(payload.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    sig_b64 = base64.b64encode(sig).decode("utf-8")

    # 3. Server verifies signature
    is_valid, error = auth_service.verify_device_signature(
        student_id="stud-4mn24ci014",
        device_id="iphone-7-29cd9679",
        challenge_id=chal_id,
        signature_der_base64=sig_b64,
    )
    assert is_valid is True
    assert error is None


def test_challenge_replay_attack_rejected(
    auth_service: SecureEnclaveDeviceAuthService, iphone7_keypair
):
    """Verify challenge cannot be reused once consumed."""
    priv_key, pub_pem = iphone7_keypair
    auth_service.enroll_student_device(
        student_id="stud-4mn24ci014",
        device_id="iphone-7-29cd9679",
        public_key_pem=pub_pem,
    )

    chal_id, payload, _ = auth_service.issue_session_challenge("sess-cs502")
    sig = priv_key.sign(payload.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    sig_b64 = base64.b64encode(sig).decode("utf-8")

    # First attempt succeeds
    v1, _ = auth_service.verify_device_signature(
        "stud-4mn24ci014", "iphone-7-29cd9679", chal_id, sig_b64
    )
    assert v1 is True

    # Replay attempt rejected
    v2, err = auth_service.verify_device_signature(
        "stud-4mn24ci014", "iphone-7-29cd9679", chal_id, sig_b64
    )
    assert v2 is False
    assert "Replay attack detected" in err


def test_expired_challenge_rejected(auth_service: SecureEnclaveDeviceAuthService, iphone7_keypair):
    """Verify challenges submitted after validity window are rejected."""
    priv_key, pub_pem = iphone7_keypair
    auth_service.enroll_student_device(
        student_id="stud-4mn24ci014",
        device_id="iphone-7-29cd9679",
        public_key_pem=pub_pem,
    )

    chal_id, payload, _ = auth_service.issue_session_challenge("sess-cs502", validity_seconds=30)
    # Manually backdate challenge
    auth_service.active_challenges[chal_id]["expires_at"] = datetime.now(UTC) - timedelta(seconds=5)

    sig = priv_key.sign(payload.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    sig_b64 = base64.b64encode(sig).decode("utf-8")

    is_valid, err = auth_service.verify_device_signature(
        student_id="stud-4mn24ci014",
        device_id="iphone-7-29cd9679",
        challenge_id=chal_id,
        signature_der_base64=sig_b64,
    )
    assert is_valid is False
    assert "expired" in err.lower()


def test_revoked_device_rejected(auth_service: SecureEnclaveDeviceAuthService, iphone7_keypair):
    """Verify revoked device cannot authenticate."""
    priv_key, pub_pem = iphone7_keypair
    auth_service.enroll_student_device("stud-4mn24ci014", "iphone-7-29cd9679", pub_pem)
    auth_service.revoke_student_device("iphone-7-29cd9679", reason="Reported Lost Phone")

    chal_id, payload, _ = auth_service.issue_session_challenge("sess-cs502")
    sig = priv_key.sign(payload.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    sig_b64 = base64.b64encode(sig).decode("utf-8")

    is_valid, err = auth_service.verify_device_signature(
        student_id="stud-4mn24ci014",
        device_id="iphone-7-29cd9679",
        challenge_id=chal_id,
        signature_der_base64=sig_b64,
    )
    assert is_valid is False
    assert "revoked" in err.lower()


def test_cross_student_device_mismatch_rejected(
    auth_service: SecureEnclaveDeviceAuthService, iphone7_keypair
):
    """Verify student B cannot present signatures from student A's phone."""
    priv_key, pub_pem = iphone7_keypair
    auth_service.enroll_student_device("stud-4mn24ci014", "iphone-7-29cd9679", pub_pem)

    chal_id, payload, _ = auth_service.issue_session_challenge("sess-cs502")
    sig = priv_key.sign(payload.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    sig_b64 = base64.b64encode(sig).decode("utf-8")

    # Bob tries to authenticate using Alice's device
    is_valid, err = auth_service.verify_device_signature(
        student_id="stud-bob-002",
        device_id="iphone-7-29cd9679",
        challenge_id=chal_id,
        signature_der_base64=sig_b64,
    )
    assert is_valid is False
    assert "registered to another student" in err


def test_tampered_challenge_payload_rejected(
    auth_service: SecureEnclaveDeviceAuthService, iphone7_keypair
):
    """Verify modifying challenge payload invalidates signature."""
    priv_key, pub_pem = iphone7_keypair
    auth_service.enroll_student_device("stud-4mn24ci014", "iphone-7-29cd9679", pub_pem)

    chal_id, _payload, _ = auth_service.issue_session_challenge("sess-cs502")
    # Attacker tries to sign a tampered payload or tamper with challenge in registry
    sig = priv_key.sign(b"TAMPERED_PAYLOAD_STRING", ec.ECDSA(hashes.SHA256()))
    sig_b64 = base64.b64encode(sig).decode("utf-8")

    is_valid, err = auth_service.verify_device_signature(
        student_id="stud-4mn24ci014",
        device_id="iphone-7-29cd9679",
        challenge_id=chal_id,
        signature_der_base64=sig_b64,
    )
    assert is_valid is False
    assert "Invalid ECDSA signature" in err


def test_wrong_public_key_rejected(auth_service: SecureEnclaveDeviceAuthService):
    """Verify signature produced by an un-enrolled private key is rejected."""
    # Enrolled device key
    enrolled_priv = ec.generate_private_key(ec.SECP256R1())
    enrolled_pub_pem = (
        enrolled_priv.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )

    # Rogue device key
    rogue_priv = ec.generate_private_key(ec.SECP256R1())

    auth_service.enroll_student_device("stud-4mn24ci014", "iphone-7-29cd9679", enrolled_pub_pem)

    chal_id, payload, _ = auth_service.issue_session_challenge("sess-cs502")
    # Signed by rogue key
    sig = rogue_priv.sign(payload.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    sig_b64 = base64.b64encode(sig).decode("utf-8")

    is_valid, err = auth_service.verify_device_signature(
        student_id="stud-4mn24ci014",
        device_id="iphone-7-29cd9679",
        challenge_id=chal_id,
        signature_der_base64=sig_b64,
    )
    assert is_valid is False
    assert "Invalid ECDSA signature" in err


def test_malformed_signature_rejected(
    auth_service: SecureEnclaveDeviceAuthService, iphone7_keypair
):
    """Verify malformed base64 or non-DER signature bytes are cleanly handled."""
    _, pub_pem = iphone7_keypair
    auth_service.enroll_student_device("stud-4mn24ci014", "iphone-7-29cd9679", pub_pem)

    chal_id, _, _ = auth_service.issue_session_challenge("sess-cs502")

    is_valid, err = auth_service.verify_device_signature(
        student_id="stud-4mn24ci014",
        device_id="iphone-7-29cd9679",
        challenge_id=chal_id,
        signature_der_base64="not-a-valid-base64-string!@#$",
    )
    assert is_valid is False
    assert "Signature decode error" in err
