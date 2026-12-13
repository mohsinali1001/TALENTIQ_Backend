"""Authorization & RBAC tests (BE-01..BE-05)."""
from __future__ import annotations

from tests.conftest import make_token
from tests.test_validation import VALID_ATTRITION, VALID_PLACEMENT


def test_auth_missing_and_expired_token(client):
    assert client.get("/api/v1/me").status_code == 401
    expired = {"Authorization": f"Bearer {make_token('student-1', expired=True)}"}
    res = client.get("/api/v1/me", headers=expired)
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHENTICATED"


def test_role_restrictions(client):
    student_h = {"Authorization": f"Bearer {make_token('student-1')}"}
    officer_h = {"Authorization": f"Bearer {make_token('officer-1')}"}
    hr_h = {"Authorization": f"Bearer {make_token('hr-1')}"}

    # Student cannot call attrition or admin summary
    assert client.post("/api/v1/attrition/predict", json=VALID_ATTRITION, headers=student_h).status_code == 403
    assert client.get("/api/v1/admin/summary", headers=student_h).status_code == 403

    # Officer cannot call attrition
    assert client.post("/api/v1/attrition/predict", json=VALID_ATTRITION, headers=officer_h).status_code == 403

    # HR cannot call placement
    assert client.post("/api/v1/placement/predict", json=VALID_PLACEMENT, headers=hr_h).status_code == 403


def test_record_ownership_and_officer_consented_access(client):
    s1_h = {"Authorization": f"Bearer {make_token('student-1')}"}
    s2_h = {"Authorization": f"Bearer {make_token('student-2')}"}
    officer_h = {"Authorization": f"Bearer {make_token('officer-1')}"}

    # Student 1 creates a placement prediction (consent_share_with_officers=True)
    res = client.post("/api/v1/placement/predict", json=VALID_PLACEMENT, headers=s1_h)
    pred_id = res.json()["data"]["prediction_id"]

    # Student 2 cannot read Student 1's prediction
    assert client.get(f"/api/v1/predictions/{pred_id}", headers=s2_h).status_code == 404

    # Officer CAN read Student 1's consented placement prediction
    assert client.get(f"/api/v1/predictions/{pred_id}", headers=officer_h).status_code == 200
