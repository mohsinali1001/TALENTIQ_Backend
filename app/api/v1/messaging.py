"""Recruiter & Student Messaging endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from supabase import Client

from app.core.deps import AuthContext, get_admin_supabase, get_current_profile
from app.core.exceptions import AppError
from app.repositories.supabase_client import maybe_data
from app.schemas.common import ok

router = APIRouter(prefix="/messaging", tags=["Messaging"])


class StartConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_id: str = Field(min_length=1, max_length=100)


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=4000)


def _ensure_participant(conv: dict, user_id: str) -> None:
    if user_id not in (conv.get("student_id"), conv.get("recruiter_id")):
        # Return 404 to prevent conversation ID enumeration
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Conversation not found.")


@router.post("/conversations", status_code=status.HTTP_201_CREATED)
def get_or_create_conversation(
    body: StartConversationRequest,
    ctx: AuthContext = Depends(get_current_profile),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    app_row = maybe_data(
        sb_admin.table("job_applications")
        .select("*")
        .eq("id", body.application_id)
        .maybe_single()
        .execute()
    )
    if not app_row:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Application not found.")

    job = maybe_data(sb_admin.table("jobs").select("*").eq("id", app_row["job_id"]).maybe_single().execute())
    if not job:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Job not found.")

    student_id = app_row["student_id"]
    recruiter_id = job["recruiter_id"]
    if ctx.user_id not in (student_id, recruiter_id) and ctx.profile.get("role") != "admin":
        raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "You are not part of this application.")

    existing = maybe_data(
        sb_admin.table("conversations")
        .select("*")
        .eq("application_id", body.application_id)
        .maybe_single()
        .execute()
    )
    if existing:
        return ok(existing)

    row = {
        "application_id": body.application_id,
        "job_id": job["id"],
        "student_id": student_id,
        "recruiter_id": recruiter_id,
    }
    res = sb_admin.table("conversations").insert(row).execute()
    return ok(res.data[0] if res.data else row)


@router.get("/conversations")
def list_conversations(
    ctx: AuthContext = Depends(get_current_profile),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    all_convs = (
        sb_admin.table("conversations")
        .select("*")
        .order("created_at", desc=True)
        .execute()
    ).data or []
    mine = [c for c in all_convs if ctx.user_id in (c.get("student_id"), c.get("recruiter_id"))]
    return ok(mine)


@router.get("/conversations/{conv_id}/messages")
def list_messages(
    conv_id: str,
    ctx: AuthContext = Depends(get_current_profile),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    conv = maybe_data(sb_admin.table("conversations").select("*").eq("id", conv_id).maybe_single().execute())
    if not conv:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Conversation not found.")
    _ensure_participant(conv, ctx.user_id)

    msgs = (
        sb_admin.table("messages")
        .select("*")
        .eq("conversation_id", conv_id)
        .order("created_at")
        .execute()
    ).data or []
    return ok(msgs)


@router.post("/conversations/{conv_id}/messages", status_code=status.HTTP_201_CREATED)
def send_message(
    conv_id: str,
    body: SendMessageRequest,
    ctx: AuthContext = Depends(get_current_profile),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    conv = maybe_data(sb_admin.table("conversations").select("*").eq("id", conv_id).maybe_single().execute())
    if not conv:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Conversation not found.")
    _ensure_participant(conv, ctx.user_id)

    recipient_id = conv["recruiter_id"] if ctx.user_id == conv["student_id"] else conv["student_id"]
    msg_row = {
        "conversation_id": conv_id,
        "sender_id": ctx.user_id,
        "recipient_id": recipient_id,
        "body": body.body.strip(),
        "is_read": False,
    }
    res = sb_admin.table("messages").insert(msg_row).execute()
    return ok(res.data[0] if res.data else msg_row)


@router.post("/conversations/{conv_id}/read")
def mark_conversation_read(
    conv_id: str,
    ctx: AuthContext = Depends(get_current_profile),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    conv = maybe_data(sb_admin.table("conversations").select("*").eq("id", conv_id).maybe_single().execute())
    if not conv:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Conversation not found.")
    _ensure_participant(conv, ctx.user_id)

    sb_admin.table("messages").update({"is_read": True}).eq("conversation_id", conv_id).eq("recipient_id", ctx.user_id).execute()
    return ok({"marked_read": True})


@router.get("/unread-count")
def unread_message_count(
    ctx: AuthContext = Depends(get_current_profile),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    rows = (
        sb_admin.table("messages")
        .select("id")
        .eq("recipient_id", ctx.user_id)
        .eq("is_read", False)
        .execute()
    ).data or []
    return ok({"unread_count": len(rows)})
