"""Company Profiles & Verified Student Talent Directory endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from supabase import Client

from app.core.deps import AuthContext, get_admin_supabase, get_current_profile, require_roles
from app.repositories.supabase_client import maybe_data
from app.schemas.common import ok

router = APIRouter(prefix="/companies", tags=["Companies & Talent Directory"])


class CompanyUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: str = Field(min_length=2, max_length=150)
    industry: str = Field(min_length=2, max_length=100)
    website: str | None = Field(default=None, max_length=200)
    headquarters: str = Field(default="Remote", max_length=120)
    company_size: str = Field(default="11-50", max_length=40)
    description: str = Field(min_length=10, max_length=2000)


@router.get("/me")
def get_my_company(
    ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    res = (
        sb_admin.table("companies")
        .select("*")
        .eq("owner_id", ctx.user_id)
        .maybe_single()
        .execute()
    )
    return ok(maybe_data(res))


@router.put("/me")
def upsert_my_company(
    body: CompanyUpsertRequest,
    ctx: AuthContext = Depends(require_roles("recruiter", "placement_officer", "hr_demo", "admin")),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    row = {"owner_id": ctx.user_id, **body.model_dump()}
    res = sb_admin.table("companies").upsert(row, on_conflict="owner_id").execute()
    return ok(res.data[0] if res.data else row)


@router.get("")
def list_companies(sb_admin: Client = Depends(get_admin_supabase)) -> dict:
    rows = sb_admin.table("companies").select("*").order("created_at", desc=True).execute().data or []
    return ok(rows)


@router.get("/talent-directory")
def verified_talent_directory(
    q: str | None = Query(default=None, max_length=100),
    _ctx: AuthContext = Depends(get_current_profile),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    """List university-verified students with their academic summary and verified badges."""
    verifications = (
        sb_admin.table("student_verifications")
        .select("*")
        .eq("status", "approved")
        .execute()
    ).data or []
    profiles = {p["id"]: p for p in (sb_admin.table("profiles").select("*").execute().data or [])}
    assessments = sb_admin.table("skill_assessments").select("*").execute().data or []

    badges_by_user: dict[str, list[str]] = {}
    for a in assessments:
        if a.get("passed"):
            badges_by_user.setdefault(a["user_id"], []).append(a["topic"])

    directory = []
    q_low = q.strip().lower() if q else None
    for v in verifications:
        sid = v["student_id"]
        prof = profiles.get(sid, {})
        entry = {
            "student_id": sid,
            "full_name": prof.get("full_name", "Verified Student"),
            "university_name": v.get("university_name"),
            "degree": v.get("degree"),
            "batch_year": v.get("batch_year"),
            "cgpa": v.get("cgpa"),
            "verified_badges": sorted(set(badges_by_user.get(sid, []))),
        }
        if q_low:
            hay = f"{entry['full_name']} {entry['university_name']} {entry['degree']} {' '.join(entry['verified_badges'])}".lower()
            if q_low not in hay:
                continue
        directory.append(entry)
    return ok(directory)
