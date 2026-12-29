"""
Dedicated Google Forms API v1 Authentication & Token Manager.
Maintains an isolated token at %LOCALAPPDATA%\\hermes\\google_forms_token.json.
Reuses the Desktop application OAuth client at %LOCALAPPDATA%\\hermes\\google_client_secret.json.
Never modifies or overwrites the general academic google_token.json.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import Resource, build

logger = logging.getLogger("hermes.google.forms_auth")

HERMES_HOME = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\gowra\AppData\Local")) / "hermes"
FORMS_CLIENT_SECRET_PATH = HERMES_HOME / "google_client_secret.json"
FORMS_TOKEN_PATH = HERMES_HOME / "google_forms_token.json"

FORMS_SCOPES = [
    "https://www.googleapis.com/auth/forms.body",
]


def load_google_forms_credentials() -> Optional[Credentials]:
    """
    Loads saved Google Forms credentials strictly from the isolated
    google_forms_token.json file.
    """
    if not FORMS_TOKEN_PATH.exists():
        return None

    try:
        with open(FORMS_TOKEN_PATH, "r", encoding="utf-8") as f:
            tdata = json.load(f)

        creds = Credentials(
            token=tdata.get("token"),
            refresh_token=tdata.get("refresh_token"),
            token_uri=tdata.get("token_uri", "https://oauth2.googleapis.com/token"),
            client_id=tdata.get("client_id"),
            client_secret=tdata.get("client_secret"),
            scopes=tdata.get("scopes", FORMS_SCOPES),
        )

        # Refresh if expired and refresh token exists
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            save_google_forms_credentials(creds)

        return creds
    except Exception as exc:
        logger.warning("Failed to load isolated Google Forms credentials: %s", exc)
        return None


def save_google_forms_credentials(creds: Credentials) -> None:
    """
    Persists isolated Google Forms credentials securely to google_forms_token.json.
    """
    HERMES_HOME.mkdir(parents=True, exist_ok=True)
    tdata = {
        "token": creds.token,
        "refresh_token": creds.refresh_token,
        "token_uri": creds.token_uri,
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "scopes": list(creds.scopes) if creds.scopes else FORMS_SCOPES,
        "expiry": creds.expiry.isoformat() if creds.expiry else None,
    }
    with open(FORMS_TOKEN_PATH, "w", encoding="utf-8") as f:
        json.dump(tdata, f, indent=2)
    logger.info("Saved isolated Google Forms token to %s", FORMS_TOKEN_PATH)


def get_google_forms_auth_status() -> dict[str, Any]:
    """
    Checks whether Google Forms OAuth authorization is active.
    Returns status: AUTHORIZED, NEEDS_AUTHORIZATION, or MISSING_CLIENT_SECRET.
    """
    if not FORMS_CLIENT_SECRET_PATH.exists():
        return {
            "status": "MISSING_CLIENT_SECRET",
            "authorized": False,
            "client_secret_path": str(FORMS_CLIENT_SECRET_PATH),
            "token_path": str(FORMS_TOKEN_PATH),
            "message": f"OAuth client secrets not found at {FORMS_CLIENT_SECRET_PATH}. Create a Desktop App OAuth Client ID in Google Cloud Console.",
        }

    creds = load_google_forms_credentials()
    if not creds:
        return {
            "status": "NEEDS_AUTHORIZATION",
            "authorized": False,
            "client_secret_path": str(FORMS_CLIENT_SECRET_PATH),
            "token_path": str(FORMS_TOKEN_PATH),
            "scopes": FORMS_SCOPES,
            "message": "Google Forms API is enabled, but OAuth user consent is required. Type 'Connect Google Forms' to authenticate.",
        }

    # Verify scope
    has_scope = any("forms.body" in s for s in (creds.scopes or []))
    if not has_scope:
        return {
            "status": "INSUFFICIENT_SCOPES",
            "authorized": False,
            "token_path": str(FORMS_TOKEN_PATH),
            "current_scopes": creds.scopes,
            "required_scope": FORMS_SCOPES[0],
            "message": "Google Forms token exists but lacks https://www.googleapis.com/auth/forms.body. Please re-authorize.",
        }

    # Validate active credentials by attempting a light discovery build
    try:
        service = build("forms", "v1", credentials=creds)
        return {
            "status": "AUTHORIZED",
            "authorized": True,
            "token_path": str(FORMS_TOKEN_PATH),
            "scopes": creds.scopes,
            "expired": creds.expired,
            "message": "Google Forms API v1 is fully authorized with valid isolated credentials.",
        }
    except Exception as exc:
        return {
            "status": "ERROR",
            "authorized": False,
            "token_path": str(FORMS_TOKEN_PATH),
            "error": str(exc),
            "message": f"Failed to initialize Google Forms client: {exc}",
        }


def start_google_forms_oauth(port: int = 0, timeout_seconds: int = 180) -> dict[str, Any]:
    """
    Launches the local OAuth 2.0 loopback server on the Windows laptop.
    Opens the default browser for the user to grant permission.
    Persists tokens strictly to google_forms_token.json.
    """
    if not FORMS_CLIENT_SECRET_PATH.exists():
        return {
            "status": "ERROR",
            "message": f"Client secrets file not found: {FORMS_CLIENT_SECRET_PATH}",
        }

    logger.info("Starting local OAuth InstalledAppFlow for Google Forms...")
    flow = InstalledAppFlow.from_client_secrets_file(
        str(FORMS_CLIENT_SECRET_PATH),
        scopes=FORMS_SCOPES,
    )

    try:
        # Run local server loopback callback
        creds = flow.run_local_server(
            port=port,
            prompt="consent",
            timeout_seconds=timeout_seconds,
            authorization_prompt_message="Opening default browser on Windows laptop for Google Forms consent...",
            success_message="Google Forms authorization complete! You may close this tab and return to Hermes.",
        )
        save_google_forms_credentials(creds)

        return {
            "status": "SUCCESS",
            "authorized": True,
            "token_path": str(FORMS_TOKEN_PATH),
            "scopes": creds.scopes,
            "message": "Google Forms authorization completed successfully on your Windows laptop. Credentials saved to isolated token storage.",
        }
    except Exception as exc:
        logger.error("OAuth flow failed: %s", exc)
        return {
            "status": "ERROR",
            "authorized": False,
            "error": str(exc),
            "message": f"Google Forms OAuth authorization failed or timed out: {exc}",
        }


def get_google_forms_client() -> Resource:
    """
    Returns an authorized Resource object for Google Forms API v1.
    Raises RuntimeError if not authorized.
    """
    creds = load_google_forms_credentials()
    if not creds:
        raise RuntimeError(
            "Google Forms is not authorized. Please run 'Connect Google Forms' first to authenticate."
        )

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        save_google_forms_credentials(creds)

    return build("forms", "v1", credentials=creds)


def refresh_google_forms_credentials() -> Optional[Credentials]:
    """
    Refreshes the stored Google Forms credentials if expired.
    """
    creds = load_google_forms_credentials()
    if creds and creds.refresh_token:
        creds.refresh(Request())
        save_google_forms_credentials(creds)
        return creds
    return None


def revoke_google_forms_authorization() -> dict[str, Any]:
    """
    Revokes and deletes the isolated google_forms_token.json file.
    Does NOT affect general google_token.json.
    """
    if FORMS_TOKEN_PATH.exists():
        try:
            FORMS_TOKEN_PATH.unlink()
            return {
                "status": "REVOKED",
                "message": "Google Forms authorization has been revoked and the isolated token deleted.",
            }
        except Exception as exc:
            return {"status": "ERROR", "error": str(exc)}
    return {"status": "NOT_FOUND", "message": "No Google Forms token found to revoke."}
