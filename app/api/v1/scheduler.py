"""CSP Interview Scheduler endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from supabase import Client

from app.algorithms.csp.scheduler import (
    CandidateInput,
    InterviewerInput,
    RoomInput,
    solve_interview_schedule,
)
from app.core.deps import AuthContext, get_admin_supabase, require_roles
from app.schemas.common import ok
from app.schemas.scheduler import ScheduleSaveRequest, ScheduleSolveRequest

router = APIRouter(prefix="/scheduler", tags=["Interview Scheduler (CSP)"])


@router.post("/solve")
def solve_schedule(
    body: ScheduleSolveRequest,
    _ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
) -> dict:
    cands = [
        CandidateInput(
            candidate_id=c.candidate_id,
            candidate_name=c.candidate_name,
            rank=c.rank,
            available_slots=tuple(c.available_slots),
            rounds=tuple(c.rounds),
        )
        for c in body.candidates
    ]
    intrs = [
        InterviewerInput(
            interviewer_id=i.interviewer_id,
            name=i.name,
            qualified_rounds=tuple(i.qualified_rounds),
            available_slots=tuple(i.available_slots),
        )
        for i in body.interviewers
    ]
    rms = [
        RoomInput(
            room_id=r.room_id,
            name=r.name,
            available_slots=tuple(r.available_slots),
        )
        for r in body.rooms
    ]
    result = solve_interview_schedule(cands, intrs, rms, body.slot_order)
    return ok(result)


@router.post("/schedules", status_code=status.HTTP_201_CREATED)
def save_schedule(
    body: ScheduleSaveRequest,
    ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    row = {
        "created_by": ctx.user_id,
        "title": body.title,
        "job_id": body.job_id,
        "assignments": body.assignments,
    }
    res = sb_admin.table("interview_schedules").insert(row).execute()
    return ok(res.data[0] if res.data else row)


@router.get("/schedules")
def list_schedules(
    ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    res = (
        sb_admin.table("interview_schedules")
        .select("*")
        .eq("created_by", ctx.user_id)
        .order("created_at", desc=True)
        .execute()
    )
    return ok(res.data or [])
