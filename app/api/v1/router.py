"""API v1 router aggregation."""
from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    analytics,
    assessments,
    attrition,
    auth,
    career_path,
    coach,
    companies,
    health,
    interviews,
    jobs,
    me,
    messaging,
    models,
    notifications,
    placement,
    predictions,
    resume,
    scheduler,
    skills,
    university,
)

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(me.router)
api_v1_router.include_router(skills.router)
api_v1_router.include_router(placement.router)
api_v1_router.include_router(attrition.router)
api_v1_router.include_router(career_path.router)
api_v1_router.include_router(resume.router)
api_v1_router.include_router(jobs.router)
api_v1_router.include_router(companies.router)
api_v1_router.include_router(scheduler.router)
api_v1_router.include_router(interviews.router)
api_v1_router.include_router(assessments.router)
api_v1_router.include_router(coach.router)
api_v1_router.include_router(messaging.router)
api_v1_router.include_router(university.router)
api_v1_router.include_router(notifications.router)
api_v1_router.include_router(analytics.router)
api_v1_router.include_router(predictions.router)
api_v1_router.include_router(models.router)
api_v1_router.include_router(admin.router)
