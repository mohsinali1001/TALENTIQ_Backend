"""Pydantic schemas for resume parsing and ATS job-match scoring."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ResumeTextParseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resume_text: str = Field(min_length=30, max_length=100_000)


class ATSScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resume_text: str = Field(min_length=30, max_length=100_000)
    job_title: str = Field(min_length=2, max_length=150)
    job_description: str = Field(min_length=20, max_length=30_000)
    required_skills: list[str] = Field(default_factory=list)
