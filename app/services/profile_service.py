"""Profile, student academic profile, and user skills service (M2)."""
from __future__ import annotations

from typing import Any

from fastapi import status

from app.core.exceptions import AppError
from app.repositories.profile_repo import ProfileRepository
from app.repositories.skill_repo import SkillRepository


class ProfileService:
    def update_me(
        self, user_id: str, updates: dict[str, Any], repo: ProfileRepository
    ) -> dict[str, Any]:
        clean = {k: v for k, v in updates.items() if v is not None}
        if not clean:
            profile = repo.get_profile(user_id)
            if not profile:
                raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Profile not found.")
            return profile
        updated = repo.update_profile(user_id, clean)
        if not updated:
            raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Profile not found.")
        return updated

    def list_skills_grouped(self, skill_repo: SkillRepository) -> dict[str, list[dict[str, Any]]]:
        nodes = skill_repo.list_skill_nodes()
        grouped: dict[str, list[dict[str, Any]]] = {}
        for n in nodes:
            grouped.setdefault(n["category"], []).append(n)
        return grouped

    def replace_my_skills(
        self,
        user_id: str,
        items: list[dict[str, Any]],
        profile_repo: ProfileRepository,
    ) -> list[dict[str, Any]]:
        dedup: dict[str, int] = {}
        for item in items:
            dedup[str(item["skill_id"])] = int(item["proficiency_level"])
        payload = [{"skill_id": sid, "proficiency_level": lvl} for sid, lvl in dedup.items()]
        return profile_repo.replace_user_skills(user_id, payload)


profile_service = ProfileService()
