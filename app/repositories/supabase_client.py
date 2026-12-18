"""Supabase client factories (caller-scoped for RLS + service-role for admin tasks) (DB-23)."""
from __future__ import annotations

from typing import Any

from fastapi import status
from supabase import Client, ClientOptions, create_client

from app.core.config import Settings
from app.core.exceptions import AppError


def maybe_data(res: Any) -> Any:
    """Safely unwrap response data when postgrest maybe_single() returns None for zero rows."""
    return res.data if res is not None else None


def create_anon_client(settings: Settings) -> Client:
    if not settings.SUPABASE_URL or not settings.SUPABASE_ANON_KEY:
        raise AppError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "DB_UNAVAILABLE",
            "Supabase connection is not configured.",
        )
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)


def create_user_client(settings: Settings, access_token: str) -> Client:
    if not settings.SUPABASE_URL or not settings.SUPABASE_ANON_KEY:
        raise AppError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "DB_UNAVAILABLE",
            "Supabase connection is not configured.",
        )
    options = ClientOptions(headers={"Authorization": f"Bearer {access_token}"})
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY, options=options)


def create_admin_client(settings: Settings) -> Client:
    if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
        raise AppError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "DB_UNAVAILABLE",
            "Supabase service role is not configured.",
        )
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
