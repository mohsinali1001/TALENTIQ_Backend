"""Career roles and skill-path search endpoints (M4)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from supabase import Client

from app.core.config import Settings, get_settings
from app.core.deps import AuthContext, get_user_supabase, require_roles
from app.repositories.profile_repo import ProfileRepository
from app.repositories.skill_repo import SkillRepository
from app.schemas.career import CareerPathCompareRequest, CareerPathSearchRequest
from app.schemas.common import ok
from app.services.career_service import career_service

router = APIRouter(prefix="/career-path", tags=["Career Path"])


@router.get("/roles")
def list_roles(
    _ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    repo = SkillRepository(sb_user)
    return ok(career_service.list_roles_with_requirements(repo))


@router.post("/search")
def search_career_path(
    body: CareerPathSearchRequest,
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_user: Client = Depends(get_user_supabase),
    settings: Settings = Depends(get_settings),
) -> dict:
    skill_repo = SkillRepository(sb_user)
    profile_repo = ProfileRepository(sb_user)
    result = career_service.search_learning_path(
        role_slug=body.role_slug,
        algorithm=body.algorithm,
        user_id=ctx.user_id,
        known_min_level=settings.KNOWN_SKILL_MIN_LEVEL,
        skill_repo=skill_repo,
        profile_repo=profile_repo,
    )
    return ok(result)


@router.post("/compare")
def compare_career_path_algorithms(
    body: CareerPathCompareRequest,
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_user: Client = Depends(get_user_supabase),
    settings: Settings = Depends(get_settings),
) -> dict:
    skill_repo = SkillRepository(sb_user)
    profile_repo = ProfileRepository(sb_user)
    comparisons = {}
    for algo in ("bfs", "ucs", "astar", "greedy"):
        comparisons[algo] = career_service.search_learning_path(
            role_slug=body.role_slug,
            algorithm=algo,
            user_id=ctx.user_id,
            known_min_level=settings.KNOWN_SKILL_MIN_LEVEL,
            skill_repo=skill_repo,
            profile_repo=profile_repo,
        )
    return ok({"role_slug": body.role_slug, "algorithms": comparisons})
