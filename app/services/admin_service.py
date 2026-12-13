"""Admin & Placement Officer service (M8, BE-05)."""
from __future__ import annotations

from typing import Any

from fastapi import status

from app.core.deps import AuthContext
from app.core.exceptions import AppError
from app.repositories.prediction_repo import PredictionRepository
from app.repositories.profile_repo import ProfileRepository
from app.repositories.skill_repo import SkillRepository


class AdminService:
    def get_summary(
        self, ctx: AuthContext, prediction_repo: PredictionRepository
    ) -> dict[str, Any]:
        role = ctx.profile.get("role")
        if role not in ("admin", "placement_officer"):
            raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Officer or Admin role required.")
        return prediction_repo.get_admin_summary(role)

    def list_users(
        self, ctx: AuthContext, page: int, page_size: int, profile_repo: ProfileRepository
    ) -> tuple[list[dict[str, Any]], int]:
        if ctx.profile.get("role") != "admin":
            raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Admin role required.")
        return profile_repo.list_users(page, page_size)

    def change_user_role(
        self,
        ctx: AuthContext,
        target_user_id: str,
        new_role: str,
        profile_repo: ProfileRepository,
        skill_repo: SkillRepository,
    ) -> dict[str, Any]:
        # BE-05: Re-check Admin role inside the service
        if ctx.profile.get("role") != "admin":
            raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Admin role required.")
        if target_user_id == ctx.user_id:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "VALIDATION_ERROR",
                "You cannot change your own role.",
            )
        updated = profile_repo.update_user_role(target_user_id, new_role)
        if not updated:
            raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Target user not found.")
        skill_repo.write_audit_log(
            actor_id=ctx.user_id,
            action="change_role",
            entity="profiles",
            entity_id=target_user_id,
            details={"new_role": new_role},
        )
        return updated


admin_service = AdminService()
