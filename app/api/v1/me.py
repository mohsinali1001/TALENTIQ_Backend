"""Current user profile, academic profile, and skills endpoints (M2)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from supabase import Client

from app.core.deps import AuthContext, get_current_profile, get_user_supabase, require_roles
from app.repositories.profile_repo import ProfileRepository
from app.schemas.common import ok
from app.schemas.profile import ProfileUpdate, StudentProfileUpsert, UserSkillsReplace
from app.services.profile_service import profile_service

router = APIRouter(prefix="/me", tags=["Profile"])


@router.get("")
def get_me(ctx: AuthContext = Depends(get_current_profile)) -> dict:
    return ok(ctx.profile)


@router.patch("")
def update_me(
    body: ProfileUpdate,
    ctx: AuthContext = Depends(get_current_profile),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    repo = ProfileRepository(sb_user)
    updated = profile_service.update_me(ctx.user_id, body.model_dump(), repo)
    return ok(updated)


@router.get("/student-profile")
def get_student_profile(
    ctx: AuthContext = Depends(require_roles("student")),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    repo = ProfileRepository(sb_user)
    return ok(repo.get_student_profile(ctx.user_id))


@router.put("/student-profile")
def upsert_student_profile(
    body: StudentProfileUpsert,
    ctx: AuthContext = Depends(require_roles("student")),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    repo = ProfileRepository(sb_user)
    saved = repo.upsert_student_profile(ctx.user_id, body.model_dump())
    return ok(saved)


@router.get("/skills")
def get_my_skills(
    ctx: AuthContext = Depends(require_roles("student")),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    repo = ProfileRepository(sb_user)
    return ok(repo.get_user_skills(ctx.user_id))


@router.put("/skills")
def replace_my_skills(
    body: UserSkillsReplace,
    ctx: AuthContext = Depends(require_roles("student")),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    repo = ProfileRepository(sb_user)
    items = [item.model_dump() for item in body.skills]
    updated = profile_service.replace_my_skills(ctx.user_id, items, repo)
    return ok(updated)
