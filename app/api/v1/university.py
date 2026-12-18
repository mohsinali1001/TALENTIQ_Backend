"""University & Student Academic Verification endpoints."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from supabase import Client

from app.core.deps import AuthContext, get_admin_supabase, require_roles
from app.core.exceptions import AppError
from app.repositories.supabase_client import maybe_data
from app.schemas.common import ok

router = APIRouter(prefix="/university", tags=["University & Verification"])


class VerificationSubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    university_name: str = Field(min_length=2, max_length=150)
    degree: str = Field(min_length=2, max_length=120)
    student_id_number: str = Field(min_length=2, max_length=60)
    batch_year: int = Field(ge=2010, le=2035)
    cgpa: float = Field(ge=0.0, le=10.0)


class VerificationReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    remarks: str | None = Field(default=None, max_length=500)


@router.post("/verify-request", status_code=status.HTTP_201_CREATED)
def submit_verification(
    body: VerificationSubmitRequest,
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    existing = maybe_data(
        sb_admin.table("student_verifications")
        .select("*")
        .eq("student_id", ctx.user_id)
        .maybe_single()
        .execute()
    )
    if existing and existing.get("status") == "approved":
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_VERIFIED", "Your academic profile is already verified.")

    row = {
        "student_id": ctx.user_id,
        "university_name": body.university_name,
        "degree": body.degree,
        "student_id_number": body.student_id_number,
        "batch_year": body.batch_year,
        "cgpa": body.cgpa,
        "status": "pending",
        "remarks": None,
    }
    res = sb_admin.table("student_verifications").upsert(row, on_conflict="student_id").execute()
    return ok(res.data[0] if res.data else row)


@router.get("/verify-request/me")
def get_my_verification(
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    res = (
        sb_admin.table("student_verifications")
        .select("*")
        .eq("student_id", ctx.user_id)
        .maybe_single()
        .execute()
    )
    return ok(maybe_data(res))


@router.get("/verifications")
def list_verifications(
    status_filter: str | None = Query(default=None, alias="status"),
    _ctx: AuthContext = Depends(require_roles("placement_officer", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    rows = (
        sb_admin.table("student_verifications")
        .select("*")
        .order("created_at", desc=True)
        .execute()
    ).data or []
    if status_filter:
        rows = [r for r in rows if r.get("status") == status_filter]
    return ok(rows)


@router.post("/verifications/{student_id}/review")
def review_verification(
    student_id: str,
    body: VerificationReviewRequest,
    ctx: AuthContext = Depends(require_roles("placement_officer", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    existing = maybe_data(
        sb_admin.table("student_verifications")
        .select("*")
        .eq("student_id", student_id)
        .maybe_single()
        .execute()
    )
    if not existing:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Verification request not found.")

    updates = {
        "status": body.decision,
        "remarks": body.remarks,
        "reviewed_by": ctx.user_id,
    }
    res = (
        sb_admin.table("student_verifications")
        .update(updates)
        .eq("student_id", student_id)
        .execute()
    )

    try:
        sb_admin.table("notifications").insert(
            {
                "user_id": student_id,
                "title": f"University Verification {body.decision.title()}",
                "message": body.remarks or f"Your verification request was {body.decision}.",
                "category": "verification",
                "is_read": False,
            }
        ).execute()
    except Exception:
        pass

    return ok(res.data[0] if res.data else {**existing, **updates})
