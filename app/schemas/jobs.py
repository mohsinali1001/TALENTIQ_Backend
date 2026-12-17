"""Pydantic schemas for Job Board and ATS Application Pipeline."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class JobCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=150)
    company_name: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=20, max_length=30_000)
    required_skills: list[str] = Field(default_factory=list)
    location: str = Field(default="Remote", max_length=120)
    job_type: Literal["full_time", "part_time", "internship", "contract"] = "full_time"
    remote_type: Literal["remote", "hybrid", "onsite"] = "hybrid"
    min_salary: int | None = Field(default=None, ge=0)
    max_salary: int | None = Field(default=None, ge=0)


class JobUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, min_length=20, max_length=30_000)
    required_skills: list[str] | None = None
    location: str | None = Field(default=None, max_length=120)
    status: Literal["active", "paused", "closed"] | None = None


class JobApplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resume_text: str = Field(min_length=30, max_length=100_000)
    cover_letter: str | None = Field(default=None, max_length=5_000)


class ApplicationStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["applied", "under_review", "shortlisted", "interview", "accepted", "rejected"]
    recruiter_notes: str | None = Field(default=None, max_length=5_000)
