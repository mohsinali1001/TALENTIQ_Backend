"""Pydantic schemas for career path search."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CareerPathSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_slug: str = Field(min_length=1, max_length=100)
    algorithm: Literal["ucs", "bfs", "astar", "greedy"] = "astar"


class CareerPathCompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_slug: str = Field(min_length=1, max_length=100)
