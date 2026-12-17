"""Pydantic schemas for AI Mock Interview Simulator."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class StartInterviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_role: str = Field(min_length=2, max_length=120)
    skills: list[str] = Field(default_factory=list)
    num_questions: int = Field(default=6, ge=3, le=12)
    difficulty: str = Field(default="mixed", pattern="^(easy|medium|hard|mixed)$")


class SubmitAnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: int = Field(ge=1)
    answer_text: str = Field(min_length=1, max_length=10_000)
