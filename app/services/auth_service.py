"""Authentication service wrapping Supabase Auth + profiles table."""
from __future__ import annotations

from typing import Any

from fastapi import status
from supabase import Client

from app.core.exceptions import AppError
from app.repositories.profile_repo import ProfileRepository


def _extract_attr(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


class AuthService:
    def register(
        self,
        email: str,
        password: str,
        full_name: str,
        role: str,
        sb_anon: Client,
        sb_admin: Client,
    ) -> dict[str, Any]:
        try:
            res = sb_anon.auth.sign_up(
                {
                    "email": email,
                    "password": password,
                    "options": {"data": {"full_name": full_name, "role": role}},
                }
            )
        except Exception as exc:
            msg = str(exc)
            lowered = msg.lower()
            if "already registered" in lowered or "already exists" in lowered or "duplicate" in lowered:
                raise AppError(
                    status.HTTP_409_CONFLICT,
                    "EMAIL_EXISTS",
                    "An account with this email already exists.",
                ) from exc
            raise AppError(
                status.HTTP_400_BAD_REQUEST,
                "AUTH_ERROR",
                f"Registration failed: {msg}",
            ) from exc

        user = _extract_attr(res, "user")
        session = _extract_attr(res, "session")
        user_id = _extract_attr(user, "id")
        if not user_id:
            raise AppError(status.HTTP_400_BAD_REQUEST, "AUTH_ERROR", "Unable to create user account.")

        user_id_str = str(user_id)
        profile_payload = {
            "id": user_id_str,
            "full_name": full_name,
            "role": role,
            "consent_save_history": True,
            "consent_share_with_officers": False,
        }
        sb_admin.table("profiles").upsert(profile_payload, on_conflict="id").execute()
        profile = ProfileRepository(sb_admin).get_profile(user_id_str) or profile_payload

        access_token = _extract_attr(session, "access_token")
        refresh_token = _extract_attr(session, "refresh_token")
        expires_in = _extract_attr(session, "expires_in")

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer" if access_token else None,
            "expires_in": expires_in,
            "email_confirmation_required": access_token is None,
            "user": {
                "id": user_id_str,
                "email": _extract_attr(user, "email", email),
                **profile,
            },
        }

    def login(
        self,
        email: str,
        password: str,
        sb_anon: Client,
        sb_admin: Client,
    ) -> dict[str, Any]:
        try:
            res = sb_anon.auth.sign_in_with_password({"email": email, "password": password})
        except Exception as exc:
            msg = str(exc).lower()
            if "email not confirmed" in msg:
                raise AppError(
                    status.HTTP_403_FORBIDDEN,
                    "EMAIL_NOT_CONFIRMED",
                    "Please verify your email address before signing in.",
                ) from exc
            raise AppError(
                status.HTTP_401_UNAUTHORIZED,
                "INVALID_CREDENTIALS",
                "Invalid email or password.",
            ) from exc

        user = _extract_attr(res, "user")
        session = _extract_attr(res, "session")
        user_id = _extract_attr(user, "id")
        access_token = _extract_attr(session, "access_token")
        if not user_id or not access_token:
            raise AppError(
                status.HTTP_401_UNAUTHORIZED,
                "INVALID_CREDENTIALS",
                "Invalid email or password.",
            )

        user_id_str = str(user_id)
        repo = ProfileRepository(sb_admin)
        profile = repo.get_profile(user_id_str)
        if not profile:
            meta = _extract_attr(user, "user_metadata", {}) or {}
            profile = {
                "id": user_id_str,
                "full_name": meta.get("full_name") or email.split("@")[0],
                "role": meta.get("role") or "student",
                "consent_save_history": True,
                "consent_share_with_officers": False,
            }
            sb_admin.table("profiles").upsert(profile, on_conflict="id").execute()

        return {
            "access_token": access_token,
            "refresh_token": _extract_attr(session, "refresh_token"),
            "token_type": "bearer",
            "expires_in": _extract_attr(session, "expires_in"),
            "user": {
                "id": user_id_str,
                "email": _extract_attr(user, "email", email),
                **profile,
            },
        }

    def refresh(self, refresh_token: str, sb_anon: Client) -> dict[str, Any]:
        try:
            res = sb_anon.auth.refresh_session(refresh_token)
        except Exception as exc:
            raise AppError(
                status.HTTP_401_UNAUTHORIZED,
                "INVALID_REFRESH_TOKEN",
                "Refresh token is invalid or expired.",
            ) from exc

        session = _extract_attr(res, "session")
        access_token = _extract_attr(session, "access_token")
        if not access_token:
            raise AppError(
                status.HTTP_401_UNAUTHORIZED,
                "INVALID_REFRESH_TOKEN",
                "Unable to refresh session.",
            )
        return {
            "access_token": access_token,
            "refresh_token": _extract_attr(session, "refresh_token"),
            "token_type": "bearer",
            "expires_in": _extract_attr(session, "expires_in"),
        }

    def logout(self, sb_user: Client) -> dict[str, bool]:
        try:
            sb_user.auth.sign_out()
        except Exception:
            # Best-effort sign-out; client should discard tokens regardless.
            pass
        return {"logged_out": True}

    def forgot_password(
        self,
        email: str,
        redirect_to: str | None,
        sb_anon: Client,
    ) -> dict[str, str]:
        try:
            options = {"redirect_to": redirect_to} if redirect_to else {}
            sb_anon.auth.reset_password_for_email(email, options)
        except Exception:
            # Do not reveal whether the email exists.
            pass
        return {"message": "If an account with that email exists, a password reset link has been sent."}

    def change_password(
        self,
        user_id: str,
        new_password: str,
        sb_admin: Client,
    ) -> dict[str, bool]:
        try:
            sb_admin.auth.admin.update_user_by_id(user_id, {"password": new_password})
        except Exception as exc:
            raise AppError(
                status.HTTP_400_BAD_REQUEST,
                "PASSWORD_UPDATE_FAILED",
                f"Could not update password: {exc}",
            ) from exc
        return {"password_updated": True}


auth_service = AuthService()
