"""Prediction history, detail, delete, and CSV export endpoints (M7)."""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from supabase import Client

from app.core.deps import AuthContext, get_current_profile, get_user_supabase
from app.repositories.prediction_repo import PredictionRepository
from app.repositories.profile_repo import ProfileRepository
from app.schemas.common import PaginationMeta, ok
from app.services.prediction_service import prediction_service

router = APIRouter(prefix="/predictions", tags=["Predictions"])


@router.get("")
def list_predictions(
    type: Literal["placement", "attrition"] | None = Query(default=None),
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    ctx: AuthContext = Depends(get_current_profile),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    repo = PredictionRepository(sb_user)
    rows, total = repo.list_own_predictions(
        user_id=ctx.user_id,
        page=page,
        page_size=page_size,
        prediction_type=type,
        date_from=date_from,
        date_to=date_to,
    )
    return ok(rows, PaginationMeta(page=page, page_size=page_size, total=total))


@router.get("/export")
def export_predictions_csv(
    ctx: AuthContext = Depends(get_current_profile),
    sb_user: Client = Depends(get_user_supabase),
) -> PlainTextResponse:
    repo = PredictionRepository(sb_user)
    csv_text = prediction_service.export_own_csv(ctx.user_id, repo)
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="talentiq_predictions.csv"'},
    )


@router.get("/{prediction_id}")
def get_prediction(
    prediction_id: UUID,
    ctx: AuthContext = Depends(get_current_profile),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    pred_repo = PredictionRepository(sb_user)
    profile_repo = ProfileRepository(sb_user)
    record = prediction_service.get_prediction_for_caller(
        str(prediction_id), ctx, pred_repo, profile_repo
    )
    return ok(record)


@router.delete("/{prediction_id}")
def delete_prediction(
    prediction_id: UUID,
    ctx: AuthContext = Depends(get_current_profile),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    pred_repo = PredictionRepository(sb_user)
    prediction_service.delete_own_prediction(str(prediction_id), ctx, pred_repo)
    return ok({"deleted": True, "id": str(prediction_id)})
