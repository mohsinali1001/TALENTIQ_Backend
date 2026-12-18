"""Repository for predictions and aggregate admin summaries."""
from __future__ import annotations

from typing import Any

from supabase import Client

from app.repositories.supabase_client import maybe_data


class PredictionRepository:
    def __init__(self, client: Client) -> None:
        self.client = client

    def insert_prediction(self, payload: dict[str, Any]) -> dict[str, Any]:
        res = self.client.table("predictions").insert(payload).execute()
        return res.data[0]

    def list_own_predictions(
        self,
        user_id: str,
        page: int,
        page_size: int,
        prediction_type: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        query = (
            self.client.table("predictions")
            .select("*", count="exact")
            .eq("user_id", user_id)
        )
        if prediction_type:
            query = query.eq("prediction_type", prediction_type)
        if date_from:
            query = query.gte("created_at", date_from)
        if date_to:
            query = query.lte("created_at", date_to)

        start = (page - 1) * page_size
        end = start + page_size - 1
        res = query.order("created_at", desc=True).range(start, end).execute()
        return (res.data or []), (res.count or 0)

    def get_prediction(self, prediction_id: str) -> dict[str, Any] | None:
        res = (
            self.client.table("predictions")
            .select("*")
            .eq("id", prediction_id)
            .maybe_single()
            .execute()
        )
        return maybe_data(res)

    def delete_own_prediction(self, prediction_id: str, user_id: str) -> bool:
        res = (
            self.client.table("predictions")
            .delete()
            .eq("id", prediction_id)
            .eq("user_id", user_id)
            .execute()
        )
        return bool(res.data)

    def list_consented_student_placements(
        self, page: int, page_size: int
    ) -> tuple[list[dict[str, Any]], int]:
        start = (page - 1) * page_size
        end = start + page_size - 1
        res = (
            self.client.table("predictions")
            .select(
                "id, user_id, prediction_type, input_snapshot, predicted_label, positive_probability, model_version, created_at, profiles!inner(full_name, consent_share_with_officers)",
                count="exact",
            )
            .eq("prediction_type", "placement")
            .eq("profiles.consent_share_with_officers", True)
            .order("created_at", desc=True)
            .range(start, end)
            .execute()
        )
        return (res.data or []), (res.count or 0)

    def get_admin_summary(self, caller_role: str) -> dict[str, Any]:
        res = self.client.rpc("admin_prediction_summary", {"p_caller_role": caller_role}).execute()
        return res.data or {}
