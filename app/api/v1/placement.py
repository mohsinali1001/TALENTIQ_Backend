"""Placement prediction and schema endpoints (M3)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from supabase import Client

from app.core.deps import AuthContext, get_user_supabase, require_roles
from app.repositories.model_repo import ModelRepository
from app.repositories.prediction_repo import PredictionRepository
from app.schemas.common import ok
from app.schemas.prediction import PlacementPredictRequest
from app.services.ml_service import ml_service

router = APIRouter(prefix="/placement", tags=["Placement"])


@router.get("/schema")
def get_placement_schema(
    _ctx: AuthContext = Depends(require_roles("student", "placement_officer", "admin")),
) -> dict:
    return ok(ml_service.get_schema("placement"))


@router.post("/predict")
def predict_placement(
    body: PlacementPredictRequest,
    ctx: AuthContext = Depends(require_roles("student", "placement_officer", "admin")),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    pred_repo = PredictionRepository(sb_user)
    model_repo = ModelRepository(sb_user)
    result = ml_service.predict("placement", body.model_dump(), ctx, pred_repo, model_repo)
    return ok(result)
