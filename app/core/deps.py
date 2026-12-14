"""FastAPI dependencies for auth, profile loading, role guards, and Supabase clients."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import Client

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import decode_supabase_jwt
from app.repositories.profile_repo import ProfileRepository
from app.repositories.supabase_client import create_admin_client, create_anon_client, create_user_client

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user_id: str
    access_token: str
    profile: dict[str, Any]


def get_bearer_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHENTICATED", "Authorization Bearer token required.")
    return credentials.credentials


def get_user_supabase(
    token: str = Depends(get_bearer_token),
    settings: Settings = Depends(get_settings),
) -> Client:
    return create_user_client(settings, token)


def get_admin_supabase(settings: Settings = Depends(get_settings)) -> Client:
    return create_admin_client(settings)


def get_anon_supabase(settings: Settings = Depends(get_settings)) -> Client:
    return create_anon_client(settings)


def get_current_user_id(
    token: str = Depends(get_bearer_token),
    settings: Settings = Depends(get_settings),
) -> str:
    claims = decode_supabase_jwt(token, settings)
    return str(claims["sub"])


def get_current_profile(
    user_id: str = Depends(get_current_user_id),
    token: str = Depends(get_bearer_token),
    sb_user: Client = Depends(get_user_supabase),
) -> AuthContext:
    """Load the user's profile and role from the profiles table (BE-02)."""
    repo = ProfileRepository(sb_user)
    profile = repo.get_profile(user_id)
    if not profile:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHENTICATED", "User profile not found.")
    if profile.get("account_status") == "suspended":
        raise AppError(status.HTTP_403_FORBIDDEN, "ACCOUNT_SUSPENDED", "Your account has been suspended.")
    return AuthContext(user_id=user_id, access_token=token, profile=profile)


def require_roles(*allowed_roles: str) -> Callable[[AuthContext], AuthContext]:
    """Dependency factory enforcing role membership from profiles.role (BE-03)."""

    def _checker(ctx: AuthContext = Depends(get_current_profile)) -> AuthContext:
        role = ctx.profile.get("role")
        if role not in allowed_roles:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "FORBIDDEN",
                "You do not have permission to perform this action.",
            )
        return ctx

    return _checker
