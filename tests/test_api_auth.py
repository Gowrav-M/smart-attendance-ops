"""
Automated Integration Tests for iPhone 7 Touch ID REST Gateway API.
Tests device enrollment, challenge issuance, and cryptographic proof verification.
"""

import base64

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.auth import router, set_device_auth_service
from app.services.device_auth_service import SecureEnclaveDeviceAuthService


def test_api_companion_gateway_lifecycle():
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    service = SecureEnclaveDeviceAuthService()
    set_device_auth_service(service)

    # 1. Generate test companion key
    priv = ec.generate_private_key(ec.SECP256R1())
    pub_pem = (
        priv.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )

    # 2. Enroll device
    enroll_resp = client.post(
        "/api/v1/auth/enroll-device",
        json={
            "student_id": "4MN24CI014",
            "device_id": "iphone-7-test-device",
            "public_key_pem": pub_pem,
            "device_model": "Apple iPhone 7 (iPhone9,3)",
            "platform": "iOS",
            "os_version": "15.8.8",
        },
    )
    assert enroll_resp.status_code == 200
    assert enroll_resp.json()["success"] is True

    # 3. Request kiosk challenge
    chal_resp = client.get("/api/v1/auth/kiosk-challenge?session_id=CSE-AIML-502-SANDHYA")
    assert chal_resp.status_code == 200
    chal_data = chal_resp.json()
    assert "challenge_id" in chal_data
    assert "payload" in chal_data

    # 4. Sign payload with companion private key (simulating Touch ID on iPhone 7)
    payload_str = chal_data["payload"]
    sig_bytes = priv.sign(payload_str.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    sig_b64 = base64.b64encode(sig_bytes).decode("utf-8")

    # 5. Submit signed attendance proof
    verify_resp = client.post(
        "/api/v1/auth/verify-device",
        json={
            "student_id": "4MN24CI014",
            "device_id": "iphone-7-test-device",
            "challenge_id": chal_data["challenge_id"],
            "signature_der_base64": sig_b64,
        },
    )
    assert verify_resp.status_code == 200
    verify_data = verify_resp.json()
    assert verify_data["success"] is True
    assert verify_data["student_id"] == "4MN24CI014"


def test_api_companion_gateway_rejects_tampered_or_unregistered():
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    service = SecureEnclaveDeviceAuthService()
    set_device_auth_service(service)

    # 1. Trigger challenge
    chal_resp = client.get("/api/v1/auth/kiosk-challenge")
    chal_data = chal_resp.json()

    # 2. Try to verify without enrolling device
    priv = ec.generate_private_key(ec.SECP256R1())
    sig_bytes = priv.sign(chal_data["payload"].encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    sig_b64 = base64.b64encode(sig_bytes).decode("utf-8")

    resp = client.post(
        "/api/v1/auth/verify-device",
        json={
            "student_id": "4MN24CI999",
            "device_id": "unregistered-hardware",
            "challenge_id": chal_data["challenge_id"],
            "signature_der_base64": sig_b64,
        },
    )
    assert resp.status_code == 200
    assert resp.json()["success"] is False
    assert "unregistered" in resp.json()["message"].lower()
