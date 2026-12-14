"""In-app notifications endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from supabase import Client

from app.core.deps import AuthContext, get_admin_supabase, get_current_profile
from app.core.exceptions import AppError
from app.schemas.common import ok

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(
    ctx: AuthContext = Depends(get_current_profile),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    rows = (
        sb_admin.table("notifications")
        .select("*")
        .eq("user_id", ctx.user_id)
        .order("created_at", desc=True)
        .execute()
    ).data or []
    unread = sum(1 for r in rows if not r.get("is_read"))
    return ok({"items": rows, "unread_count": unread})


@router.patch("/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    ctx: AuthContext = Depends(get_current_profile),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    res = (
        sb_admin.table("notifications")
        .update({"is_read": True})
        .eq("id", notification_id)
        .eq("user_id", ctx.user_id)
        .execute()
    )
    if not res.data:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Notification not found.")
    return ok(res.data[0])


@router.post("/read-all")
def mark_all_notifications_read(
    ctx: AuthContext = Depends(get_current_profile),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    sb_admin.table("notifications").update({"is_read": True}).eq("user_id", ctx.user_id).execute()
    return ok({"all_read": True})
