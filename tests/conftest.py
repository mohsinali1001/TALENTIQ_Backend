"""Pytest fixtures and in-memory Supabase stub for TalentIQ backend tests."""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient

# Configure test env BEFORE importing app
TEST_JWT_SECRET = "test-super-secret-jwt-key-32-chars-min"
os.environ["SUPABASE_URL"] = "https://test-project.supabase.co"
os.environ["SUPABASE_ANON_KEY"] = "test-anon-key"
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test-service-role-key"
os.environ["SUPABASE_JWT_SECRET"] = TEST_JWT_SECRET
os.environ["ENVIRONMENT"] = "dev"

from app.core.deps import get_admin_supabase, get_anon_supabase, get_user_supabase  # noqa: E402
from app.main import create_app  # noqa: E402


class FakeResponse:
    def __init__(self, data: Any, count: int | None = None) -> None:
        self.data = data
        self.count = count


class FakeQuery:
    def __init__(self, db: dict[str, list[dict[str, Any]]], table: str) -> None:
        self.db = db
        self.table_name = table
        self._filters: list[tuple[str, str, Any]] = []
        self._op = "select"
        self._payload: Any = None
        self._maybe_single = False
        self._range: tuple[int, int] | None = None
        self._count_mode: str | None = None

    def select(self, _cols: str = "*", count: str | None = None) -> "FakeQuery":
        self._op = "select"
        self._count_mode = count
        return self

    def insert(self, payload: Any) -> "FakeQuery":
        self._op = "insert"
        self._payload = payload
        return self

    def update(self, payload: dict[str, Any]) -> "FakeQuery":
        self._op = "update"
        self._payload = payload
        return self

    def upsert(self, payload: dict[str, Any], on_conflict: str = "id") -> "FakeQuery":
        self._op = "upsert"
        self._payload = (payload, on_conflict)
        return self

    def delete(self) -> "FakeQuery":
        self._op = "delete"
        return self

    def eq(self, col: str, val: Any) -> "FakeQuery":
        self._filters.append(("eq", col, val))
        return self

    def gte(self, col: str, val: Any) -> "FakeQuery":
        self._filters.append(("gte", col, val))
        return self

    def lte(self, col: str, val: Any) -> "FakeQuery":
        self._filters.append(("lte", col, val))
        return self

    def order(self, _col: str, desc: bool = False) -> "FakeQuery":
        return self

    def limit(self, n: int) -> "FakeQuery":
        self._range = (0, n - 1)
        return self

    def range(self, start: int, end: int) -> "FakeQuery":
        self._range = (start, end)
        return self

    def maybe_single(self) -> "FakeQuery":
        self._maybe_single = True
        return self

    def _matches(self, row: dict[str, Any]) -> bool:
        for op, col, val in self._filters:
            if "." in col:
                continue
            if op == "eq" and row.get(col) != val:
                return False
        return True

    def execute(self) -> FakeResponse:
        rows = self.db.setdefault(self.table_name, [])
        if self._op == "select":
            matched = [dict(r) for r in rows if self._matches(r)]
            total = len(matched)
            if self._range is not None:
                s, e = self._range
                matched = matched[s : e + 1]
            if self._maybe_single:
                return FakeResponse(matched[0]) if matched else None
            return FakeResponse(matched, count=total if self._count_mode else None)

        if self._op == "insert":
            items = self._payload if isinstance(self._payload, list) else [self._payload]
            inserted = []
            for item in items:
                new_row = dict(item)
                new_row.setdefault("id", str(uuid.uuid4()))
                new_row.setdefault("created_at", datetime.now(timezone.utc).isoformat())
                rows.append(new_row)
                inserted.append(dict(new_row))
            return FakeResponse(inserted)

        if self._op == "update":
            updated = []
            for r in rows:
                if self._matches(r):
                    r.update(self._payload)
                    updated.append(dict(r))
            return FakeResponse(updated)

        if self._op == "upsert":
            payload, conflict_col = self._payload
            for r in rows:
                if r.get(conflict_col) == payload.get(conflict_col):
                    r.update(payload)
                    return FakeResponse([dict(r)])
            new_row = dict(payload)
            new_row.setdefault("id", f"{self.table_name}-{len(rows) + 1}")
            rows.append(new_row)
            return FakeResponse([dict(new_row)])

        if self._op == "delete":
            kept, deleted = [], []
            for r in rows:
                if self._matches(r):
                    deleted.append(dict(r))
                else:
                    kept.append(r)
            self.db[self.table_name] = kept
            return FakeResponse(deleted)

        return FakeResponse([])


class FakeAuthAdmin:
    def __init__(self, users: dict[str, dict[str, Any]]) -> None:
        self._users = users

    def update_user_by_id(self, user_id: str, attrs: dict[str, Any]) -> dict[str, Any]:
        for u in self._users.values():
            if u["id"] == user_id:
                u.update(attrs)
                return u
        raise ValueError("User not found")


