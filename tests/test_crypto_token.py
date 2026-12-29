"""
Unit tests for app.core.security.crypto_token.
Verifies NIST P-256 ECDSA keypair generation, signature verification,
canonical challenge formatting, TTL expiration, and anti-replay protection.
"""

from datetime import UTC, datetime, timedelta

from app.core.security.crypto_token import (
    ChallengeLifecycleManager,
    format_challenge_payload,
    generate_cryptographic_nonce,
    generate_p256_keypair,
    parse_challenge_payload,
    sign_payload_ecdsa_p256,
    verify_ecdsa_p256_signature,
)


def test_nonce_generation_and_payload_formatting():
    nonce = generate_cryptographic_nonce(16)
    assert len(nonce) == 32  # 16 bytes = 32 hex chars

    expires_iso = datetime.now(UTC).isoformat()
    payload = format_challenge_payload("chal-123", "session-456", nonce, expires_iso)
    parsed = parse_challenge_payload(payload)

    assert parsed is not None
    assert parsed["challenge_id"] == "chal-123"
    assert parsed["scope"] == "session-456"
    assert parsed["nonce"] == nonce
    assert parsed["expires_at_iso"] == expires_iso


def test_ecdsa_p256_sign_and_verify():
    priv, pub_pem = generate_p256_keypair()
    data = b"classroom-kiosk-challenge-payload-data"

    sig = sign_payload_ecdsa_p256(priv, data)
    assert isinstance(sig, str)
    assert len(sig) > 0

    valid, err = verify_ecdsa_p256_signature(pub_pem, data, sig)
    assert valid is True
    assert err is None


def test_ecdsa_tampered_payload_rejected():
    priv, pub_pem = generate_p256_keypair()
    data = b"original-data"
    sig = sign_payload_ecdsa_p256(priv, data)

    valid, err = verify_ecdsa_p256_signature(pub_pem, b"tampered-data", sig)
    assert valid is False
    assert "Invalid ECDSA signature" in err


def test_challenge_lifecycle_manager_anti_replay_and_expiry():
    mgr = ChallengeLifecycleManager(default_ttl_seconds=1)
    cid, _payload, _expires_at = mgr.create_challenge(scope="session-audit")

    assert cid in mgr.active_challenges
    assert cid.startswith("chal-")

    # Valid first consumption
    ok, err, meta = mgr.validate_and_consume(cid)
    assert ok is True
    assert err is None
    assert meta is not None
    assert meta["challenge_id"] == cid

    # Replay attack rejected
    ok2, err2, _ = mgr.validate_and_consume(cid)
    assert ok2 is False
    assert "Replay attack detected" in err2


def test_challenge_expired_rejected():
    mgr = ChallengeLifecycleManager(default_ttl_seconds=1)
    cid, _, _ = mgr.create_challenge(scope="short-lived", ttl_seconds=1)

    # Force expiration
    mgr.active_challenges[cid]["expires_at"] = datetime.now(UTC) - timedelta(seconds=5)

    ok, err, _ = mgr.validate_and_consume(cid)
    assert ok is False
    assert "expired" in err.lower()
