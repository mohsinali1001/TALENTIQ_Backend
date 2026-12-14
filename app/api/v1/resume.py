"""Resume parsing and ATS job-match scoring endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile

from app.core.deps import AuthContext, get_current_profile
from app.schemas.common import ok
from app.schemas.resume import ATSScoreRequest, ResumeTextParseRequest
from app.services.resume_service import (
    extract_pdf_text,
    parse_resume_text,
    score_resume_against_job,
)

router = APIRouter(prefix="/resume", tags=["Resume & ATS"])


@router.post("/parse")
async def parse_resume_pdf(
    file: UploadFile = File(...),
    _ctx: AuthContext = Depends(get_current_profile),
) -> dict:
    raw_bytes = await file.read()
    text = extract_pdf_text(raw_bytes)
    parsed = parse_resume_text(text, filename=file.filename)
    return ok({"parsed": parsed, "extracted_text": text})


@router.post("/parse-text")
def parse_resume_raw_text(
    body: ResumeTextParseRequest,
    _ctx: AuthContext = Depends(get_current_profile),
) -> dict:
    return ok(parse_resume_text(body.resume_text))


@router.post("/ats-score")
def score_resume(
    body: ATSScoreRequest,
    _ctx: AuthContext = Depends(get_current_profile),
) -> dict:
    result = score_resume_against_job(
        resume_text=body.resume_text,
        job_title=body.job_title,
        job_description=body.job_description,
        required_skills=body.required_skills,
    )
    return ok(result)
