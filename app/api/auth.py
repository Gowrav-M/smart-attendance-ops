"""
REST API Router for Hardware Peripheral & Cryptographic Device Token Verification.
Implements device enrollment, challenge issuance, and cryptographic proof verification
using ECDSA P-256 and anti-replay nonces.
"""

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.logging import logger
from app.services.device_auth_service import SecureEnclaveDeviceAuthService

router = APIRouter(prefix="/api/v1/auth", tags=["Device Authentication"])

# Shared service reference; can be overridden or injected in tests
_device_auth_service: SecureEnclaveDeviceAuthService | None = None


def get_device_auth_service() -> SecureEnclaveDeviceAuthService:
    global _device_auth_service
    if _device_auth_service is None:
        _device_auth_service = SecureEnclaveDeviceAuthService()
    return _device_auth_service


def set_device_auth_service(service: SecureEnclaveDeviceAuthService) -> None:
    global _device_auth_service
    _device_auth_service = service


# ============================================================================
# PYDANTIC SCHEMAS (Matches SmartAttendance-iOS-PoC/Models/AttendanceModels.swift)
# ============================================================================
class DeviceEnrollmentRequest(BaseModel):
    student_id: str = Field(..., description="Student USN (e.g. 4MN24CI014)")
    device_id: str = Field(..., description="Unique companion hardware ID")
    public_key_pem: str = Field(..., description="P-256 ECC public key PEM from Secure Enclave")
    device_model: str = Field("Apple iPhone 7 (iPhone9,3)", description="Hardware model")
    platform: str = Field("iOS", description="Platform name")
    os_version: str = Field("15.8.8", description="OS build version")
    enrollment_timestamp: str | None = None


class AttendanceChallengeResponse(BaseModel):
    challenge_id: str
    payload: str
    expires_at: str
    session_id: str
    server_nonce: str


class SignedAttendanceProofRequest(BaseModel):
    student_id: str
    device_id: str
    challenge_id: str
    signature_der_base64: str
    timestamp: str | None = None
    payload_version: str | None = "v1.0-touchid-sep"


class VerificationResponse(BaseModel):
    success: bool
    message: str
    student_id: str | None = None
    verified_at: str | None = None


# ============================================================================
# ROUTE DEFINITIONS
# ============================================================================
@router.post("/enroll-device", response_model=dict[str, Any])
def enroll_device(payload: DeviceEnrollmentRequest):
    """Registers an iPhone 7 companion device with its Secure Enclave public key."""
    service = get_device_auth_service()
    success = service.enroll_student_device(
        student_id=payload.student_id,
        device_id=payload.device_id,
        public_key_pem=payload.public_key_pem,
        device_model=payload.device_model,
        platform=payload.platform,
    )
    if not success:
        raise HTTPException(
            status_code=400, detail="Invalid public key format or registration failed."
        )

    logger.info(
        "Enrolled companion device %s for student %s via API", payload.device_id, payload.student_id
    )
    return {"success": True, "message": f"Device {payload.device_id} registered successfully."}


@router.get("/kiosk-challenge", response_model=AttendanceChallengeResponse)
def get_kiosk_challenge(
    session_id: str = Query("CSE-AIML-502-SANDHYA", description="Lecture session ID"),
):
    """Issues a fresh 45-second challenge for cryptographic device authentication."""
    service = get_device_auth_service()
    chal_id, payload, expires_at = service.issue_session_challenge(session_id, validity_seconds=45)
    rec = service.active_challenges.get(chal_id, {})

    return AttendanceChallengeResponse(
        challenge_id=chal_id,
        payload=payload,
        expires_at=expires_at.isoformat(),
        session_id=session_id,
        server_nonce=rec.get("nonce", "nonce-000"),
    )


@router.post("/verify-device", response_model=VerificationResponse)
def verify_device(proof: SignedAttendanceProofRequest):
    """Verifies an ECDSA cryptographic signature submitted by an enrolled hardware device."""
    service = get_device_auth_service()
    valid, err_msg = service.verify_device_signature(
        student_id=proof.student_id,
        device_id=proof.device_id,
        challenge_id=proof.challenge_id,
        signature_der_base64=proof.signature_der_base64,
    )

    if not valid:
        logger.warning("Device proof verification failed for %s: %s", proof.student_id, err_msg)
        return VerificationResponse(
            success=False,
            message=err_msg or "Verification failed.",
            student_id=proof.student_id,
            verified_at=None,
        )

    now_iso = datetime.now(UTC).isoformat()
    logger.info("Successfully verified cryptographic signature for student %s", proof.student_id)
    return VerificationResponse(
        success=True,
        message="Cryptographic signature verified via registered device key.",
        student_id=proof.student_id,
        verified_at=now_iso,
    )
