"""
Cryptographic Student Device Authentication Service.
Verifies hardware-backed ECDSA P-256 signatures for zero-trust proof-of-possession.
Utilizes decoupled cryptographic primitives from app.core.security.crypto_token.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from app.core.interfaces.device_auth import StudentDeviceAuthenticationProvider
from app.core.logging import logger
from app.core.security.crypto_token import (
    ChallengeLifecycleManager,
    sign_payload_ecdsa_p256,
    verify_ecdsa_p256_signature,
)

DEFAULT_DEVICE_STORE = Path("data/embeddings/enrolled_devices.json")


class SecureEnclaveDeviceAuthService(StudentDeviceAuthenticationProvider):
    """
    Verification engine for hardware-token device authentication.
    Validates hardware-backed ECDSA P-256 signatures against short-lived challenges.
    """

    def __init__(self, default_ttl_seconds: int = 30, store_path: Path | str | None = None):
        self.default_ttl_seconds = default_ttl_seconds
        self.store_path = Path(store_path or DEFAULT_DEVICE_STORE)

        # Registered devices: device_id -> device_record
        self.enrolled_devices: dict[str, dict[str, Any]] = {}
        # In-memory companion signing keys for testing / simulation
        self._signing_keys: dict[str, Any] = {}
        # Delegated challenge lifecycle manager
        self.challenge_manager = ChallengeLifecycleManager(default_ttl_seconds=default_ttl_seconds)

        self._load_enrolled_devices()

    @property
    def active_challenges(self) -> dict[str, dict[str, Any]]:
        return self.challenge_manager.active_challenges

    @property
    def consumed_challenges(self) -> set[str]:
        return self.challenge_manager.consumed_challenges

    def _load_enrolled_devices(self) -> None:
        """Loads registered student devices from persistent storage."""
        if self.store_path.exists():
            try:
                data = json.loads(self.store_path.read_text(encoding="utf-8"))
                for dev_id, rec in data.items():
                    self.enrolled_devices[dev_id] = rec
                    if "_sim_priv_pem" in rec:
                        try:
                            self._signing_keys[dev_id] = serialization.load_pem_private_key(
                                rec["_sim_priv_pem"].encode("utf-8"), password=None
                            )
                        except (ValueError, TypeError, OSError) as e:
                            logger.debug("Could not restore simulation key for %s: %s", dev_id, e)
                logger.info(
                    "Loaded %d enrolled student devices from %s", len(data), self.store_path
                )
            except (OSError, json.JSONDecodeError, ValueError) as e:
                logger.error("Failed to load enrolled devices from %s: %s", self.store_path, e)

    def _save_enrolled_devices(self) -> None:
        """Persists registered student devices."""
        try:
            self.store_path.parent.mkdir(parents=True, exist_ok=True)
            self.store_path.write_text(
                json.dumps(self.enrolled_devices, indent=2), encoding="utf-8"
            )
        except (OSError, TypeError, ValueError) as e:
            logger.error("Failed to save enrolled devices: %s", e)

    def sign_challenge_for_device(self, device_id: str, challenge_payload: str) -> str | None:
        """Generates an ECDSA P-256 signature for testing / simulation."""
        priv_key = self._signing_keys.get(device_id)
        if priv_key is None:
            rec = self.enrolled_devices.get(device_id)
            if rec and "_sim_priv_pem" in rec:
                try:
                    priv_key = serialization.load_pem_private_key(
                        rec["_sim_priv_pem"].encode("utf-8"), password=None
                    )
                    self._signing_keys[device_id] = priv_key
                except (ValueError, TypeError, OSError):
                    return None

        if priv_key is None:
            return None

        return sign_payload_ecdsa_p256(priv_key, challenge_payload.encode("utf-8"))

    def enroll_student_device(
        self,
        student_id: str,
        device_id: str,
        public_key_pem: str,
        device_model: str = "Generic Device Token",
        platform: str = "Hardware Token",
    ) -> bool:
        """Enrolls student companion device with its public key."""
        try:
            pub_key = load_pem_public_key(public_key_pem.encode("utf-8"))
            if not isinstance(pub_key, ec.EllipticCurvePublicKey) or not isinstance(
                pub_key.curve, ec.SECP256R1
            ):
                logger.error("Public key is not SECP256R1 / NIST P-256.")
                return False
        except (ValueError, TypeError) as e:
            logger.error("Failed to parse public key PEM: %s", e)
            return False

        self.enrolled_devices[device_id] = {
            "device_id": device_id,
            "student_id": student_id,
            "public_key_pem": public_key_pem,
            "device_model": device_model,
            "platform": platform,
            "is_active": True,
            "enrolled_at_utc": datetime.now(UTC).isoformat(),
            "revoked_at_utc": None,
            "revocation_reason": None,
        }
        self._save_enrolled_devices()
        logger.info("Enrolled student device %s for student %s", device_id, student_id)
        return True

    def revoke_student_device(self, device_id: str, reason: str) -> bool:
        """Revokes an enrolled device."""
        if device_id not in self.enrolled_devices:
            logger.warning("Attempted to revoke non-existent device: %s", device_id)
            return False

        device = self.enrolled_devices[device_id]
        device["is_active"] = False
        device["revoked_at_utc"] = datetime.now(UTC).isoformat()
        device["revocation_reason"] = reason
        self._save_enrolled_devices()
        logger.warning("Revoked device %s: %s", device_id, reason)
        return True

    def issue_session_challenge(
        self, session_id: str, validity_seconds: int | None = None
    ) -> tuple[str, str, datetime]:
        """Issues a short-lived challenge payload."""
        return self.challenge_manager.create_challenge(
            scope=session_id, ttl_seconds=validity_seconds
        )

    def verify_device_signature(
        self,
        student_id: str,
        device_id: str,
        challenge_id: str,
        signature_der_base64: str,
    ) -> tuple[bool, str | None]:
        """
        Verifies ECDSA P-256 signature against an active challenge nonce.
        """
        # 1. Device Registration Check
        device = self.enrolled_devices.get(device_id)
        if not device:
            return False, f"Unregistered device: {device_id}"

        if not device["is_active"]:
            return False, f"Device is revoked: {device.get('revocation_reason')}"

        def norm_usn(val: str) -> str:
            return val.strip().upper().replace("STUD-", "").replace("STUDENT-", "")

        if norm_usn(device["student_id"]) != norm_usn(student_id):
            return False, f"Device {device_id} is registered to another student, not {student_id}"

        # 2. Challenge Validation & Consumption (Atomic anti-replay)
        is_valid, err, challenge = self.challenge_manager.validate_and_consume(challenge_id)
        if not is_valid or challenge is None:
            return False, err or "Challenge validation failed."

        # 3. Cryptographic Signature Verification via decoupled crypto_token
        pub_key_pem = device["public_key_pem"]
        challenge_bytes = challenge["payload"].encode("utf-8")
        ok, verify_err = verify_ecdsa_p256_signature(
            public_key_pem=pub_key_pem,
            payload_bytes=challenge_bytes,
            signature_der_base64=signature_der_base64,
        )
        if not ok:
            return False, verify_err

        logger.info(
            "Successfully verified cryptographic signature for student %s on device %s (Challenge %s)",
            student_id,
            device_id,
            challenge_id,
        )
        return True, None
