"""Job Board & ATS Application Pipeline endpoints."""
from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from supabase import Client

from app.core.deps import AuthContext, get_admin_supabase, require_roles
from app.core.exceptions import AppError
from app.repositories.supabase_client import maybe_data
from app.schemas.common import ok
from app.schemas.jobs import (
    ApplicationStatusUpdateRequest,
    JobApplyRequest,
    JobCreateRequest,
    JobUpdateRequest,
)
from app.services.resume_service import score_candidates_batch, score_resume_against_job

router = APIRouter(prefix="/jobs", tags=["Jobs & ATS"])


class JobDescriptionDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=150)
    company_name: str = Field(min_length=2, max_length=120)
    required_skills: list[str] = Field(min_length=1)
    experience_level: str = Field(default="Junior / Mid-Level", max_length=60)
    remote_type: str = Field(default="Hybrid", max_length=40)


@router.post("/ai-description")
def generate_job_description(
    body: JobDescriptionDraftRequest,
    _ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
) -> dict:
    skills_str = ", ".join(body.required_skills)
    draft = (
        f"## About {body.company_name}\n"
        f"{body.company_name} is looking for a motivated **{body.title}** ({body.experience_level}, {body.remote_type}) "
        f"to join our engineering & product team.\n\n"
        f"## Key Responsibilities\n"
        f"- Design, build, and maintain scalable solutions using {skills_str}.\n"
        f"- Collaborate with cross-functional teams to deliver high-quality features.\n"
        f"- Write clean, well-tested, and maintainable code following best practices.\n\n"
        f"## Required Qualifications\n"
        f"- Hands-on proficiency in: {skills_str}.\n"
        f"- Strong problem-solving skills and attention to detail.\n"
        f"- Clear communication and ability to work in an agile environment.\n"
    )
    return ok({"title": body.title, "company_name": body.company_name, "description": draft})


def _notify(sb_admin: Client, user_id: str, title: str, message: str, category: str = "ats") -> None:
    try:
        sb_admin.table("notifications").insert(
            {
                "user_id": user_id,
                "title": title,
                "message": message,
                "category": category,
                "is_read": False,
            }
        ).execute()
    except Exception:
        pass


