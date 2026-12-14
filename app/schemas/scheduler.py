"""Pydantic schemas for CSP interview scheduling."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CandidateScheduleItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str = Field(min_length=1, max_length=100)
    candidate_name: str = Field(min_length=1, max_length=100)
    rank: int = Field(default=1, ge=1, le=1000)
    available_slots: list[str] = Field(min_length=1)
    rounds: list[str] = Field(default_factory=lambda: ["technical"])


class InterviewerScheduleItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interviewer_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=100)
    qualified_rounds: list[str] = Field(min_length=1)
    available_slots: list[str] = Field(min_length=1)


class RoomScheduleItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    room_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=100)
    available_slots: list[str] = Field(min_length=1)


class ScheduleSolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slot_order: list[str] = Field(min_length=1)
    candidates: list[CandidateScheduleItem] = Field(min_length=1)
    interviewers: list[InterviewerScheduleItem] = Field(min_length=1)
    rooms: list[RoomScheduleItem] = Field(min_length=1)


class ScheduleSaveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=150)
    job_id: str | None = None
    assignments: list[dict[str, Any]] = Field(min_length=1)
