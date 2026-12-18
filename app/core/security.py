"""Supabase JWT verification (HS256 secret or JWKS) (BE-01)."""
from __future__ import annotations

from functools import lru_cache
from typing import Any

import jwt
from fastapi import status
from jwt import PyJWKClient, PyJWKClientConnectionError, PyJWKClientError

from app.core.config import Settings
from app.core.exceptions import AppError

ASYMMETRIC_ALGS = {"RS256", "ES256"}


@lru_cache(maxsize=4)
def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True)


def decode_supabase_jwt(token: str, settings: Settings) -> dict[str, Any]:
    """Verify signature, expiry, and audience='authenticated' on a Supabase access token."""
    if not token:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHENTICATED", "Missing access token.")

    try:
        header = jwt.get_unverified_header(token)
        alg = header.get("alg")

        if alg == "HS256":
            if not settings.SUPABASE_JWT_SECRET:
                raise AppError(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "DB_UNAVAILABLE",
                    "Authentication verifier is not configured.",
                )
            payload = jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                audience="authenticated",
            )
        elif alg in ASYMMETRIC_ALGS:
            if not (settings.SUPABASE_JWKS_URL or settings.SUPABASE_URL):
                raise AppError(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "DB_UNAVAILABLE",
                    "Authentication verifier is not configured.",
                )
            jwks_url = settings.SUPABASE_JWKS_URL or f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"
            signing_key = _get_jwks_client(jwks_url).get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=[alg],
                audience="authenticated",
            )
        else:
            raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHENTICATED", "Invalid access token.")
    except AppError:
        raise
    except PyJWKClientConnectionError as exc:
        raise AppError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "DB_UNAVAILABLE",
            "Authentication key service is unavailable.",
        ) from exc
    except jwt.ExpiredSignatureError as exc:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHENTICATED", "Access token has expired.") from exc
    except (jwt.InvalidTokenError, PyJWKClientError) as exc:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHENTICATED", "Invalid access token.") from exc

    if not payload.get("sub"):
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHENTICATED", "Token missing subject.")
    return payload