@router.post("", status_code=status.HTTP_201_CREATED)
def create_job(
    body: JobCreateRequest,
    ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    row = {
        "recruiter_id": ctx.user_id,
        "title": body.title,
        "company_name": body.company_name,
        "description": body.description,
        "required_skills": [s.strip().lower() for s in body.required_skills if s.strip()],
        "location": body.location,
        "job_type": body.job_type,
        "remote_type": body.remote_type,
        "min_salary": body.min_salary,
        "max_salary": body.max_salary,
        "status": "active",
    }
    res = sb_admin.table("jobs").insert(row).execute()
    return ok(res.data[0] if res.data else row)


@router.get("")
def list_jobs(
    q: str | None = Query(default=None, max_length=100),
    job_type: str | None = Query(default=None),
    remote_type: str | None = Query(default=None),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    rows = (
        sb_admin.table("jobs")
        .select("*")
        .eq("status", "active")
        .order("created_at", desc=True)
        .execute()
    ).data or []

    filtered = []
    q_lower = q.strip().lower() if q else None
    for job in rows:
        if job_type and job.get("job_type") != job_type:
            continue
        if remote_type and job.get("remote_type") != remote_type:
            continue
        if q_lower:
            hay = f"{job.get('title', '')} {job.get('company_name', '')} {job.get('description', '')}".lower()
            if q_lower not in hay:
                continue
        filtered.append(job)
    return ok(filtered)


@router.get("/applications/me")
def my_applications(
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    res = (
        sb_admin.table("job_applications")
        .select("*")
        .eq("student_id", ctx.user_id)
        .order("created_at", desc=True)
        .execute()
    )
    return ok(res.data or [])


@router.get("/saved/me")
def my_saved_jobs(
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    res = (
        sb_admin.table("saved_jobs")
        .select("*, jobs(*)")
        .eq("student_id", ctx.user_id)
        .execute()
    )
    return ok(res.data or [])


@router.get("/{job_id}")
def get_job(
    job_id: str,
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    job = maybe_data(sb_admin.table("jobs").select("*").eq("id", job_id).maybe_single().execute())
    if not job:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Job not found.")
    return ok(job)


@router.patch("/{job_id}")
def update_job(
    job_id: str,
    body: JobUpdateRequest,
    ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    existing = maybe_data(sb_admin.table("jobs").select("*").eq("id", job_id).maybe_single().execute())
    if not existing:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Job not found.")
    if ctx.profile.get("role") != "admin" and existing.get("recruiter_id") != ctx.user_id:
        raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "You can only edit your own jobs.")

    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        return ok(existing)
    res = sb_admin.table("jobs").update(updates).eq("id", job_id).execute()
    return ok(res.data[0] if res.data else existing)


@router.post("/{job_id}/save")
def save_job(
    job_id: str,
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    res = sb_admin.table("saved_jobs").upsert(
        {"student_id": ctx.user_id, "job_id": job_id},
        on_conflict="student_id,job_id",
    ).execute()
    return ok(res.data[0] if res.data else {"saved": True, "job_id": job_id})


@router.delete("/{job_id}/save")
def unsave_job(
    job_id: str,
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    sb_admin.table("saved_jobs").delete().eq("student_id", ctx.user_id).eq("job_id", job_id).execute()
    return ok({"saved": False, "job_id": job_id})


@router.post("/{job_id}/apply", status_code=status.HTTP_201_CREATED)
def apply_to_job(
    job_id: str,
    body: JobApplyRequest,
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    job = maybe_data(sb_admin.table("jobs").select("*").eq("id", job_id).maybe_single().execute())
    if not job:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Job not found.")
    if job.get("status") != "active":
        raise AppError(status.HTTP_400_BAD_REQUEST, "JOB_CLOSED", "This job is no longer accepting applications.")

    existing = maybe_data(
        sb_admin.table("job_applications")
        .select("id")
        .eq("job_id", job_id)
        .eq("student_id", ctx.user_id)
        .maybe_single()
        .execute()
    )
    if existing:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_APPLIED", "You have already applied to this job.")

    score_data = score_resume_against_job(
        resume_text=body.resume_text,
        job_title=job["title"],
        job_description=job["description"],
        required_skills=job.get("required_skills") or [],
    )
    app_row = {
        "job_id": job_id,
        "student_id": ctx.user_id,
        "cover_letter": body.cover_letter,
        "resume_text": body.resume_text,
        "status": "applied",
        "ai_score": score_data["overall_score"],
        "ai_tier": score_data["tier"],
        "score_breakdown": score_data["breakdown"],
        "matched_skills": score_data["matched_skills"],
        "missing_skills": score_data["missing_skills"],
    }
    res = sb_admin.table("job_applications").insert(app_row).execute()

    if job.get("recruiter_id"):
        _notify(
            sb_admin,
            job["recruiter_id"],
            "New Job Application",
            f"A candidate applied to {job['title']} (AI Match: {score_data['overall_score']}%).",
            "application",
        )
    return ok(res.data[0] if res.data else app_row)


@router.get("/{job_id}/applications")
def list_job_applications(
    job_id: str,
    ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    job = maybe_data(sb_admin.table("jobs").select("*").eq("id", job_id).maybe_single().execute())
    if not job:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Job not found.")
    if ctx.profile.get("role") != "admin" and job.get("recruiter_id") != ctx.user_id:
        raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "You can only view applications for your own jobs.")

    apps = (
        sb_admin.table("job_applications")
        .select("*")
        .eq("job_id", job_id)
        .order("ai_score", desc=True)
        .execute()
    ).data or []
    apps.sort(key=lambda a: float(a.get("ai_score") or 0), reverse=True)
    return ok(apps)


@router.patch("/applications/{application_id}/status")
def update_application_status(
    application_id: str,
    body: ApplicationStatusUpdateRequest,
    ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    app_row = maybe_data(sb_admin.table("job_applications").select("*").eq("id", application_id).maybe_single().execute())
    if not app_row:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Application not found.")

    job = maybe_data(sb_admin.table("jobs").select("*").eq("id", app_row["job_id"]).maybe_single().execute())
    if ctx.profile.get("role") != "admin" and (not job or job.get("recruiter_id") != ctx.user_id):
        raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "You cannot update applications for this job.")

    updates: dict = {"status": body.status}
    if body.recruiter_notes is not None:
        updates["recruiter_notes"] = body.recruiter_notes

    res = sb_admin.table("job_applications").update(updates).eq("id", application_id).execute()
    _notify(
        sb_admin,
        app_row["student_id"],
        "Application Status Updated",
        f"Your application for {job['title'] if job else 'a job'} is now '{body.status}'.",
        "status_change",
    )
    return ok(res.data[0] if res.data else {**app_row, **updates})


class CompareCandidatesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_ids: list[str] = Field(min_length=2, max_length=5)


class BulkApplicationStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_ids: list[str] = Field(min_length=1, max_length=50)
    status: str = Field(pattern="^(applied|under_review|shortlisted|interview|accepted|rejected)$")
    recruiter_notes: str | None = Field(default=None, max_length=5_000)


@router.patch("/applications/bulk-status")
def bulk_update_application_status(
    body: BulkApplicationStatusRequest,
    ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    updated_ids: list[str] = []
    for app_id in body.application_ids:
        app_row = maybe_data(sb_admin.table("job_applications").select("*").eq("id", app_id).maybe_single().execute())
        if not app_row:
            continue
        job = maybe_data(sb_admin.table("jobs").select("*").eq("id", app_row["job_id"]).maybe_single().execute())
        if ctx.profile.get("role") != "admin" and (not job or job.get("recruiter_id") != ctx.user_id):
            continue
        updates: dict = {"status": body.status}
        if body.recruiter_notes is not None:
            updates["recruiter_notes"] = body.recruiter_notes
        sb_admin.table("job_applications").update(updates).eq("id", app_id).execute()
        _notify(
            sb_admin,
            app_row["student_id"],
            "Application Status Updated",
            f"Your application for {job['title'] if job else 'a job'} is now '{body.status}'.",
            "status_change",
        )
        updated_ids.append(app_id)
    return ok({"updated_count": len(updated_ids), "updated_ids": updated_ids, "status": body.status})


@router.post("/{job_id}/rank-all")
def rank_all_candidates(
    job_id: str,
    ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    job = maybe_data(sb_admin.table("jobs").select("*").eq("id", job_id).maybe_single().execute())
    if not job:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Job not found.")
    if ctx.profile.get("role") != "admin" and job.get("recruiter_id") != ctx.user_id:
        raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "You can only rank candidates for your own jobs.")

    apps = sb_admin.table("job_applications").select("*").eq("job_id", job_id).execute().data or []
    ranked = score_candidates_batch(job["title"], job["description"], job.get("required_skills") or [], apps)
    for item in ranked:
        sb_admin.table("job_applications").update(
            {
                "ai_score": item["ai_score"],
                "ai_tier": item["ai_tier"],
                "score_breakdown": item["score_breakdown"],
                "matched_skills": item["matched_skills"],
                "missing_skills": item["missing_skills"],
                "rank": item["rank"],
            }
        ).eq("id", item["application_id"]).execute()
    return ok({"job_id": job_id, "ranked_count": len(ranked), "rankings": ranked})


@router.post("/{job_id}/compare-candidates")
def compare_candidates(
    job_id: str,
    body: CompareCandidatesRequest,
    ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    job = maybe_data(sb_admin.table("jobs").select("*").eq("id", job_id).maybe_single().execute())
    if not job:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Job not found.")
    if ctx.profile.get("role") != "admin" and job.get("recruiter_id") != ctx.user_id:
        raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "You can only compare candidates for your own jobs.")

    apps = sb_admin.table("job_applications").select("*").eq("job_id", job_id).execute().data or []
    selected = [a for a in apps if a.get("id") in body.application_ids]
    comparison = [
        {
            "application_id": a["id"],
            "student_id": a["student_id"],
            "status": a.get("status"),
            "rank": a.get("rank"),
            "ai_score": a.get("ai_score"),
            "ai_tier": a.get("ai_tier"),
            "score_breakdown": a.get("score_breakdown"),
            "matched_skills": a.get("matched_skills", []),
            "missing_skills": a.get("missing_skills", []),
        }
        for a in sorted(selected, key=lambda x: float(x.get("ai_score") or 0), reverse=True)
    ]
    return ok({"job_id": job_id, "candidates": comparison})


@router.get("/{job_id}/export")
def export_job_applications_csv(
    job_id: str,
    ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> StreamingResponse:
    job = maybe_data(sb_admin.table("jobs").select("*").eq("id", job_id).maybe_single().execute())
    if not job:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Job not found.")
    if ctx.profile.get("role") != "admin" and job.get("recruiter_id") != ctx.user_id:
        raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "You can only export applications for your own jobs.")

    apps = (
        sb_admin.table("job_applications")
        .select("*")
        .eq("job_id", job_id)
        .execute()
    ).data or []
    apps.sort(key=lambda a: float(a.get("ai_score") or 0), reverse=True)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Rank", "Application ID", "Student ID", "Status", "AI Score", "Tier", "Matched Skills", "Missing Skills"])
    for idx, app_row in enumerate(apps, start=1):
        writer.writerow([
            idx,
            app_row.get("id", ""),
            app_row.get("student_id", ""),
            app_row.get("status", ""),
            app_row.get("ai_score", 0),
            app_row.get("ai_tier", ""),
            "; ".join(app_row.get("matched_skills") or []),
            "; ".join(app_row.get("missing_skills") or []),
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="job_{job_id}_ranking.csv"'},
    )
