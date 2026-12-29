"""
Reusable Cryptographic Token & Asymmetric Signature Primitives.
Provides NIST P-256 (secp256r1) ECDSA signature verification, high-entropy nonce generation,
challenge payload lifecycle management, and anti-replay protection.

Designed as an independent, reusable security module for hardware token verification
and future Phase 10 IoT device integration.
"""

import base64
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from app.core.logging import logger


def generate_cryptographic_nonce(length_bytes: int = 16) -> str:
    """Generates a cryptographically secure random hexadecimal nonce."""
    return secrets.token_hex(length_bytes)


def format_challenge_payload(
    challenge_id: str,
    scope: str,
    nonce: str,
    expires_at_iso: str,
) -> str:
    """Formats a canonical challenge string: challenge_id|scope|nonce|expires_at_iso."""
    return f"{challenge_id}|{scope}|{nonce}|{expires_at_iso}"


def parse_challenge_payload(payload: str) -> dict[str, str] | None:
    """Parses and validates a canonical challenge payload."""
    parts = payload.strip().split("|")
    if len(parts) != 4:
        return None
    return {
        "challenge_id": parts[0],
        "scope": parts[1],
        "nonce": parts[2],
        "expires_at_iso": parts[3],
    }


def verify_ecdsa_p256_signature(
    public_key_pem: str,
    payload_bytes: bytes,
    signature_der_base64: str,
) -> tuple[bool, str | None]:
    """
    Verifies an ECDSA P-256 (secp256r1) signature over SHA-256.

    Parameters:
        public_key_pem: PEM-encoded SubjectPublicKeyInfo string.
        payload_bytes: The canonical raw bytes that were signed.
        signature_der_base64: Base64-encoded ASN.1 DER signature.

    Returns:
        (True, None) on cryptographic match.
        (False, error_description) on mismatch or malformed inputs.
    """
    try:
        pub_key = load_pem_public_key(public_key_pem.encode("utf-8"))
        if not isinstance(pub_key, ec.EllipticCurvePublicKey):
            return False, "Public key is not an Elliptic Curve key."
        if not isinstance(pub_key.curve, ec.SECP256R1):
            return False, "Public key curve is not SECP256R1 (NIST P-256)."

        signature_bytes = base64.b64decode(signature_der_base64)
        pub_key.verify(signature_bytes, payload_bytes, ec.ECDSA(hashes.SHA256()))  # type: ignore
        return True, None
    except InvalidSignature:
        return False, "Cryptographic verification failed: Invalid ECDSA signature."
    except (ValueError, TypeError) as e:
        return False, f"Signature decode error: {e}"


def generate_p256_keypair() -> tuple[ec.EllipticCurvePrivateKey, str]:
    """
    Generates a new NIST P-256 private key and its corresponding public key PEM string.
    Useful for testing, companion device simulation, or enrollment workflows.
    """
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_pem = (
        private_key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )
    return private_key, public_pem


def sign_payload_ecdsa_p256(
    private_key: ec.EllipticCurvePrivateKey,
    payload_bytes: bytes,
) -> str:
    """Signs raw bytes using ECDSA-SHA256 and returns a Base64-encoded DER signature."""
    sig_bytes = private_key.sign(payload_bytes, ec.ECDSA(hashes.SHA256()))
    return base64.b64encode(sig_bytes).decode("utf-8")


class ChallengeLifecycleManager:
    """
    Manages short-lived cryptographic challenge nonces with strict TTL expiration,
    single-use consumption guards, and replay attack prevention.
    """

    def __init__(self, default_ttl_seconds: int = 30):
        self.default_ttl_seconds = default_ttl_seconds
        self.active_challenges: dict[str, dict[str, Any]] = {}
        self.consumed_challenges: set[str] = set()

    def create_challenge(
        self, scope: str, ttl_seconds: int | None = None
    ) -> tuple[str, str, datetime]:
        """
        Creates a new unique challenge for the given session or device scope.

        Returns:
            (challenge_id, canonical_payload, expires_at_utc)
        """
        ttl = ttl_seconds or self.default_ttl_seconds
        challenge_id = f"chal-{uuid.uuid4().hex[:12]}"
        nonce = generate_cryptographic_nonce(16)
        now = datetime.now(UTC)
        expires_at = now + timedelta(seconds=ttl)

        payload = format_challenge_payload(
            challenge_id=challenge_id,
            scope=scope,
            nonce=nonce,
            expires_at_iso=expires_at.isoformat(),
        )

        self.active_challenges[challenge_id] = {
            "challenge_id": challenge_id,
            "scope": scope,
            "payload": payload,
            "nonce": nonce,
            "created_at": now,
            "expires_at": expires_at,
        }

        logger.debug(
            "Issued cryptographic challenge %s (scope: %s, TTL: %ds)", challenge_id, scope, ttl
        )
        return challenge_id, payload, expires_at

    def validate_and_consume(
        self, challenge_id: str
    ) -> tuple[bool, str | None, dict[str, Any] | None]:
        """
        Validates challenge existence, freshness, and single-use consumption.
        On success, atomically marks the challenge as consumed to prevent replay.

        Returns:
            (is_valid, error_reason, challenge_metadata)
        """
        if challenge_id in self.consumed_challenges:
            return False, "Replay attack detected: Challenge has already been consumed.", None

        challenge = self.active_challenges.get(challenge_id)
        if not challenge:
            return False, f"Invalid or unknown challenge: {challenge_id}", None

        now = datetime.now(UTC)
        if now > challenge["expires_at"]:
            return (
                False,
                f"Challenge expired {(now - challenge['expires_at']).total_seconds():.1f}s ago.",
                None,
            )

        # Mark consumed atomically
        self.consumed_challenges.add(challenge_id)
        self.active_challenges.pop(challenge_id, None)

        return True, None, challenge

    def purge_expired(self) -> int:
        """Purges expired challenges from memory to prevent memory accumulation."""
        now = datetime.now(UTC)
        expired_ids = [
            cid for cid, rec in self.active_challenges.items() if now > rec["expires_at"]
        ]
        for cid in expired_ids:
            self.active_challenges.pop(cid, None)
        return len(expired_ids)
