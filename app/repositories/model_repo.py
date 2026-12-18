"""Repository for model_registry."""
from __future__ import annotations

from typing import Any

from supabase import Client

from app.repositories.supabase_client import maybe_data


class ModelRepository:
    def __init__(self, client: Client) -> None:
        self.client = client

    def list_active_models(self) -> list[dict[str, Any]]:
        res = (
            self.client.table("model_registry")
            .select(
                "id, model_key, version, algorithm, sklearn_version, trained_at, dataset_name, dataset_rows, feature_schema, metrics, comparison, limitations, is_active"
            )
            .eq("is_active", True)
            .order("model_key")
            .execute()
        )
        return res.data or []

    def get_active_model(self, model_key: str) -> dict[str, Any] | None:
        res = (
            self.client.table("model_registry")
            .select("id, model_key, version")
            .eq("model_key", model_key)
            .eq("is_active", True)
            .maybe_single()
            .execute()
        )
        return maybe_data(res)
