"""Pydantic schemas for admin and officer management endpoints."""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RoleUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["student", "placement_officer", "hr_demo", "admin"]


class SkillNodeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9-]+$")
    skill_name: str = Field(min_length=2, max_length=100)
    category: Literal[
        "Foundation", "Data", "AI/ML", "Web", "Backend", "Engineering", "Soft skill"
    ]
    description: str | None = Field(default=None, max_length=250)
    effort_weeks: int = Field(ge=1, le=26)
    is_entry: bool = False


class SkillNodeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_name: str | None = Field(default=None, min_length=2, max_length=100)
    category: Literal[
        "Foundation", "Data", "AI/ML", "Web", "Backend", "Engineering", "Soft skill"
    ] | None = None
    description: str | None = Field(default=None, max_length=250)
    effort_weeks: int | None = Field(default=None, ge=1, le=26)
    is_entry: bool | None = None


class SkillEdgeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_skill_id: UUID
    to_skill_id: UUID


class CareerRoleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9-]+$")
    role_name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=300)
    goal_skill_id: UUID
    required_skill_ids: list[UUID] = Field(default_factory=list)
    is_active: bool = True


class CareerRoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=300)
    goal_skill_id: UUID | None = None
    required_skill_ids: list[UUID] | None = None
    is_active: bool | None = None
