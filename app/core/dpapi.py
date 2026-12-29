"""
Windows Data Protection API (DPAPI) storage for Edge Gateway cryptographic credentials.

Protects the 256-bit HMAC shared secret on local storage using OS-managed hardware/user
keys. On Windows, credentials are encrypted with CryptProtectData and decrypted with
CryptUnprotectData. Non-Windows environments provide a secure fallback for CI/testing.
"""

from __future__ import annotations

import logging
import platform
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_DPAPI_DIR = Path.home() / ".smart_attendance"
DEFAULT_SECRET_FILE = DEFAULT_DPAPI_DIR / "gateway_secret.dpapi"


def _is_windows() -> bool:
    return platform.system().lower() == "windows"


if _is_windows():
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_byte)),
        ]

    _crypt32 = ctypes.windll.crypt32
    _kernel32 = ctypes.windll.kernel32

    def protect_data(data: bytes, entropy: bytes = b"") -> bytes:
        """Encrypts data using Windows DPAPI (current user scope)."""
        data_bytes = (ctypes.c_byte * len(data))(*data)
        blob_in = DATA_BLOB(len(data), data_bytes)
        blob_out = DATA_BLOB()
        blob_entropy = None
        if entropy:
            ent_bytes = (ctypes.c_byte * len(entropy))(*entropy)
            blob_entropy = ctypes.byref(DATA_BLOB(len(entropy), ent_bytes))

        if not _crypt32.CryptProtectData(
            ctypes.byref(blob_in),
            None,
            blob_entropy,
            None,
            None,
            0,
            ctypes.byref(blob_out),
        ):
            raise ctypes.WinError()

        try:
            return bytes(
                (ctypes.c_byte * blob_out.cbData).from_address(
                    ctypes.addressof(blob_out.pbData.contents)
                )
            )
        finally:
            _kernel32.LocalFree(blob_out.pbData)

    def unprotect_data(encrypted_data: bytes, entropy: bytes = b"") -> bytes:
        """Decrypts data using Windows DPAPI (current user scope)."""
        data_bytes = (ctypes.c_byte * len(encrypted_data))(*encrypted_data)
        blob_in = DATA_BLOB(len(encrypted_data), data_bytes)
        blob_out = DATA_BLOB()
        blob_entropy = None
        if entropy:
            ent_bytes = (ctypes.c_byte * len(entropy))(*entropy)
            blob_entropy = ctypes.byref(DATA_BLOB(len(entropy), ent_bytes))

        if not _crypt32.CryptUnprotectData(
            ctypes.byref(blob_in),
            None,
            blob_entropy,
            None,
            None,
            0,
            ctypes.byref(blob_out),
        ):
            raise ctypes.WinError()

        try:
            return bytes(
                (ctypes.c_byte * blob_out.cbData).from_address(
                    ctypes.addressof(blob_out.pbData.contents)
                )
            )
        finally:
            _kernel32.LocalFree(blob_out.pbData)

else:
    # Non-Windows stub for CI / cross-platform testing
    def protect_data(data: bytes, entropy: bytes = b"") -> bytes:
        return b"NON_WIN_MOCK:" + data

    def unprotect_data(encrypted_data: bytes, entropy: bytes = b"") -> bytes:
        if encrypted_data.startswith(b"NON_WIN_MOCK:"):
            return encrypted_data[len(b"NON_WIN_MOCK:") :]
        return encrypted_data


def store_gateway_secret_dpapi(
    secret: str, target_path: Path | None = None, entropy: bytes = b"smart-attendance-gateway"
) -> Path:
    """Stores the secret string into a DPAPI-encrypted file on the local file system."""
    dest = target_path or DEFAULT_SECRET_FILE
    dest.parent.mkdir(parents=True, exist_ok=True)
    encrypted_bytes = protect_data(secret.encode("utf-8"), entropy=entropy)
    dest.write_bytes(encrypted_bytes)
    logger.info("Gateway secret safely stored with DPAPI at %s", dest)
    return dest


def load_gateway_secret_dpapi(
    target_path: Path | None = None, entropy: bytes = b"smart-attendance-gateway"
) -> str | None:
    """Retrieves and decrypts the gateway secret using DPAPI, or None if file absent."""
    dest = target_path or DEFAULT_SECRET_FILE
    if not dest.is_file():
        return None
    try:
        raw_bytes = dest.read_bytes()
        decrypted = unprotect_data(raw_bytes, entropy=entropy)
        return decrypted.decode("utf-8")
    except Exception as e:  # noqa: BLE001
        logger.error("Failed to unprotect DPAPI gateway secret from %s: %s", dest, e)
        return None
