"""
Per-Faculty & Central Google OAuth Credentials Resolver.

Resolution priority (strict caller isolation):
1. Live caller Google OAuth token forwarded by the web session (HERMES_CALLER_GOOGLE_TOKEN
   or matching email in .caller_session.json).
2. Persisted per-faculty token in Supabase (`public.faculty_google_tokens`) looked up by
   HERMES_CALLER_EMAIL (when that faculty has clicked "Connect Google Workspace").
3. Central departmental fallback (`%LOCALAPPDATA%\\hermes\\google_token.json`).
"""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

logger = logging.getLogger("hermes.google.oauth_creds")

PROJECT_ROOT = Path(__file__).resolve().parents[4]
HERMES_HOME = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\gowra\AppData\Local")) / "hermes"
DEFAULT_GOOGLE_TOKEN_PATH = HERMES_HOME / "google_token.json"
CALLER_SESSION_PATH = Path(r"D:\SmartAttendanceAgent\workspace\.caller_session.json")


def _read_env_vars() -> tuple[str, str]:
    supa_url = (os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL") or "").strip()
    service_key = (os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    if supa_url and service_key:
        return supa_url, service_key

    for env_path in (PROJECT_ROOT / ".env", PROJECT_ROOT / "web" / ".env.local"):
        if not env_path.exists():
            continue
        try:
            for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k in ("SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL") and not supa_url:
                    supa_url = v
                elif k == "SUPABASE_SERVICE_ROLE_KEY" and not service_key:
                    service_key = v
        except Exception:
            continue
    return supa_url, service_key


def _resolve_caller_google_context() -> tuple[str, str]:
    """Returns (caller_email, caller_google_access_token) enforcing email match against .caller_session.json."""
    env_email = (os.environ.get("HERMES_CALLER_EMAIL") or "").strip().lower()
    env_gtok = (os.environ.get("HERMES_CALLER_GOOGLE_TOKEN") or "").strip()

    file_email = ""
    file_gtok = ""
    if CALLER_SESSION_PATH.exists():
        try:
            raw = json.loads(CALLER_SESSION_PATH.read_text(encoding="utf-8"))
            file_email = str(raw.get("email") or "").strip().lower()
            file_gtok = str(raw.get("google_access_token") or "").strip()
        except Exception:
            pass

    effective_email = env_email or file_email
    if env_gtok:
        return effective_email, env_gtok
    if file_gtok and (not env_email or not file_email or env_email == file_email):
        return effective_email, file_gtok
    return effective_email, ""


def _fetch_faculty_token_from_supabase(caller_email: str) -> dict[str, Any] | None:
    if not caller_email:
        return None
    try:
        from app.services.hermes.attendance_query_service import (
            _load_caller_session_context,
            create_scoped_supabase_client,
        )

        ctx = _load_caller_session_context()
        client = create_scoped_supabase_client(ctx.get("supabase_jwt"))
        res = (
            client.table("faculty_google_tokens")
            .select("faculty_user_id, google_email, access_token, refresh_token, scopes, token_expiry")
            .ilike("google_email", caller_email)
            .limit(1)
            .execute()
        )
        rows = res.data or []
        if not rows:
            user_res = (
                client.table("users")
                .select("user_id")
                .ilike("email", caller_email)
                .limit(1)
                .execute()
            )
            user_rows = user_res.data or []
            if user_rows:
                uid = user_rows[0].get("user_id")
                if uid:
                    tok_res = (
                        client.table("faculty_google_tokens")
                        .select("faculty_user_id, google_email, access_token, refresh_token, scopes, token_expiry")
                        .eq("faculty_user_id", uid)
                        .limit(1)
                        .execute()
                    )
                    rows = tok_res.data or []
        if not rows:
            return None
        row = rows[0]
        expiry_raw = row.get("token_expiry")
        if expiry_raw:
            try:
                exp_dt = datetime.fromisoformat(str(expiry_raw).replace("Z", "+00:00"))
                if exp_dt <= datetime.now(UTC):
                    logger.info(
                        "Stored Google Workspace access token for %s is expired; checking live/central fallback.",
                        caller_email,
                    )
                    return None
            except Exception:
                pass
        return row
    except Exception as exc:
        logger.debug("Supabase faculty_google_tokens lookup skipped: %s", exc)
        return None


def save_google_credentials_file(
    creds: Credentials,
    token_path: Path | None = None,
) -> None:
    target = token_path or DEFAULT_GOOGLE_TOKEN_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(creds.to_json(), encoding="utf-8")
    except Exception as exc:
        logger.warning("Failed to persist refreshed central Google credentials: %s", exc)


def load_google_credentials_for_caller(
    default_token_path: Path | None = None,
    *,
    refresh_if_needed: bool = False,
) -> Credentials | None:
    """
    Resolves Google OAuth credentials for the active signed-in caller when connected,
    cleanly falling back to central Google Workspace credentials (%LOCALAPPDATA%\\hermes\\google_token.json).
    """
    caller_email, caller_gtok = _resolve_caller_google_context()

    if caller_gtok:
        return Credentials(token=caller_gtok)

    if caller_email:
        supa_row = _fetch_faculty_token_from_supabase(caller_email)
        if supa_row and supa_row.get("access_token"):
            return Credentials(
                token=str(supa_row["access_token"]),
                scopes=supa_row.get("scopes") or [],
            )

    target_path = default_token_path or DEFAULT_GOOGLE_TOKEN_PATH
    if not target_path.exists():
        logger.warning("Google token file not found at %s", target_path)
        return None

    try:
        tdata = json.loads(target_path.read_text(encoding="utf-8"))
        creds = Credentials(
            token=tdata.get("token"),
            refresh_token=tdata.get("refresh_token"),
            token_uri=tdata.get("token_uri"),
            client_id=tdata.get("client_id"),
            client_secret=tdata.get("client_secret"),
            scopes=tdata.get("scopes", []),
        )
        if refresh_if_needed and creds.expired and creds.refresh_token:
            logger.info("Refreshing expired central Google OAuth access token...")
            creds.refresh(Request())
            save_google_credentials_file(creds, target_path)
        return creds
    except Exception as exc:
        logger.warning("Failed to load central Google credentials: %s", exc)
        return None
