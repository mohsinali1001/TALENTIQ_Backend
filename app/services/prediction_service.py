"""Prediction history, authorization checks, and CSV export service (M7, BE-04)."""
from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import status

from app.core.deps import AuthContext
from app.core.exceptions import AppError
from app.repositories.prediction_repo import PredictionRepository
from app.repositories.profile_repo import ProfileRepository


class PredictionService:
    def get_prediction_for_caller(
        self,
        prediction_id: str,
        ctx: AuthContext,
        prediction_repo: PredictionRepository,
        profile_repo: ProfileRepository,
    ) -> dict[str, Any]:
        record = prediction_repo.get_prediction(prediction_id)
        if not record:
            raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Prediction not found.")

        if record["user_id"] == ctx.user_id:
            return record

        if ctx.profile.get("role") == "placement_officer" and record.get("prediction_type") == "placement":
            owner = profile_repo.get_profile(record["user_id"])
            if owner and owner.get("consent_share_with_officers"):
                return record

        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Prediction not found.")

    def delete_own_prediction(
        self,
        prediction_id: str,
        ctx: AuthContext,
        prediction_repo: PredictionRepository,
    ) -> None:
        record = prediction_repo.get_prediction(prediction_id)
        if not record:
            raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Prediction not found.")
        if record["user_id"] != ctx.user_id:
            raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "You can only delete your own predictions.")
        prediction_repo.delete_own_prediction(prediction_id, ctx.user_id)

    def export_own_csv(
        self,
        user_id: str,
        prediction_repo: PredictionRepository,
    ) -> str:
        rows, _ = prediction_repo.list_own_predictions(user_id=user_id, page=1, page_size=500)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["id", "prediction_type", "predicted_label", "positive_probability", "model_version", "created_at"])
        for r in rows:
            writer.writerow([
                r.get("id"),
                r.get("prediction_type"),
                r.get("predicted_label"),
                r.get("positive_probability"),
                r.get("model_version"),
                r.get("created_at"),
            ])
        return buf.getvalue()


prediction_service = PredictionService()
