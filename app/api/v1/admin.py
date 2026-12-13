"""Admin and Placement Officer endpoints (M8)."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from supabase import Client

from app.core.deps import AuthContext, get_admin_supabase, get_user_supabase, require_roles
from app.core.exceptions import AppError
from app.repositories.prediction_repo import PredictionRepository
from app.repositories.profile_repo import ProfileRepository
from app.repositories.skill_repo import SkillRepository
from app.schemas.admin import (
    CareerRoleCreate,
    CareerRoleUpdate,
    RoleUpdateRequest,
    SkillEdgeCreate,
    SkillNodeCreate,
    SkillNodeUpdate,
)
from app.schemas.common import PaginationMeta, ok
from app.services.admin_service import admin_service

router = APIRouter(prefix="/admin", tags=["Admin & Officer"])


@router.get("/summary")
def get_summary(
    ctx: AuthContext = Depends(require_roles("placement_officer", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    repo = PredictionRepository(sb_admin)
    return ok(admin_service.get_summary(ctx, repo))


@router.get("/students")
def list_consented_students(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    _ctx: AuthContext = Depends(require_roles("placement_officer")),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    repo = PredictionRepository(sb_user)
    rows, total = repo.list_consented_student_placements(page, page_size)
    return ok(rows, PaginationMeta(page=page, page_size=page_size, total=total))


@router.get("/users")
def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    ctx: AuthContext = Depends(require_roles("admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    repo = ProfileRepository(sb_admin)
    rows, total = admin_service.list_users(ctx, page, page_size, repo)
    return ok(rows, PaginationMeta(page=page, page_size=page_size, total=total))


@router.patch("/users/{user_id}/role")
def update_user_role(
    user_id: UUID,
    body: RoleUpdateRequest,
    ctx: AuthContext = Depends(require_roles("admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    profile_repo = ProfileRepository(sb_admin)
    skill_repo = SkillRepository(sb_admin)
    updated = admin_service.change_user_role(
        ctx, str(user_id), body.role, profile_repo, skill_repo
    )
    return ok(updated)


@router.post("/skills")
def create_skill(
    body: SkillNodeCreate,
    ctx: AuthContext = Depends(require_roles("placement_officer", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    repo = SkillRepository(sb_admin)
    created = repo.create_skill_node(body.model_dump())
    repo.write_audit_log(ctx.user_id, "create_skill", "skill_nodes", created["id"])
    return ok(created)


@router.patch("/skills/{skill_id}")
def update_skill(
    skill_id: UUID,
    body: SkillNodeUpdate,
    ctx: AuthContext = Depends(require_roles("placement_officer", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    repo = SkillRepository(sb_admin)
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    updated = repo.update_skill_node(str(skill_id), updates)
    if not updated:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Skill node not found.")
    repo.write_audit_log(ctx.user_id, "update_skill", "skill_nodes", str(skill_id))
    return ok(updated)


@router.delete("/skills/{skill_id}")
def delete_skill(
    skill_id: UUID,
    ctx: AuthContext = Depends(require_roles("placement_officer", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    repo = SkillRepository(sb_admin)
    if not repo.delete_skill_node(str(skill_id)):
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Skill node not found.")
    repo.write_audit_log(ctx.user_id, "delete_skill", "skill_nodes", str(skill_id))
    return ok({"deleted": True, "id": str(skill_id)})


@router.post("/skill-edges")
def create_skill_edge(
    body: SkillEdgeCreate,
    ctx: AuthContext = Depends(require_roles("placement_officer", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    repo = SkillRepository(sb_admin)
    try:
        created = repo.create_skill_edge(str(body.from_skill_id), str(body.to_skill_id))
    except Exception as exc:
        if "cycle" in str(exc).lower():
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "VALIDATION_ERROR",
                "Adding this edge would create a cycle in the skill graph.",
            ) from exc
        raise
    repo.write_audit_log(ctx.user_id, "create_skill_edge", "skill_edges", created["id"])
    return ok(created)


@router.delete("/skill-edges/{edge_id}")
def delete_skill_edge(
    edge_id: UUID,
    ctx: AuthContext = Depends(require_roles("placement_officer", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    repo = SkillRepository(sb_admin)
    if not repo.delete_skill_edge(str(edge_id)):
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Skill edge not found.")
    repo.write_audit_log(ctx.user_id, "delete_skill_edge", "skill_edges", str(edge_id))
    return ok({"deleted": True, "id": str(edge_id)})


@router.post("/roles")
def create_career_role(
    body: CareerRoleCreate,
    ctx: AuthContext = Depends(require_roles("placement_officer", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    repo = SkillRepository(sb_admin)
    role_data = body.model_dump(exclude={"required_skill_ids"})
    role_data["goal_skill_id"] = str(role_data["goal_skill_id"])
    req_ids = [str(sid) for sid in body.required_skill_ids]
    created = repo.create_career_role(role_data, req_ids)
    repo.write_audit_log(ctx.user_id, "create_role", "career_roles", created["id"])
    return ok(created)


@router.patch("/roles/{role_id}")
def update_career_role(
    role_id: UUID,
    body: CareerRoleUpdate,
    ctx: AuthContext = Depends(require_roles("placement_officer", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    repo = SkillRepository(sb_admin)
    role_data = {
        k: (str(v) if k == "goal_skill_id" else v)
        for k, v in body.model_dump(exclude={"required_skill_ids"}).items()
        if v is not None
    }
    req_ids = [str(sid) for sid in body.required_skill_ids] if body.required_skill_ids is not None else None
    updated = repo.update_career_role(str(role_id), role_data, req_ids)
    if not updated:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Career role not found.")
    repo.write_audit_log(ctx.user_id, "update_role", "career_roles", str(role_id))
    return ok(updated)


@router.delete("/roles/{role_id}")
def delete_career_role(
    role_id: UUID,
    ctx: AuthContext = Depends(require_roles("placement_officer", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    repo = SkillRepository(sb_admin)
    if not repo.delete_career_role(str(role_id)):
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Career role not found.")
    repo.write_audit_log(ctx.user_id, "delete_role", "career_roles", str(role_id))
    return ok({"deleted": True, "id": str(role_id)})
