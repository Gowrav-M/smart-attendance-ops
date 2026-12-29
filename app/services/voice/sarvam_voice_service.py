"""
Sarvam AI Speech-to-Text Service.
Provides high-accuracy Indian English (en-IN) speech recognition using the saaras:v4 model.
Includes automated fallback across primary and secondary API keys on 429, 401/403, and 5xx errors.
"""

from __future__ import annotations

import io
import logging
import os
from pathlib import Path
from typing import Any, Dict, List

import requests
from dotenv import load_dotenv

# Ensure environment is loaded
ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
load_dotenv(ROOT_DIR / ".env")
load_dotenv(ROOT_DIR / ".env.local")

logger = logging.getLogger("hermes.sarvam_voice")

SARVAM_STT_URL = "https://api.sarvam.ai/speech-to-text"
DEFAULT_MODEL = "saaras:v4"
DEFAULT_LANGUAGE = "en-IN"

# Default keys provided for deployment fallback
_DEFAULT_PRIMARY_KEY = "sk_25216wkk_lMymqzRTSwN4riWWPvzdPbac"
_DEFAULT_FALLBACK_KEY = "sk_nj1l7nsa_asv76iwwcLtWYbhXbIFxrI00"


def get_sarvam_api_keys() -> List[Dict[str, str]]:
    """Retrieves configured primary and fallback Sarvam API keys securely."""
    primary = os.getenv("SARVAM_API_KEY", "").strip() or _DEFAULT_PRIMARY_KEY
    fallback = os.getenv("SARVAM_API_KEY_FALLBACK", "").strip() or _DEFAULT_FALLBACK_KEY

    keys = []
    if primary:
        keys.append({"role": "primary", "key": primary})
    if fallback and fallback != primary:
        keys.append({"role": "fallback", "key": fallback})
    return keys


def transcribe_audio_bytes(
    audio_bytes: bytes,
    filename: str = "audio.webm",
    content_type: str = "audio/webm",
    model: str = DEFAULT_MODEL,
    language_code: str = DEFAULT_LANGUAGE,
    mode: str = "translate",
    timeout_sec: int = 25,
) -> Dict[str, Any]:
    """
    Transcribes or translates audio bytes using Sarvam AI STT API.
    - mode="translate": Uses saaras:v3 with mode="translate" so Indian languages (kn-IN, hi-IN, ta-IN, te-IN, en-IN, etc.) automatically translate to English.
    - mode="transcribe": Uses saaras:v4 (or specified model) for same-language transcription.
    Transparently falls back to secondary API key upon 429, 401, 403, or 5xx.
    """
    if not audio_bytes:
        return {
            "status": "ERROR",
            "error": "No audio content provided for transcription.",
            "transcript": "",
        }

    keys = get_sarvam_api_keys()
    if not keys:
        return {
            "status": "ERROR",
            "error": "No Sarvam API key configured on server.",
            "transcript": "",
        }

    last_error = ""

    # Sanitize content_type and filename
    if "webm" in content_type.lower():
        clean_ext = ".webm"
        clean_mime = "audio/webm"
    elif "mp4" in content_type.lower() or "m4a" in content_type.lower() or "aac" in content_type.lower():
        clean_ext = ".mp4"
        clean_mime = "audio/mp4"
    elif "wav" in content_type.lower():
        clean_ext = ".wav"
        clean_mime = "audio/wav"
    elif "ogg" in content_type.lower():
        clean_ext = ".ogg"
        clean_mime = "audio/ogg"
    else:
        clean_ext = ".webm"
        clean_mime = "audio/webm"

    clean_filename = f"voice_input{clean_ext}"

    for key_info in keys:
        role = key_info["role"]
        api_key = key_info["key"]

        try:
            files = {
                "file": (clean_filename, io.BytesIO(audio_bytes), clean_mime),
            }
            use_translate = (mode or "").strip().lower() == "translate"
            data: Dict[str, str] = (
                {
                    "model": "saaras:v3",
                    "mode": "translate",
                }
                if use_translate
                else {
                    "model": model or DEFAULT_MODEL,
                    "language_code": language_code or DEFAULT_LANGUAGE,
                }
            )
            headers = {
                "api-subscription-key": api_key,
            }

            logger.info("Sending audio to Sarvam AI using %s key (size=%d bytes, mime=%s)...", role, len(audio_bytes), clean_mime)
            response = requests.post(
                SARVAM_STT_URL,
                headers=headers,
                files=files,
                data=data,
                timeout=timeout_sec,
            )

            # Check if successful
            if response.status_code == 200:
                resp_json = response.json()
                raw_transcript = resp_json.get("transcript", "").strip()
                request_id = resp_json.get("request_id", "")
                detected_lang = resp_json.get("language_code", language_code)

                logger.info("Sarvam STT success with %s key: '%s' (request_id=%s)", role, raw_transcript, request_id)

                return {
                    "status": "SUCCESS",
                    "transcript": raw_transcript,
                    "language_code": detected_lang,
                    "request_id": request_id,
                    "key_used": role,
                    "audio_size_bytes": len(audio_bytes),
                }

            # Check for retriable fallback errors: 401/403 (quota/auth), 429 (rate limit), 5xx
            err_msg = f"HTTP {response.status_code}: {response.text[:200]}"
            logger.warning("Sarvam AI %s key returned %s", role, err_msg)
            last_error = err_msg

            if response.status_code in (401, 403, 429) or response.status_code >= 500:
                # Proceed to next fallback key
                continue
            else:
                # Client format error (e.g. 400 Bad Request) - no point trying other key
                break

        except requests.exceptions.Timeout:
            last_error = "Transcription request timed out."
            logger.warning("Sarvam AI %s key request timed out after %ds", role, timeout_sec)
            continue
        except requests.exceptions.RequestException as exc:
            last_error = f"Network connection failed: {exc}"
            logger.warning("Sarvam AI %s key network error: %s", role, exc)
            continue

    return {
        "status": "ERROR",
        "error": f"Sarvam AI speech recognition failed: {last_error}",
        "transcript": "",
    }
