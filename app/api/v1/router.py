"""API v1 router aggregation."""
from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    attrition,
    career_path,
    health,
    me,
    models,
    placement,
    predictions,
    skills,
)

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(me.router)
api_v1_router.include_router(skills.router)
api_v1_router.include_router(placement.router)
api_v1_router.include_router(attrition.router)
api_v1_router.include_router(career_path.router)
api_v1_router.include_router(predictions.router)
api_v1_router.include_router(models.router)
api_v1_router.include_router(admin.router)
