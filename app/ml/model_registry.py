"""Singleton model registry loading .joblib pipelines and metadata at startup (ML-01, ML-02)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import sklearn

from app.core.logging import get_logger

logger = get_logger("talentiq.model_registry")


@dataclass
class LoadedModel:
    model_key: str
    pipeline: Any
    meta: dict[str, Any]
    registry_id: str | None = None


class ModelRegistry:
    def __init__(self) -> None:
        self._models: dict[str, LoadedModel] = {}
        self._errors: dict[str, str] = {}

    def load_all(self, model_dir: str) -> None:
        base = Path(model_dir)
        specs = {
            "placement": ("placement_v1.joblib", "placement_v1.meta.json"),
            "attrition": ("attrition_v1.joblib", "attrition_v1.meta.json"),
        }
        for key, (artifact_file, meta_file) in specs.items():
            try:
                artifact_path = base / artifact_file
                meta_path = base / meta_file
                if not artifact_path.exists() or not meta_path.exists():
                    raise FileNotFoundError(f"Missing artifact or metadata in {base}")
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                expected_sklearn = meta.get("sklearn_version")
                if expected_sklearn and expected_sklearn != sklearn.__version__:
                    logger.warning(
                        "scikit-learn version mismatch for %s: trained=%s, runtime=%s",
                        key,
                        expected_sklearn,
                        sklearn.__version__,
                    )
                pipeline = joblib.load(artifact_path)
                self._models[key] = LoadedModel(model_key=key, pipeline=pipeline, meta=meta)
                self._errors.pop(key, None)
                logger.info("Loaded model %s (%s v%s)", key, meta.get("algorithm"), meta.get("version"))
            except Exception as exc:
                self._models.pop(key, None)
                self._errors[key] = str(exc)
                logger.error("Failed to load model %s: %s", key, exc)

    def get(self, model_key: str) -> LoadedModel | None:
        return self._models.get(model_key)

    def is_loaded(self, model_key: str) -> bool:
        return model_key in self._models

    def status_summary(self) -> dict[str, bool]:
        return {
            "placement": self.is_loaded("placement"),
            "attrition": self.is_loaded("attrition"),
        }

    def all_loaded(self) -> bool:
        return self.is_loaded("placement") and self.is_loaded("attrition")


model_registry = ModelRegistry()
