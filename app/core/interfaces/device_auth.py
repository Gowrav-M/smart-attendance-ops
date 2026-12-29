"""
Abstract Interface for Registered Student Device Authentication.
Supports Touch ID (iOS Secure Enclave) and BiometricPrompt (Android Keystore)
as cryptographic proof-of-possession attendance fallbacks.
"""

from abc import ABC, abstractmethod
from datetime import datetime


class StudentDeviceAuthenticationProvider(ABC):
    """
    Abstract interface for student companion device authentication.
    Validates ECDSA P-256 signatures generated inside hardware-backed
    Secure Enclave / StrongBox after local biometric authentication.
    """

    @abstractmethod
    def issue_session_challenge(
        self, session_id: str, validity_seconds: int = 30
    ) -> tuple[str, str, datetime]:
        """
        Issues a short-lived cryptographic challenge displayed on the kiosk screen.
        Returns: (challenge_id, challenge_payload, expires_at_utc)
        """

    @abstractmethod
    def verify_device_signature(
        self,
        student_id: str,
        device_id: str,
        challenge_id: str,
        signature_der_base64: str,
    ) -> tuple[bool, str | None]:
        """
        Verifies that the challenge was signed by the registered device's private key.
        Checks:
        1. Device is enrolled and actively bound to the student.
        2. Challenge has not expired (within validity window).
        3. Challenge has not been previously consumed (replay protection).
        4. ECDSA P-256 signature is mathematically valid over the challenge payload.
        Returns: (is_valid, failure_reason)
        """

    @abstractmethod
    def enroll_student_device(
        self,
        student_id: str,
        device_id: str,
        public_key_pem: str,
        device_model: str,
        platform: str,
    ) -> bool:
        """Enrolls a student device and binds its Secure Enclave public key."""

    @abstractmethod
    def revoke_student_device(self, device_id: str, reason: str) -> bool:
        """Revokes a previously enrolled companion device."""
