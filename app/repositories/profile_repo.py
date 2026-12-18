"""Repository for profiles, student_profiles, and user_skills."""
from __future__ import annotations

from typing import Any

from supabase import Client

from app.repositories.supabase_client import maybe_data


class ProfileRepository:
    def __init__(self, client: Client) -> None:
        self.client = client

    def get_profile(self, user_id: str) -> dict[str, Any] | None:
        res = self.client.table("profiles").select("*").eq("id", user_id).maybe_single().execute()
        return maybe_data(res)

    def update_profile(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        res = self.client.table("profiles").update(payload).eq("id", user_id).execute()
        return res.data[0] if res.data else None

    def get_student_profile(self, user_id: str) -> dict[str, Any] | None:
        res = (
            self.client.table("student_profiles")
            .select("*")
            .eq("user_id", user_id)
            .maybe_single()
            .execute()
        )
        return maybe_data(res)

    def upsert_student_profile(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        row = {"user_id": user_id, **payload}
        res = self.client.table("student_profiles").upsert(row, on_conflict="user_id").execute()
        return res.data[0]

    def get_user_skills(self, user_id: str) -> list[dict[str, Any]]:
        res = (
            self.client.table("user_skills")
            .select("id, skill_id, proficiency_level, created_at, skill_nodes(id, slug, skill_name, category, effort_weeks, is_entry)")
            .eq("user_id", user_id)
            .execute()
        )
        return res.data or []

    def replace_user_skills(self, user_id: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        self.client.table("user_skills").delete().eq("user_id", user_id).execute()
        if items:
            rows = [{"user_id": user_id, **item} for item in items]
            self.client.table("user_skills").insert(rows).execute()
        return self.get_user_skills(user_id)

    def list_users(self, page: int, page_size: int) -> tuple[list[dict[str, Any]], int]:
        start = (page - 1) * page_size
        end = start + page_size - 1
        res = (
            self.client.table("profiles")
            .select("id, full_name, role, created_at", count="exact")
            .order("created_at", desc=True)
            .range(start, end)
            .execute()
        )
        return (res.data or []), (res.count or 0)

    def update_user_role(self, target_user_id: str, new_role: str) -> dict[str, Any] | None:
        res = (
            self.client.table("profiles")
            .update({"role": new_role})
            .eq("id", target_user_id)
            .execute()
        )
        return res.data[0] if res.data else None
