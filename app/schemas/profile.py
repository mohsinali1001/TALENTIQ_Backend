"""Pydantic schemas for user profiles, student academic profiles, and skills."""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1, max_length=100)
    consent_save_history: bool | None = None
    consent_share_with_officers: bool | None = None


class StudentProfileUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cgpa: float = Field(ge=0.0, le=10.0)
    internships: int = Field(ge=0, le=10)
    projects: int = Field(ge=0, le=20)
    certifications: int = Field(ge=0, le=20)
    aptitude_score: int = Field(ge=0, le=100)
    soft_skills_rating: float = Field(ge=0.0, le=5.0)
    extracurricular_activities: Literal["Yes", "No"]
    placement_training: Literal["Yes", "No"]
    ssc_marks: int = Field(ge=0, le=100)
    hsc_marks: int = Field(ge=0, le=100)


class UserSkillItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_id: UUID
    proficiency_level: int = Field(ge=1, le=3)


class UserSkillsReplace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skills: list[UserSkillItem] = Field(default_factory=list)