class FakeAuth:
    def __init__(self, db: dict[str, list[dict[str, Any]]]) -> None:
        self._db = db
        self._users: dict[str, dict[str, Any]] = {}
        self.admin = FakeAuthAdmin(self._users)

    def sign_up(self, payload: dict[str, Any]) -> dict[str, Any]:
        email = payload["email"]
        if email in self._users:
            raise ValueError("User already registered")
        uid = str(uuid.uuid4())
        meta = payload.get("options", {}).get("data", {})
        self._users[email] = {"id": uid, "email": email, "password": payload["password"], "user_metadata": meta}
        token = make_token(uid)
        return {
            "user": {"id": uid, "email": email, "user_metadata": meta},
            "session": {"access_token": token, "refresh_token": f"ref-{uid}", "expires_in": 3600},
        }

    def sign_in_with_password(self, payload: dict[str, Any]) -> dict[str, Any]:
        email = payload["email"]
        u = self._users.get(email)
        if not u or u["password"] != payload["password"]:
            raise ValueError("Invalid login credentials")
        token = make_token(u["id"])
        return {
            "user": {"id": u["id"], "email": email, "user_metadata": u.get("user_metadata", {})},
            "session": {"access_token": token, "refresh_token": f"ref-{u['id']}", "expires_in": 3600},
        }

    def refresh_session(self, refresh_token: str) -> dict[str, Any]:
        if not refresh_token.startswith("ref-"):
            raise ValueError("Invalid refresh token")
        uid = refresh_token.removeprefix("ref-")
        return {"session": {"access_token": make_token(uid), "refresh_token": refresh_token, "expires_in": 3600}}

    def sign_out(self) -> None:
        return None

    def reset_password_for_email(self, _email: str, _options: dict[str, Any] | None = None) -> None:
        return None


class FakeSupabaseClient:
    def __init__(self, db: dict[str, list[dict[str, Any]]]) -> None:
        self.db = db
        self.auth = FakeAuth(db)

    def table(self, name: str) -> FakeQuery:
        return FakeQuery(self.db, name)

    def rpc(self, fn_name: str, params: dict[str, Any] | None = None) -> FakeQuery:
        class _RpcExec:
            def __init__(self, data: Any) -> None:
                self._data = data

            def execute(self) -> FakeResponse:
                return FakeResponse(self._data)

        if fn_name == "admin_prediction_summary":
            return _RpcExec(
                {
                    "total_predictions": len(self.db.get("predictions", [])),
                    "counts_by_type": {"placement": len(self.db.get("predictions", []))},
                    "placement_outcome_split": {"Placed": 0, "NotPlaced": 0},
                    "placement_averages": {"cgpa": None, "internships": None, "projects": None},
                    "predictions_last_30_days": [],
                    "users_by_role": None,
                }
            )
        return _RpcExec({})


def make_token(user_id: str, expired: bool = False) -> str:
    now = datetime.now(timezone.utc)
    exp = now - timedelta(minutes=5) if expired else now + timedelta(hours=1)
    return jwt.encode(
        {"sub": user_id, "aud": "authenticated", "exp": exp},
        TEST_JWT_SECRET,
        algorithm="HS256",
    )


@pytest.fixture()
def fake_db() -> dict[str, list[dict[str, Any]]]:
    return {
        "profiles": [
            {
                "id": "student-1",
                "full_name": "Student One",
                "role": "student",
                "consent_save_history": True,
                "consent_share_with_officers": True,
            },
            {
                "id": "student-2",
                "full_name": "Student Two",
                "role": "student",
                "consent_save_history": False,
                "consent_share_with_officers": False,
            },
            {
                "id": "officer-1",
                "full_name": "Officer One",
                "role": "placement_officer",
                "consent_save_history": True,
                "consent_share_with_officers": False,
            },
            {
                "id": "hr-1",
                "full_name": "HR One",
                "role": "hr_demo",
                "consent_save_history": True,
                "consent_share_with_officers": False,
            },
            {
                "id": "admin-1",
                "full_name": "Admin One",
                "role": "admin",
                "consent_save_history": True,
                "consent_share_with_officers": False,
            },
        ],
        "model_registry": [
            {"id": "mod-place-1", "model_key": "placement", "version": "1.0.0", "is_active": True},
            {"id": "mod-attr-1", "model_key": "attrition", "version": "1.0.0", "is_active": True},
        ],
        "predictions": [],
        "student_profiles": [],
        "user_skills": [],
        "skill_nodes": [],
        "skill_edges": [],
        "career_roles": [],
        "role_required_skills": [],
        "audit_log": [],
        "jobs": [],
        "job_applications": [],
        "saved_jobs": [],
        "interview_sessions": [],
        "interview_answers": [],
        "interview_schedules": [],
        "notifications": [],
        "student_verifications": [],
        "conversations": [],
        "messages": [],
        "companies": [],
        "skill_assessments": [],
        "coach_messages": [],
    }


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    from app.core.rate_limit import rate_limiter

    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture()
def client(fake_db: dict[str, list[dict[str, Any]]]) -> TestClient:
    app = create_app()
    fake_client = FakeSupabaseClient(fake_db)
    app.dependency_overrides[get_user_supabase] = lambda: fake_client
    app.dependency_overrides[get_admin_supabase] = lambda: fake_client
    app.dependency_overrides[get_anon_supabase] = lambda: fake_client
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
