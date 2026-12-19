"""Idempotent CLI script to seed or promote an initial TalentIQ admin account.

Uses the trusted backend Supabase service-role client (SUPABASE_SERVICE_ROLE_KEY)
and reads the initial password strictly from TALENTIQ_ADMIN_SEED_PASSWORD.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

# Ensure backend root (parent of scripts/) is importable when invoked as a file
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.repositories.profile_repo import ProfileRepository  # noqa: E402
from app.repositories.supabase_client import create_admin_client  # noqa: E402


def _extract_attr(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _find_auth_user_by_email(sb_admin: Any, target_email: str) -> Any | None:
    normalized = target_email.strip().lower()
    page = 1
    per_page = 200

    while True:
        users = sb_admin.auth.admin.list_users(page=page, per_page=per_page) or []
        for user in users:
            user_email = (_extract_attr(user, "email", "") or "").strip().lower()
            if user_email == normalized:
                return user
        if len(users) < per_page:
            return None
        page += 1


def seed_admin_account(
    *,
    email: str,
    password: str,
    full_name: str,
    sync_password: bool = False,
) -> dict[str, Any]:
    clean_email = email.strip().lower()
    clean_name = full_name.strip()
    if not clean_email or "@" not in clean_email:
        raise ValueError("A valid admin email address is required.")
    if not password:
        raise ValueError("TALENTIQ_ADMIN_SEED_PASSWORD must not be empty.")
    if not (2 <= len(clean_name) <= 100):
        raise ValueError("Admin full name must be between 2 and 100 characters.")

    settings = get_settings()
    sb_admin = create_admin_client(settings)

    existing_user = _find_auth_user_by_email(sb_admin, clean_email)
    auth_action = "unchanged"

    if existing_user is None:
        created = sb_admin.auth.admin.create_user(
            {
                "email": clean_email,
                "password": password,
                "email_confirm": True,
                "user_metadata": {"full_name": clean_name},
            }
        )
        auth_user = _extract_attr(created, "user") or created
        user_id = str(_extract_attr(auth_user, "id"))
        auth_action = "created"
    else:
        auth_user = existing_user
        user_id = str(_extract_attr(auth_user, "id"))
        auth_updates: dict[str, Any] = {}

        if not _extract_attr(auth_user, "email_confirmed_at"):
            auth_updates["email_confirm"] = True
        if _extract_attr(auth_user, "banned_until"):
            auth_updates["ban_duration"] = "none"
        if sync_password:
            auth_updates["password"] = password

        if auth_updates:
            updated_auth = sb_admin.auth.admin.update_user_by_id(user_id, auth_updates)
            auth_user = _extract_attr(updated_auth, "user") or auth_user
            auth_action = "updated"

    # The handle_new_user() SQL trigger defaults role to 'student' on insert;
    # enforce role='admin' and account_status='active' via service_role.
    repo = ProfileRepository(sb_admin)
    existing_profile = repo.get_profile(user_id)
    profile_action = "unchanged"

    if existing_profile is None:
        profile_payload = {
            "id": user_id,
            "full_name": clean_name,
            "role": "admin",
            "account_status": "active",
            "consent_save_history": True,
            "consent_share_with_officers": False,
        }
        sb_admin.table("profiles").upsert(profile_payload, on_conflict="id").execute()
        profile_action = "created"
    else:
        updates: dict[str, Any] = {}
        if existing_profile.get("role") != "admin":
            updates["role"] = "admin"
        if existing_profile.get("account_status") != "active":
            updates["account_status"] = "active"
        if not (existing_profile.get("full_name") or "").strip():
            updates["full_name"] = clean_name

        if updates:
            sb_admin.table("profiles").update(updates).eq("id", user_id).execute()
            profile_action = "updated"

    final_profile = repo.get_profile(user_id)
    if not final_profile or final_profile.get("role") != "admin":
        raise RuntimeError("Failed to verify admin role in public.profiles after seeding.")

    return {
        "user_id": user_id,
        "email": clean_email,
        "auth_action": auth_action,
        "profile_action": profile_action,
        "role": final_profile.get("role"),
        "account_status": final_profile.get("account_status"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Idempotently seed or promote the initial TalentIQ admin account."
    )
    parser.add_argument(
        "--email",
        default=os.environ.get("TALENTIQ_ADMIN_SEED_EMAIL", ""),
        help="Admin account email (or set TALENTIQ_ADMIN_SEED_EMAIL).",
    )
    parser.add_argument(
        "--full-name",
        default=os.environ.get("TALENTIQ_ADMIN_SEED_NAME", "TalentIQ Admin"),
        help="Profile display name (2-100 chars, or set TALENTIQ_ADMIN_SEED_NAME).",
    )
    parser.add_argument(
        "--sync-password",
        action="store_true",
        help="If the Auth user already exists, reset its password to TALENTIQ_ADMIN_SEED_PASSWORD.",
    )
    args = parser.parse_args()

    password = os.environ.get("TALENTIQ_ADMIN_SEED_PASSWORD", "")
    if not password:
        print(
            "ERROR: TALENTIQ_ADMIN_SEED_PASSWORD environment variable is required.",
            file=sys.stderr,
        )
        return 1

    if not args.email:
        print(
            "ERROR: Admin email is required via --email or TALENTIQ_ADMIN_SEED_EMAIL.",
            file=sys.stderr,
        )
        return 1

    result = seed_admin_account(
        email=args.email,
        password=password,
        full_name=args.full_name,
        sync_password=args.sync_password,
    )
    print(
        f"Admin seed complete: user_id={result['user_id']} "
        f"email={result['email']} role={result['role']} "
        f"status={result['account_status']} "
        f"(auth={result['auth_action']}, profile={result['profile_action']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
