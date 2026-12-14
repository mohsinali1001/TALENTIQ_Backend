"""Career Readiness Analytics & Placement What-If Simulator."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from supabase import Client

from app.core.deps import AuthContext, get_admin_supabase, require_roles
from app.repositories.model_repo import ModelRepository
from app.repositories.prediction_repo import PredictionRepository
from app.repositories.profile_repo import ProfileRepository
from app.schemas.common import ok
from app.schemas.prediction import PlacementPredictRequest
from app.services.ml_service import ml_service

router = APIRouter(prefix="/analytics", tags=["Analytics & Readiness"])


class PlacementWhatIfRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    baseline: PlacementPredictRequest
    simulated: PlacementPredictRequest


@router.get("/readiness")
def get_career_readiness(
    ctx: AuthContext = Depends(require_roles("student", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    profile_repo = ProfileRepository(sb_admin)
    student_prof = profile_repo.get_student_profile(ctx.user_id)
    skills = profile_repo.get_user_skills(ctx.user_id)

    interviews = (
        sb_admin.table("interview_sessions")
        .select("*")
        .eq("user_id", ctx.user_id)
        .execute()
    ).data or []
    completed_interviews = [i for i in interviews if i.get("overall_score") is not None]
    avg_interview = (
        round(sum(float(i["overall_score"]) for i in completed_interviews) / len(completed_interviews), 1)
        if completed_interviews
        else 0.0
    )

    applications = (
        sb_admin.table("job_applications")
        .select("ai_score")
        .eq("student_id", ctx.user_id)
        .execute()
    ).data or []
    avg_ats = (
        round(sum(float(a.get("ai_score") or 0) for a in applications) / len(applications), 1)
        if applications
        else 0.0
    )

    profile_score = 100.0 if student_prof else 25.0
    skill_score = min(len(skills) * 15.0, 100.0)
    interview_component = avg_interview if completed_interviews else 50.0
    ats_component = avg_ats if applications else 50.0

    readiness_index = round(
        0.30 * profile_score + 0.30 * skill_score + 0.20 * interview_component + 0.20 * ats_component,
        1,
    )

    next_steps: list[str] = []
    if not student_prof:
        next_steps.append("Complete your academic student profile (CGPA, internships, projects).")
    if len(skills) < 5:
        next_steps.append("Add at least 5 verified technical skills to unlock accurate career paths.")
    if not completed_interviews:
        next_steps.append("Complete an AI Mock Interview session to benchmark your readiness.")
    if not applications:
        next_steps.append("Run the ATS Resume Scorer or apply to a job to measure your match score.")

    return ok(
        {
            "readiness_index": readiness_index,
            "components": {
                "profile_completeness": profile_score,
                "skills_coverage": skill_score,
                "mock_interview_avg": avg_interview,
                "ats_match_avg": avg_ats,
            },
            "counts": {
                "skills": len(skills),
                "completed_interviews": len(completed_interviews),
                "applications": len(applications),
            },
            "next_steps": next_steps,
        }
    )


@router.post("/placement-what-if")
def placement_what_if(
    body: PlacementWhatIfRequest,
    ctx: AuthContext = Depends(require_roles("student", "placement_officer", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    """Compare baseline vs simulated student metrics without overwriting history."""
    pred_repo = PredictionRepository(sb_admin)
    model_repo = ModelRepository(sb_admin)

    # Temporarily compute without forcing consent save
    baseline_res = ml_service.predict("placement", body.baseline.model_dump(), ctx, pred_repo, model_repo)
    simulated_res = ml_service.predict("placement", body.simulated.model_dump(), ctx, pred_repo, model_repo)

    base_prob = float(baseline_res.get("positive_probability") or 0.0)
    sim_prob = float(simulated_res.get("positive_probability") or 0.0)
    delta = round((sim_prob - base_prob) * 100, 2)

    return ok(
        {
            "baseline": baseline_res,
            "simulated": simulated_res,
            "probability_delta_pct": delta,
            "improved": delta > 0,
        }
    )


@router.get("/recruiter-overview")
def recruiter_analytics_overview(
    ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    jobs = (
        sb_admin.table("jobs")
        .select("*")
        .eq("recruiter_id", ctx.user_id)
        .execute()
    ).data or []
    job_ids = {j["id"] for j in jobs}

    all_apps = (sb_admin.table("job_applications").select("*").execute()).data or []
    my_apps = [a for a in all_apps if a.get("job_id") in job_ids]

    funnel = {
        "applied": 0,
        "under_review": 0,
        "shortlisted": 0,
        "interview": 0,
        "accepted": 0,
        "rejected": 0,
    }
    for app_row in my_apps:
        st = app_row.get("status", "applied")
        if st in funnel:
            funnel[st] += 1

    avg_score = (
        round(sum(float(a.get("ai_score") or 0) for a in my_apps) / len(my_apps), 1)
        if my_apps
        else 0.0
    )

    return ok(
        {
            "total_jobs": len(jobs),
            "active_jobs": sum(1 for j in jobs if j.get("status") == "active"),
            "total_applications": len(my_apps),
            "average_ai_score": avg_score,
            "status_funnel": funnel,
        }
    )
