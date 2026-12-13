"""Employee attrition prediction and schema endpoints (M5, DD-07)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from supabase import Client

from app.core.config import Settings, get_settings
from app.core.deps import AuthContext, get_current_profile, get_user_supabase
from app.core.exceptions import AppError
from app.repositories.model_repo import ModelRepository
from app.repositories.prediction_repo import PredictionRepository
from app.schemas.common import ok
from app.schemas.prediction import AttritionPredictRequest
from app.services.ml_service import ml_service

router = APIRouter(prefix="/attrition", tags=["Attrition"])


def _check_attrition_access(
    ctx: AuthContext = Depends(get_current_profile),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    if settings.ATTRITION_OPEN_TO_ALL:
        return ctx
    if ctx.profile.get("role") not in ("hr_demo", "admin"):
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "FORBIDDEN",
            "Attrition endpoints are restricted to HR Demo and Admin roles.",
        )
    return ctx


@router.get("/schema")
def get_attrition_schema(_ctx: AuthContext = Depends(_check_attrition_access)) -> dict:
    return ok(ml_service.get_schema("attrition"))


@router.post("/predict")
def predict_attrition(
    body: AttritionPredictRequest,
    ctx: AuthContext = Depends(_check_attrition_access),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    pred_repo = PredictionRepository(sb_user)
    model_repo = ModelRepository(sb_user)
    result = ml_service.predict("attrition", body.model_dump(), ctx, pred_repo, model_repo)
    return ok(result)
