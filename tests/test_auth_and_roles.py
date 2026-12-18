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


def test_es256_jwks_token_succeeds_even_when_jwt_secret_is_set(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    import jwt
    from cryptography.hazmat.primitives.asymmetric import ec
    from app.core.config import Settings
    from app.core.exceptions import AppError
    from app.core import security

    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key()
    es256_token = jwt.encode(
        {
            "sub": "student-es256",
            "aud": "authenticated",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        },
        private_key,
        algorithm="ES256",
        headers={"kid": "test-es256-kid"},
    )

    class StubJWKClient:
        def get_signing_key_from_jwt(self, _token):
            return SimpleNamespace(key=public_key)

    monkeypatch.setattr(security, "_get_jwks_client", lambda _url: StubJWKClient())

    settings = Settings(
        SUPABASE_URL="https://example.supabase.co",
        SUPABASE_JWKS_URL="https://example.supabase.co/auth/v1/.well-known/jwks.json",
        SUPABASE_JWT_SECRET="legacy-hs256-secret-should-not-block-es256",
    )

    claims = security.decode_supabase_jwt(es256_token, settings)
    assert claims["sub"] == "student-es256"

    # Unsupported algorithm must fail with 401
    none_token = jwt.encode({"sub": "student-es256", "aud": "authenticated"}, key=None, algorithm="none")
    try:
        security.decode_supabase_jwt(none_token, settings)
        assert False, "Expected AppError for unsupported alg"
    except AppError as exc:
        assert exc.status_code == 401


def test_empty_maybe_single_endpoints_and_cors(client):
    student_h = {
        "Authorization": f"Bearer {make_token('student-1')}",
        "Origin": "http://localhost:5173",
    }

    sp_res = client.get("/api/v1/me/student-profile", headers=student_h)
    assert sp_res.status_code == 200
    assert sp_res.json() == {"success": True, "data": None, "meta": None}
    assert sp_res.headers.get("access-control-allow-origin") == "http://localhost:5173"

    ver_res = client.get("/api/v1/university/verify-request/me", headers=student_h)
    assert ver_res.status_code == 200
    assert ver_res.json() == {"success": True, "data": None, "meta": None}
    assert ver_res.headers.get("access-control-allow-origin") == "http://localhost:5173"

    # Unauthenticated request from Vite origin still includes CORS headers
    unauth_res = client.get("/api/v1/me", headers={"Origin": "http://localhost:5173"})
    assert unauth_res.status_code == 401
    assert unauth_res.headers.get("access-control-allow-origin") == "http://localhost:5173"
