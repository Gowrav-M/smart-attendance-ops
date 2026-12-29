"""
Trusted Server-Side Admin Authentication & Authorization Service.
Verifies Supabase JWT access tokens against Supabase GoTrue and confirms
the user's authoritative role in public.users identity records.

Guarantees:
1. No client-supplied role or operator_id is ever trusted.
2. Every privileged biometric operation requires a valid Supabase Bearer token.
3. Tokens are verified against Supabase GoTrue (/auth/v1/user).
4. The user's role is queried from the trusted public.users database table.
5. Fails closed (401 for invalid/expired tokens, 403 for non-ADMIN roles).
6. Never exposes service-role keys or signing secrets to the client.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Callable, Optional

import httpx
from fastapi import Header, HTTPException, Request, status

from app.core.logging import logger

DEFAULT_SUPABASE_URL = os.environ.get("NEXT_PUBLIC_SUPABASE_URL", "")
DEFAULT_SUPABASE_ANON_KEY = os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY", "")


@dataclass
class AuthenticatedAdmin:
    user_id: str
    email: str
    full_name: str
    role: str = "ADMIN"


class AdminAuthService:
    def __init__(
        self,
        supabase_url: str | None = None,
        supabase_anon_key: str | None = None,
        token_verifier_override: Optional[Callable[[str], Optional[dict[str, Any]]]] = None,
    ):
        self.supabase_url = (supabase_url or os.environ.get("SUPABASE_URL") or DEFAULT_SUPABASE_URL).rstrip("/")
        self.supabase_anon_key = supabase_anon_key or os.environ.get("SUPABASE_ANON_KEY") or DEFAULT_SUPABASE_ANON_KEY
        self._verifier_override = token_verifier_override

    def set_verifier_override(self, override: Optional[Callable[[str], Optional[dict[str, Any]]]]) -> None:
        """Allows test fixtures to supply mock token validation without network calls."""
        self._verifier_override = override

    async def verify_admin_token(self, token: str) -> AuthenticatedAdmin:
        """
        Validates token server-side, resolves user identity, and checks database role.
        Fails closed on any error (401 for token issues, 403 for unauthorized roles).
        """
        if not token or not token.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing authentication credentials. An active Supabase ADMIN session token is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        clean_token = token.strip()

        # 1. Custom / test verifier override (used in automated security test suite)
        if self._verifier_override is not None:
            user_info = self._verifier_override(clean_token)
            if user_info is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid, expired, or unverifiable authentication session.",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            role = str(user_info.get("role", "")).upper()
            if role != "ADMIN":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Access Denied: Role '{role}' is not authorized. Only verified ADMIN users can perform biometric operations.",
                )
            return AuthenticatedAdmin(
                user_id=str(user_info.get("user_id", "test-admin-id")),
                email=str(user_info.get("email", "admin@institution.edu.in")),
                full_name=str(user_info.get("full_name", "System Administrator")),
                role="ADMIN",
            )

        # 2. Live Supabase GoTrue Verification
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                gotrue_resp = await client.get(
                    f"{self.supabase_url}/auth/v1/user",
                    headers={
                        "apikey": self.supabase_anon_key,
                        "Authorization": f"Bearer {clean_token}",
                    },
                )
        except Exception as exc:
            logger.error("Failed to connect to Supabase Auth: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication server unavailable or connection failed.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

        if gotrue_resp.status_code != 200:
            logger.warning("Supabase GoTrue rejected access token (HTTP %d)", gotrue_resp.status_code)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid, expired, or unverifiable authentication session.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        user_data = gotrue_resp.json()
        user_id = user_data.get("id")
        user_email = user_data.get("email", "")

        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid user session: missing user identifier.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # 3. Retrieve authoritative role from trusted database record (public.users)
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                user_resp = await client.get(
                    f"{self.supabase_url}/rest/v1/users?user_id=eq.{user_id}&select=user_id,email,full_name,role,is_active",
                    headers={
                        "apikey": self.supabase_anon_key,
                        "Authorization": f"Bearer {clean_token}",
                    },
                )
        except Exception as exc:
            logger.error("Failed to query public.users: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Failed to verify user authorization status.",
            ) from exc

        if user_resp.status_code != 200 or not user_resp.json():
            logger.warning("User %s not found in public.users (HTTP %d)", user_id, user_resp.status_code)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is deactivated or not found in identity registry.",
            )

        user_records = user_resp.json()
        db_user = user_records[0]

        if not db_user.get("is_active", False):
            logger.warning("Inactive account attempted access: %s", user_email)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is deactivated.",
            )

        actual_role = str(db_user.get("role", "")).upper()
        if actual_role != "ADMIN":
            logger.warning("Non-admin role '%s' attempted biometric operation: %s", actual_role, user_email)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: Role '{actual_role}' is not authorized. Only verified ADMIN users can perform biometric operations.",
            )

        return AuthenticatedAdmin(
            user_id=db_user.get("user_id", user_id),
            email=db_user.get("email", user_email),
            full_name=db_user.get("full_name", user_email.split("@")[0]),
            role="ADMIN",
        )


_global_admin_auth_service: AdminAuthService | None = None


def get_admin_auth_service() -> AdminAuthService:
    global _global_admin_auth_service
    if _global_admin_auth_service is None:
        _global_admin_auth_service = AdminAuthService()
    return _global_admin_auth_service


def set_admin_auth_service(svc: AdminAuthService) -> None:
    global _global_admin_auth_service
    _global_admin_auth_service = svc


async def require_authenticated_admin(
    request: Request,
    authorization: Optional[str] = Header(None, alias="Authorization"),
) -> AuthenticatedAdmin:
    """
    FastAPI dependency ensuring the caller presents a verified Supabase access token
    belonging to an active user with role == 'ADMIN'.
    Derives identity exclusively from verified token and database record.
    """
    token: Optional[str] = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
    elif "sb-access-token" in request.cookies:
        token = request.cookies.get("sb-access-token")
    elif request.headers.get("X-Admin-Token"):
        token = request.headers.get("X-Admin-Token")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials. An active Supabase ADMIN session token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return await get_admin_auth_service().verify_admin_token(token)
