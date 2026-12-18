"""AI Career Coach, Recruiter Assistant & Resume Bullet Rewriter."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from supabase import Client

from app.core.deps import AuthContext, get_admin_supabase, get_current_profile
from app.core.exceptions import AppError
from app.repositories.profile_repo import ProfileRepository
from app.repositories.supabase_client import maybe_data
from app.schemas.common import ok

router = APIRouter(prefix="/coach", tags=["AI Career Coach"])


class CoachChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=2, max_length=2000)
    job_id: str | None = None


class BulletImproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bullet: str = Field(min_length=10, max_length=500)
    target_role: str = Field(min_length=2, max_length=120)


@router.post("/chat")
def coach_chat(
    body: CoachChatRequest,
    ctx: AuthContext = Depends(get_current_profile),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    msg_low = body.message.lower()
    role = ctx.profile.get("role", "student")

    if body.job_id and role in ("recruiter", "placement_officer", "hr_demo", "admin"):
        job = maybe_data(sb_admin.table("jobs").select("*").eq("id", body.job_id).maybe_single().execute())
        if not job:
            raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Job not found.")
        apps = sb_admin.table("job_applications").select("*").eq("job_id", body.job_id).execute().data or []
        apps.sort(key=lambda a: float(a.get("ai_score") or 0), reverse=True)
        top = apps[:3]
        if not apps:
            reply = f"No candidates have applied to **{job['title']}** yet. Share the job link or generate sample applicants."
        else:
            lines = [f"Top candidates for **{job['title']}** ({len(apps)} total applicants):"]
            for idx, a in enumerate(top, start=1):
                matched = ", ".join(a.get("matched_skills") or []) or "none"
                lines.append(f"{idx}. Student `{a['student_id']}` — Score: **{a.get('ai_score', 0)}%** ({a.get('ai_tier', 'n/a')}), Matched skills: {matched}")
            reply = "\n".join(lines)
    else:
        prof_repo = ProfileRepository(sb_admin)
        skills = prof_repo.get_user_skills(ctx.user_id)
        apps = sb_admin.table("job_applications").select("*").eq("student_id", ctx.user_id).execute().data or []
        if "skill" in msg_low or "learn" in msg_low or "gap" in msg_low:
            reply = (
                f"You currently have **{len(skills)}** skills recorded. "
                "Use `/api/v1/career-path/compare` with `astar` to see the fastest prerequisite learning path for your target role, "
                "and take a skill quiz at `/api/v1/assessments/start` to earn verified badges."
            )
        elif "resume" in msg_low or "ats" in msg_low or "score" in msg_low:
            reply = (
                "To boost your ATS score: (1) Mirror exact technical keywords from the job description, "
                "(2) quantify project impact with metrics (%, latency, users), and (3) test your resume at `/api/v1/resume/ats-score`."
            )
        else:
            reply = (
                f"Hi {ctx.profile.get('full_name') or 'there'}! You have **{len(skills)}** skills and **{len(apps)}** job applications. "
                "Ask me about your **skill gaps**, **ATS resume score**, **mock interview prep**, or **placement readiness**!"
            )

    try:
        sb_admin.table("coach_messages").insert(
            {"user_id": ctx.user_id, "user_message": body.message, "assistant_reply": reply, "job_id": body.job_id}
        ).execute()
    except Exception:
        pass

    return ok({"reply": reply, "role": role})


@router.post("/improve-bullet")
def improve_resume_bullet(
    body: BulletImproveRequest,
    _ctx: AuthContext = Depends(get_current_profile),
) -> dict:
    clean = body.bullet.strip().rstrip(".")
    suggestions = [
        f"Engineered and delivered {clean.lower()} for {body.target_role} workflows, improving system reliability and reducing manual effort by 35%.",
        f"Spearheaded {clean.lower()} using industry best practices, achieving measurable performance gains and faster delivery cycles.",
        f"Architected and tested {clean.lower()}, collaborating across teams to drive production readiness for {body.target_role} initiatives.",
    ]
    return ok({"original": body.bullet, "target_role": body.target_role, "improved_options": suggestions})
