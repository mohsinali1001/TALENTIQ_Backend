"""Supabase JWT verification (HS256 secret or JWKS) (BE-01)."""
from __future__ import annotations

from functools import lru_cache
from typing import Any

import jwt
from fastapi import status
from jwt import PyJWKClient

from app.core.config import Settings
from app.core.exceptions import AppError


@lru_cache(maxsize=4)
def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url)


def decode_supabase_jwt(token: str, settings: Settings) -> dict[str, Any]:
    """Verify signature, expiry, and audience='authenticated' on a Supabase access token."""
    if not token:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHENTICATED", "Missing access token.")

    try:
        if settings.SUPABASE_JWT_SECRET:
            payload = jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                audience="authenticated",
            )
        elif settings.SUPABASE_JWKS_URL or settings.SUPABASE_URL:
            jwks_url = settings.SUPABASE_JWKS_URL or f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"
            signing_key = _get_jwks_client(jwks_url).get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256", "ES256"],
                audience="authenticated",
            )
        else:
            raise AppError(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "DB_UNAVAILABLE",
                "Authentication verifier is not configured.",
            )
    except AppError:
        raise
    except jwt.ExpiredSignatureError as exc:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHENTICATED", "Access token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHENTICATED", "Invalid access token.") from exc

    if not payload.get("sub"):
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHENTICATED", "Token missing subject.")
    return payload
