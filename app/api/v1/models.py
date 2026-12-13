"""Model registry metadata endpoint (F-804, F-805)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from supabase import Client

from app.core.deps import AuthContext, get_current_profile, get_user_supabase
from app.repositories.model_repo import ModelRepository
from app.schemas.common import ok

router = APIRouter(prefix="/models", tags=["Models"])


@router.get("")
def list_models(
    _ctx: AuthContext = Depends(get_current_profile),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    repo = ModelRepository(sb_user)
    return ok(repo.list_active_models())
