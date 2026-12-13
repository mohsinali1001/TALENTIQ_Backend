"""Persistence (consent on/off) and uniform API envelope tests."""
from __future__ import annotations

from tests.conftest import make_token
from tests.test_validation import VALID_PLACEMENT


def test_consent_controls_persistence(client, fake_db):
    # student-2 has consent_save_history=False
    s2_h = {"Authorization": f"Bearer {make_token('student-2')}"}
    res_no = client.post("/api/v1/placement/predict", json=VALID_PLACEMENT, headers=s2_h)
    assert res_no.status_code == 200
    assert res_no.json()["data"]["saved"] is False
    assert res_no.json()["data"]["prediction_id"] is None
    assert len(fake_db["predictions"]) == 0

    # student-1 has consent_save_history=True
    s1_h = {"Authorization": f"Bearer {make_token('student-1')}"}
    res_yes = client.post("/api/v1/placement/predict", json=VALID_PLACEMENT, headers=s1_h)
    assert res_yes.status_code == 200
    assert res_yes.json()["data"]["saved"] is True
    assert res_yes.json()["data"]["prediction_id"] is not None
    assert len(fake_db["predictions"]) == 1


def test_envelope_shapes(client):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    h_json = health.json()
    assert set(h_json.keys()) == {"success", "data", "meta"}
    assert h_json["success"] is True

    unauth = client.get("/api/v1/me")
    assert unauth.status_code == 401
    u_json = unauth.json()
    assert set(u_json.keys()) == {"success", "error"}
    assert u_json["success"] is False
    assert set(u_json["error"].keys()) == {"code", "message", "details"}
