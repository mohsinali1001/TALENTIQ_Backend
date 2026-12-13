"""Health check endpoint (F-905, public)."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.ml.model_registry import model_registry
from app.repositories.supabase_client import create_admin_client
from app.schemas.common import ok

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check(settings: Settings = Depends(get_settings)) -> dict:
    models_loaded = model_registry.status_summary()
    db_reachable = False
    if settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY:
        try:
            client = create_admin_client(settings)
            client.table("model_registry").select("id").limit(1).execute()
            db_reachable = True
        except Exception:
            db_reachable = False

    overall = "ok" if (model_registry.all_loaded() and db_reachable) else "degraded"
    return ok(
        {
            "status": overall,
            "models_loaded": models_loaded,
            "db_reachable": db_reachable,
        }
    )
