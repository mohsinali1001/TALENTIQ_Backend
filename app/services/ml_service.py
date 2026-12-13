"""ML prediction service: DataFrame assembly, warnings, top factors, and consent-aware saving."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from fastapi import status

from app.core.deps import AuthContext
from app.core.exceptions import AppError
from app.ml.model_registry import LoadedModel, model_registry
from app.repositories.model_repo import ModelRepository
from app.repositories.prediction_repo import PredictionRepository

DISCLAIMERS = {
    "placement": (
        "This placement prediction is a statistical estimate based on historical data "
        "and is not a guarantee of employment."
    ),
    "attrition": (
        "This attrition prediction is a statistical estimate for demonstration purposes only "
        "and must not be used as a basis for employment decisions."
    ),
}

POSITIVE_LABELS = {
    "placement": "Placed",
    "attrition": "Yes",
}


class MLService:
    def get_schema(self, model_key: str) -> dict[str, Any]:
        loaded = model_registry.get(model_key)
        if loaded is None:
            raise AppError(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "MODEL_UNAVAILABLE",
                f"The {model_key} model is currently unavailable.",
            )
        return {
            "model_key": model_key,
            "version": loaded.meta["version"],
            "algorithm": loaded.meta["algorithm"],
            "fields": loaded.meta["feature_schema"]["fields"],
        }

    def _compute_warnings(
        self, payload: dict[str, Any], loaded: LoadedModel
    ) -> list[dict[str, Any]]:
        warnings: list[dict[str, Any]] = []
        for field_meta in loaded.meta["feature_schema"]["fields"]:
            if "trained_range" not in field_meta:
                continue
            api_field = field_meta["api_field"]
            val = payload.get(api_field)
            if val is None:
                continue
            low, high = field_meta["trained_range"]
            if val < low or val > high:
                warnings.append(
                    {
                        "field": api_field,
                        "value": val,
                        "trained_range": [low, high],
                    }
                )
        return warnings

    def _compute_top_factors(
        self,
        loaded: LoadedModel,
        df_row: pd.DataFrame,
        positive_label: str,
    ) -> list[dict[str, Any]] | None:
        pipeline = loaded.pipeline
        clf = pipeline.named_steps.get("classifier")
        preprocessor = pipeline.named_steps.get("preprocessor")
        if clf is None or preprocessor is None:
            return None

        # Logistic Regression: coefficient * transformed_value aggregated by original feature
        if hasattr(clf, "coef_") and hasattr(clf, "classes_"):
            classes = list(clf.classes_)
            pos_idx = classes.index(positive_label)
            # In binary LogisticRegression, coef_[0] corresponds to classes_[1]
            coef = clf.coef_[0] if pos_idx == 1 else -clf.coef_[0]
            transformed = preprocessor.transform(df_row)[0]
            feature_names = preprocessor.get_feature_names_out()

            api_by_dataset = {
                v: k for k, v in loaded.meta["feature_schema"]["api_to_dataset"].items()
            }
            contributions: dict[str, float] = {}
            for fname, val, weight in zip(feature_names, transformed, coef):
                contrib = float(val * weight)
                raw_name = fname.split("__", 1)[-1]
                matched_api = None
                for ds_col, api_col in api_by_dataset.items():
                    if raw_name == ds_col or raw_name.startswith(f"{ds_col}_"):
                        matched_api = api_col
                        break
                key = matched_api or raw_name
                contributions[key] = contributions.get(key, 0.0) + contrib

            positives = sorted(
                [(k, v) for k, v in contributions.items() if v > 0],
                key=lambda x: x[1],
                reverse=True,
            )[:3]
            negatives = sorted(
                [(k, v) for k, v in contributions.items() if v < 0],
                key=lambda x: x[1],
            )[:3]
            combined = positives + negatives
            return [
                {
                    "feature": feat,
                    "direction": "positive" if w > 0 else "negative",
                    "weight": round(float(w), 4),
                }
                for feat, w in combined
            ]

        # Decision Tree: features along the decision path
        if hasattr(clf, "decision_path"):
            transformed = preprocessor.transform(df_row)
            feature_names = preprocessor.get_feature_names_out()
            node_indicator = clf.decision_path(transformed)
            feature_indices = clf.tree_.feature
            seen: list[str] = []
            for node_id in node_indicator.indices:
                feat_idx = feature_indices[node_id]
                if feat_idx >= 0:
                    raw_name = feature_names[feat_idx].split("__", 1)[-1]
                    if raw_name not in seen:
                        seen.append(raw_name)
            return [
                {"feature": feat, "direction": "decision_path", "weight": 0.0}
                for feat in seen[:5]
            ]

        return None

    def predict(
        self,
        model_key: str,
        payload: dict[str, Any],
        ctx: AuthContext,
        prediction_repo: PredictionRepository,
        model_repo: ModelRepository,
    ) -> dict[str, Any]:
        loaded = model_registry.get(model_key)
        if loaded is None:
            raise AppError(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "MODEL_UNAVAILABLE",
                f"The {model_key} model is currently unavailable.",
            )

        schema = loaded.meta["feature_schema"]
        api_to_dataset: dict[str, str] = schema["api_to_dataset"]
        column_order: list[str] = schema["column_order"]

        row_data = {ds_col: payload[api_col] for api_col, ds_col in api_to_dataset.items()}
        df_row = pd.DataFrame([row_data], columns=column_order)

        predicted_label = str(loaded.pipeline.predict(df_row)[0])
        positive_label = POSITIVE_LABELS[model_key]

        probabilities: dict[str, float] | None = None
        positive_probability: float | None = None
        if hasattr(loaded.pipeline, "predict_proba"):
            probs = loaded.pipeline.predict_proba(df_row)[0]
            classes = [str(c) for c in loaded.pipeline.classes_]
            probabilities = {cls: round(float(p), 4) for cls, p in zip(classes, probs)}
            if positive_label in probabilities:
                positive_probability = probabilities[positive_label]

        warnings = self._compute_warnings(payload, loaded)
        top_factors = self._compute_top_factors(loaded, df_row, positive_label)

        saved = False
        prediction_id: str | None = None
        consent_save = bool(ctx.profile.get("consent_save_history", True))

        if consent_save:
            active_row = model_repo.get_active_model(model_key)
            if not active_row:
                raise AppError(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "DB_UNAVAILABLE",
                    f"Active model_registry entry for '{model_key}' not found in database.",
                )
            inserted = prediction_repo.insert_prediction(
                {
                    "user_id": ctx.user_id,
                    "prediction_type": model_key,
                    "input_snapshot": payload,
                    "predicted_label": predicted_label,
                    "positive_probability": positive_probability,
                    "probabilities": probabilities,
                    "top_factors": top_factors,
                    "warnings": warnings,
                    "model_id": active_row["id"],
                    "model_version": loaded.meta["version"],
                }
            )
            saved = True
            prediction_id = inserted["id"]

        return {
            "prediction_type": model_key,
            "predicted_label": predicted_label,
            "positive_probability": positive_probability,
            "probabilities": probabilities,
            "warnings": warnings,
            "top_factors": top_factors,
            "model_version": loaded.meta["version"],
            "algorithm": loaded.meta["algorithm"],
            "disclaimer": DISCLAIMERS[model_key],
            "saved": saved,
            "prediction_id": prediction_id,
        }


ml_service = MLService()
