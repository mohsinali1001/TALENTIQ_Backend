"""ML service tests: golden rows, probability sum, out-of-range warnings, and 503 on missing model."""
from __future__ import annotations

import json
from pathlib import Path

from app.ml.model_registry import model_registry
from tests.conftest import make_token
from tests.test_validation import VALID_PLACEMENT


ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "app" / "ml" / "artifacts"


def test_golden_rows_placement_and_attrition(client):
    p_meta = json.loads((ARTIFACTS_DIR / "placement_v1.meta.json").read_text(encoding="utf-8"))
    s_headers = {"Authorization": f"Bearer {make_token('student-1')}"}
    for row in p_meta["golden_rows"]:
        res = client.post("/api/v1/placement/predict", json=row["input"], headers=s_headers)
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["predicted_label"] == row["expected_label"]
        assert abs(sum(data["probabilities"].values()) - 1.0) < 1e-3

    a_meta = json.loads((ARTIFACTS_DIR / "attrition_v1.meta.json").read_text(encoding="utf-8"))
    hr_headers = {"Authorization": f"Bearer {make_token('hr-1')}"}
    for row in a_meta["golden_rows"]:
        res = client.post("/api/v1/attrition/predict", json=row["input"], headers=hr_headers)
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["predicted_label"] == row["expected_label"]
        assert abs(sum(data["probabilities"].values()) - 1.0) < 1e-3


def test_out_of_training_range_warning(client):
    headers = {"Authorization": f"Bearer {make_token('student-1')}"}
    # cgpa=5.0 is valid (0..10) but outside training range (6.5..9.1)
    res = client.post("/api/v1/placement/predict", json={**VALID_PLACEMENT, "cgpa": 5.0}, headers=headers)
    assert res.status_code == 200
    warnings = res.json()["data"]["warnings"]
    assert any(w["field"] == "cgpa" for w in warnings)


def test_missing_model_returns_503(client):
    saved_model = model_registry._models.pop("placement", None)
    try:
        headers = {"Authorization": f"Bearer {make_token('student-1')}"}
        res = client.post("/api/v1/placement/predict", json=VALID_PLACEMENT, headers=headers)
        assert res.status_code == 503
        assert res.json()["error"]["code"] == "MODEL_UNAVAILABLE"
    finally:
        if saved_model is not None:
            model_registry._models["placement"] = saved_model
