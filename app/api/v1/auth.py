"""Authentication endpoints powered by Supabase Auth."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from supabase import Client

from app.core.deps import (
    AuthContext,
    get_admin_supabase,
    get_anon_supabase,
    get_current_profile,
    get_user_supabase,
)
from app.core.rate_limit import rate_limit
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
)
from app.schemas.common import ok
from app.services.auth_service import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("auth_register", 10, 3600))],
)
def register(
    body: RegisterRequest,
    sb_anon: Client = Depends(get_anon_supabase),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    data = auth_service.register(
        email=str(body.email),
        password=body.password,
        full_name=body.full_name,
        role=body.role,
        sb_anon=sb_anon,
        sb_admin=sb_admin,
    )
    return ok(data)


@router.post("/login", dependencies=[Depends(rate_limit("auth_login", 10, 60))])
def login(
    body: LoginRequest,
    sb_anon: Client = Depends(get_anon_supabase),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    data = auth_service.login(
        email=str(body.email),
        password=body.password,
        sb_anon=sb_anon,
        sb_admin=sb_admin,
    )
    return ok(data)


@router.post("/refresh")
def refresh_token(
    body: RefreshTokenRequest,
    sb_anon: Client = Depends(get_anon_supabase),
) -> dict:
    return ok(auth_service.refresh(body.refresh_token, sb_anon))


@router.post("/logout")
def logout(
    _ctx: AuthContext = Depends(get_current_profile),
    sb_user: Client = Depends(get_user_supabase),
) -> dict:
    return ok(auth_service.logout(sb_user))


@router.post("/forgot-password", dependencies=[Depends(rate_limit("auth_forgot", 5, 900))])
def forgot_password(
    body: ForgotPasswordRequest,
    sb_anon: Client = Depends(get_anon_supabase),
) -> dict:
    return ok(auth_service.forgot_password(str(body.email), body.redirect_to, sb_anon))


@router.post("/change-password")
def change_password(
    body: ChangePasswordRequest,
    ctx: AuthContext = Depends(get_current_profile),
    sb_admin: Client = Depends(get_admin_supabase),
) -> dict:
    return ok(auth_service.change_password(ctx.user_id, body.new_password, sb_admin))


@router.get("/me")
def auth_me(ctx: AuthContext = Depends(get_current_profile)) -> dict:
    return ok(ctx.profile)
