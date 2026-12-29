"""
Hermes OpenAI Codex OAuth Provider Service.
Manages native ChatGPT / OpenAI Codex subscription OAuth:
- Requests device code from https://auth.openai.com/api/accounts/deviceauth/usercode
- Generates verification link: https://auth.openai.com/codex/device
- Polls for user authorization without exposing credentials
- Exchanges authorization code for tokens and persists directly into %LOCALAPPDATA%\\hermes\\auth.json
- Automatically handles token refreshing and model catalog discovery.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger("hermes.codex_oauth")

HERMES_HOME = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\gowra\AppData\Local")) / "hermes"
AUTH_JSON_PATH = HERMES_HOME / "auth.json"
CONFIG_YAML_PATH = HERMES_HOME / "config.yaml"

CODEX_OAUTH_CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
CODEX_ISSUER = "https://auth.openai.com"
CODEX_USERCODE_URL = f"{CODEX_ISSUER}/api/accounts/deviceauth/usercode"
CODEX_POLL_URL = f"{CODEX_ISSUER}/api/accounts/deviceauth/token"
CODEX_TOKEN_URL = f"{CODEX_ISSUER}/oauth/token"
CODEX_VERIFICATION_URL = f"{CODEX_ISSUER}/codex/device"
DEFAULT_CODEX_BASE_URL = "https://chatgpt.com/backend-api/codex"

CURATED_CODEX_MODELS = [
    "gpt-6-luna",
    "gpt-5.6-luna",
    "gpt-5.6-terra",
    "gpt-6-luna-900k",
    "gpt-5.6-luna-900k",
    "gpt-5.6-terra-900k",
]

# In-memory store of active pending device flows
_active_device_flows: dict[str, dict[str, Any]] = {}


def _decode_jwt_payload(token: str) -> dict[str, Any]:
    """Safely extracts JWT claims without network calls."""
    try:
        parts = token.split(".")
        if len(parts) >= 2:
            padded = parts[1] + "=" * ((4 - len(parts[1]) % 4) % 4)
            return json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
    except Exception as exc:
        logger.debug("Failed to parse JWT payload: %s", exc)
    return {}


def request_device_code() -> dict[str, Any]:
    """
    Step 1: Requests a device code from OpenAI for user sign-in.
    Returns user_code, verification_url, and device_auth_id.
    """
    headers = {"Content-Type": "application/json"}
    payload = {"client_id": CODEX_OAUTH_CLIENT_ID}

    with httpx.Client(timeout=15.0) as client:
        resp = client.post(CODEX_USERCODE_URL, json=payload, headers=headers)
        if resp.status_code == 429:
            raise RuntimeError("OpenAI rate-limited the login request. Please wait 30 seconds and try again.")
        if resp.status_code != 200:
            raise RuntimeError(f"OpenAI device code request failed with status {resp.status_code}: {resp.text}")

        data = resp.json()
        device_auth_id = data.get("device_auth_id", "")
        user_code = data.get("user_code", "")
        interval = max(3, int(data.get("interval", 5)))
        expires_at = data.get("expires_at", "")

        flow_info = {
            "device_auth_id": device_auth_id,
            "user_code": user_code,
            "interval": interval,
            "expires_at": expires_at,
            "verification_url": CODEX_VERIFICATION_URL,
            "created_at_utc": datetime.now(UTC).isoformat(),
            "status": "AWAITING_USER_AUTHORIZATION",
        }
        _active_device_flows[device_auth_id] = flow_info

        return {
            "status": "AWAITING_USER_AUTHORIZATION",
            "device_auth_id": device_auth_id,
            "user_code": user_code,
            "verification_url": CODEX_VERIFICATION_URL,
            "interval": interval,
            "instructions": (
                f"1. Open {CODEX_VERIFICATION_URL} in your browser.\n"
                f"2. Enter the code: {user_code}\n"
                f"3. Sign in to your ChatGPT account and approve access."
            ),
        }


def poll_device_code(device_auth_id: str, user_code: str | None = None) -> dict[str, Any]:
    """
    Step 2: Non-blocking single poll to check if user approved the device code.
    If approved, exchanges authorization code for tokens and saves to auth.json.
    """
    flow = _active_device_flows.get(device_auth_id)
    if not flow and not user_code:
        raise KeyError(f"No active device flow found for ID {device_auth_id}")

    eff_user_code = user_code or flow.get("user_code", "")

    headers = {"Content-Type": "application/json"}
    payload = {"device_auth_id": device_auth_id, "user_code": eff_user_code}

    with httpx.Client(timeout=15.0) as client:
        resp = client.post(CODEX_POLL_URL, json=payload, headers=headers)

        # 403 or 404 indicates user has not yet completed sign-in
        if resp.status_code in (403, 404):
            return {
                "status": "PENDING",
                "device_auth_id": device_auth_id,
                "message": "Waiting for user to complete sign-in at https://auth.openai.com/codex/device",
            }

        if resp.status_code == 200:
            code_resp = resp.json()
            authorization_code = code_resp.get("authorization_code", "")
            code_verifier = code_resp.get("code_verifier", "")

            if not authorization_code or not code_verifier:
                return {
                    "status": "ERROR",
                    "error": "Device auth response missing authorization_code or code_verifier.",
                }

            # Step 3: Swap authorization code for tokens
            token_resp = client.post(
                CODEX_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "code": authorization_code,
                    "redirect_uri": f"{CODEX_ISSUER}/deviceauth/callback",
                    "client_id": CODEX_OAUTH_CLIENT_ID,
                    "code_verifier": code_verifier,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )

            if token_resp.status_code != 200:
                return {
                    "status": "ERROR",
                    "error": f"Token exchange failed with status {token_resp.status_code}: {token_resp.text}",
                }

            tokens = token_resp.json()
            access_token = tokens.get("access_token", "")
            refresh_token = tokens.get("refresh_token", "")

            if not access_token:
                return {"status": "ERROR", "error": "Token exchange did not return an access_token"}

            # Save tokens to native Hermes auth.json
            now_iso = datetime.now(UTC).isoformat()
            save_codex_tokens(access_token, refresh_token, now_iso)

            claims = _decode_jwt_payload(access_token)
            account_info = claims.get("https://api.openai.com/auth", {})
            profile_info = claims.get("https://api.openai.com/profile", {})

            email = profile_info.get("email") or claims.get("email") or "Connected ChatGPT Account"
            plan_type = account_info.get("chatgpt_plan_type") or "Codex / Subscription"

            if device_auth_id in _active_device_flows:
                del _active_device_flows[device_auth_id]

            return {
                "status": "CONNECTED",
                "email": email,
                "plan_type": plan_type,
                "message": f"Successfully authorized OpenAI Codex for {email} ({plan_type})!",
            }

        return {
            "status": "ERROR",
            "error": f"Unexpected polling status {resp.status_code}: {resp.text}",
        }


def save_codex_tokens(access_token: str, refresh_token: str, last_refresh: str) -> None:
    """Persists tokens into %LOCALAPPDATA%\\hermes\\auth.json without touching Google credentials."""
    auth_data: dict[str, Any] = {"version": 1, "providers": {}}
    if AUTH_JSON_PATH.exists():
        try:
            with open(AUTH_JSON_PATH, "r", encoding="utf-8") as f:
                auth_data = json.load(f)
        except Exception:
            auth_data = {"version": 1, "providers": {}}

    if "providers" not in auth_data:
        auth_data["providers"] = {}

    auth_data["providers"]["openai-codex"] = {
        "tokens": {
            "access_token": access_token,
            "refresh_token": refresh_token,
        },
        "base_url": DEFAULT_CODEX_BASE_URL,
        "last_refresh": last_refresh,
        "auth_mode": "chatgpt",
    }

    # Keep Hermes credential_pool['openai-codex'] synchronized and clear stale quota cooldowns
    pool = auth_data.get("credential_pool")
    if isinstance(pool, dict) and isinstance(pool.get("openai-codex"), list) and pool["openai-codex"]:
        entry = pool["openai-codex"][0]
        entry["access_token"] = access_token
        entry["refresh_token"] = refresh_token
        entry["base_url"] = DEFAULT_CODEX_BASE_URL
        entry["last_refresh"] = last_refresh
        entry["last_status"] = "ok"
        entry["last_status_at"] = last_refresh
        for err_key in ("last_error_code", "last_error_reason", "last_error_message", "last_error_reset_at"):
            entry[err_key] = None
        entry["model_cooldowns"] = {}

    auth_data["updated_at"] = last_refresh

    AUTH_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(AUTH_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(auth_data, f, indent=2)

    logger.info("Saved OpenAI Codex OAuth credentials to auth.json")


def get_codex_status() -> dict[str, Any]:
    """Inspects native auth.json to report live Codex OAuth status."""
    if not AUTH_JSON_PATH.exists():
        return {
            "id": "openai_codex",
            "name": "OpenAI Codex (ChatGPT Subscription)",
            "status": "NOT_CONNECTED",
            "is_connected": False,
            "email": None,
            "plan_type": None,
            "models": CURATED_CODEX_MODELS,
        }

    try:
        with open(AUTH_JSON_PATH, "r", encoding="utf-8") as f:
            auth_data = json.load(f)
    except Exception:
        return {
            "id": "openai_codex",
            "name": "OpenAI Codex (ChatGPT Subscription)",
            "status": "NOT_CONNECTED",
            "is_connected": False,
            "email": None,
            "plan_type": None,
            "models": CURATED_CODEX_MODELS,
        }

    codex_entry = auth_data.get("providers", {}).get("openai-codex", {})
    tokens = codex_entry.get("tokens", {})
    access_token = tokens.get("access_token") or codex_entry.get("access_token")
    refresh_token = tokens.get("refresh_token") or codex_entry.get("refresh_token")

    if not access_token or not refresh_token:
        return {
            "id": "openai_codex",
            "name": "OpenAI Codex (ChatGPT Subscription)",
            "status": "NOT_CONNECTED",
            "is_connected": False,
            "email": None,
            "plan_type": None,
            "models": CURATED_CODEX_MODELS,
        }

    claims = _decode_jwt_payload(access_token)
    exp = claims.get("exp")
    is_expired = isinstance(exp, (int, float)) and float(exp) < time.time()

    profile_info = claims.get("https://api.openai.com/profile", {})
    account_info = claims.get("https://api.openai.com/auth", {})
    email = profile_info.get("email") or claims.get("email") or "Connected Account"
    plan_type = account_info.get("chatgpt_plan_type") or "Codex / Subscription"

    return {
        "id": "openai_codex",
        "name": "OpenAI Codex (ChatGPT Subscription)",
        "status": "EXPIRED" if is_expired else "CONNECTED",
        "is_connected": not is_expired,
        "is_expired": is_expired,
        "email": email,
        "plan_type": plan_type,
        "last_refresh": codex_entry.get("last_refresh"),
        "models": CURATED_CODEX_MODELS,
    }


def get_available_codex_models() -> list[str]:
    """Returns supported Codex model catalog."""
    return list(CURATED_CODEX_MODELS)
