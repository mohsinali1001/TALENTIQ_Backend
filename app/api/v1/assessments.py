"""Technical Skill Assessment Quizzes & Verified Skill Badges."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from supabase import Client

from app.core.deps import AuthContext, get_admin_supabase, require_roles
from app.core.exceptions import AppError
from app.schemas.common import ok

router = APIRouter(prefix="/assessments", tags=["Skill Assessments"])

QUIZ_BANK: dict[str, list[dict[str, Any]]] = {
    "python": [
        {
            "id": 1,
            "question": "Which data structure provides O(1) average lookup time in Python?",
            "options": ["list", "dict", "tuple", "deque"],
            "answer_index": 1,
        },
        {
            "id": 2,
            "question": "What does the `@functools.lru_cache` decorator do?",
            "options": ["Compresses files", "Memoizes function results", "Runs async tasks", "Validates types"],
            "answer_index": 1,
        },
        {
            "id": 3,
            "question": "Which keyword creates a generator function in Python?",
            "options": ["return", "async", "yield", "lambda"],
            "answer_index": 2,
        },
    ],
    "fastapi": [
        {
            "id": 1,
            "question": "Which library does FastAPI use for request/response validation?",
            "options": ["Marshmallow", "Pydantic", "Cerberus", "WTForms"],
            "answer_index": 1,
        },
        {
            "id": 2,
            "question": "What is `Depends(...)` used for in FastAPI?",
            "options": ["Database migrations", "Dependency injection", "Static file serving", "ORM modeling"],
            "answer_index": 1,
        },
        {
            "id": 3,
            "question": "Which HTTP status code indicates request validation failure in FastAPI?",
            "options": ["400", "401", "422", "500"],
            "answer_index": 2,
        },
    ],
    "sql": [
        {
            "id": 1,
            "question": "Which SQL clause filters grouped rows after aggregation?",
            "options": ["WHERE", "HAVING", "ORDER BY", "DISTINCT"],
            "answer_index": 1,
        },
        {
            "id": 2,
            "question": "What does an INNER JOIN return?",
            "options": ["All left rows", "Only matching rows in both tables", "Cartesian product", "Only unmatched rows"],
            "answer_index": 1,
        },
        {
            "id": 3,
            "question": "Which PostgreSQL feature enforces row-level access per user?",
            "options": ["Triggers", "Views", "Row Level Security (RLS)", "Materialized Views"],
            "answer_index": 2,
        },
    ],
    "machine-learning": [
        {
            "id": 1,
            "question": "Which metric is best for imbalanced binary classification?",
            "options": ["Accuracy only", "F1-Score / PR-AUC", "MSE", "R-squared"],
            "answer_index": 1,
        },
        {
            "id": 2,
            "question": "What does TF-IDF measure?",
            "options": ["Image resolution", "Term importance across documents", "Gradient norm", "Tree depth"],
            "answer_index": 1,
        },
        {
            "id": 3,
            "question": "Which technique helps prevent overfitting in linear models?",
            "options": ["L2 Regularization", "Removing validation split", "Increasing learning rate to 10", "Duplicating rows"],
            "answer_index": 0,
        },
    ],
}


class StartQuizRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic: str = Field(min_length=2, max_length=60)


class SubmitQuizRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic: str = Field(min_length=2, max_length=60)
    answers: dict[int, int] = Field(min_length=1)


@router.get("/topics")
def list_quiz_topics() -> dict:
    return ok([{"topic": k, "question_count": len(v)} for k, v in QUIZ_BANK.items()])


@router.post("/start")
def start_quiz(
    body: StartQuizRequest,
    _ctx: AuthContext = Depends(require_roles("student", "admin")),
) -> dict:
    topic = body.topic.strip().lower()
    questions = QUIZ_BANK.get(topic)
    if not questions:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", f"Quiz topic '{topic}' not found.")
    sanitized = [{"id": q["id"], "question": q["question"], "options": q["options"]} for q in questions]
    return ok({"topic": topic, "questions": sanitized})


@router.post("/submit")
def submit_quiz(
    body: SubmitQuizRequest,
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    topic = body.topic.strip().lower()
    questions = QUIZ_BANK.get(topic)
    if not questions:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", f"Quiz topic '{topic}' not found.")

    correct = sum(1 for q in questions if body.answers.get(q["id"]) == q["answer_index"])
    score_pct = round((correct / len(questions)) * 100.0, 1)
    passed = score_pct >= 66.7

    row = {
        "user_id": ctx.user_id,
        "topic": topic,
        "score_pct": score_pct,
        "correct_count": correct,
        "total_questions": len(questions),
        "passed": passed,
    }
    res = sb_admin.table("skill_assessments").insert(row).execute()
    return ok(res.data[0] if res.data else row)


@router.get("/my-badges")
def my_verified_badges(
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    rows = (
        sb_admin.table("skill_assessments")
        .select("*")
        .eq("user_id", ctx.user_id)
        .order("created_at", desc=True)
        .execute()
    ).data or []
    badges = sorted({r["topic"] for r in rows if r.get("passed")})
    return ok({"badges": badges, "attempts": rows})
