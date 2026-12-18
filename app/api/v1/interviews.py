"""AI Mock Interview Simulator endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from supabase import Client

from app.core.deps import AuthContext, get_admin_supabase, require_roles
from app.core.exceptions import AppError
from app.repositories.supabase_client import maybe_data
from app.schemas.common import ok
from app.schemas.interview import StartInterviewRequest, SubmitAnswerRequest
from app.services.interview_service import interview_service

router = APIRouter(prefix="/interviews", tags=["Mock Interviews"])


@router.post("/start", status_code=status.HTTP_201_CREATED)
def start_interview(
    body: StartInterviewRequest,
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    session = interview_service.start_session(
        user_id=ctx.user_id,
        target_role=body.target_role,
        skills=body.skills,
        num_questions=body.num_questions,
        sb_admin=sb_admin,
    )
    return ok(session)


@router.post("/{session_id}/answer")
def submit_interview_answer(
    session_id: str,
    body: SubmitAnswerRequest,
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    result = interview_service.submit_answer(
        session_id=session_id,
        user_id=ctx.user_id,
        question_id=body.question_id,
        answer_text=body.answer_text,
        sb_admin=sb_admin,
    )
    return ok(result)


@router.get("/history/me")
def my_interview_history(
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    res = (
        sb_admin.table("interview_sessions")
        .select("*")
        .eq("user_id", ctx.user_id)
        .order("created_at", desc=True)
        .execute()
    )
    return ok(res.data or [])


@router.get("/{session_id}")
def get_interview_detail(
    session_id: str,
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    res = (
        sb_admin.table("interview_sessions")
        .select("*")
        .eq("id", session_id)
        .eq("user_id", ctx.user_id)
        .maybe_single()
        .execute()
    )
    session = maybe_data(res)
    if not session:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Interview session not found.")
    answers = (
        sb_admin.table("interview_answers")
        .select("*")
        .eq("session_id", session_id)
        .order("question_id")
        .execute()
    ).data or []
    return ok({"session": session, "answers": answers})
