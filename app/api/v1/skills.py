"""Skills reference endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from supabase import Client

from app.core.deps import AuthContext, get_current_profile, get_user_supabase
from app.repositories.skill_repo import SkillRepository
from app.schemas.common import ok
from app.services.profile_service import profile_service

router = APIRouter(prefix="/skills", tags=["Skills"])


@router.get("")
def list_skills(
    _ctx: AuthContext = Depends(get_current_profile),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    repo = SkillRepository(sb_user)
    return ok(profile_service.list_skills_grouped(repo))
