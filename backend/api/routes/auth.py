"""Authentication and current-user routes."""
from __future__ import annotations

import os
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm

from backend import auth, db as backend_db
from backend.api.deps.auth import AUTH_COOKIE_MAX_AGE, AUTH_COOKIE_NAME, get_current_user
from backend.api.schemas.auth import MeResponse, RefreshRequest, RegisterRequest, TokenResponse, UpdateProfileRequest

router = APIRouter(tags=["auth"])


def _cookie_params() -> dict:
    """httpOnly cookie; secure in production; SameSite=Lax for CSRF protection."""
    secure = os.environ.get("PERFETO_ENV", "").strip().lower() == "production"
    return {
        "key": AUTH_COOKIE_NAME,
        "httponly": True,
        "secure": secure,
        "samesite": "lax",
        "max_age": AUTH_COOKIE_MAX_AGE,
    }


@router.post("/api/register")
def register(req: RegisterRequest, request: Request) -> Dict[str, Any]:
    auth.check_rate_limit(request, req.email)
    user = auth.create_user(
        req.email,
        req.password,
        first_name=req.first_name,
        last_name=req.last_name,
        gender=req.gender,
        phone=req.phone,
    )
    return {
        "email": user["email"],
        "first_name": user.get("first_name"),
        "last_name": user.get("last_name"),
        "gender": user.get("gender"),
        "phone": user.get("phone"),
        "message": "Registered. You can sign in immediately - no email confirmation is required.",
    }


@router.post("/api/login", response_model=TokenResponse)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends()):
    auth.check_rate_limit(request, form.username)
    user = auth.authenticate_user(form.username, form.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    access_token = auth.create_access_token(user["email"])
    refresh_token = auth.create_refresh_token(user["email"])
    response = JSONResponse(
        content={"access_token": access_token, "token_type": "bearer", "refresh_token": refresh_token}
    )
    response.set_cookie(value=access_token, **{**_cookie_params(), "max_age": 60 * auth.ACCESS_TOKEN_EXPIRE_MINUTES})
    return response


@router.post("/api/logout")
def logout():
    response = JSONResponse(content={"message": "Logged out"})
    response.delete_cookie(AUTH_COOKIE_NAME, samesite="lax")
    return response


@router.post("/api/refresh", response_model=TokenResponse)
def refresh(request: Request, body: Optional[RefreshRequest] = Body(None)):
    refresh_tok = request.cookies.get("perfeto_refresh")
    if not refresh_tok and body and body.refresh_token:
        refresh_tok = body.refresh_token
    if not refresh_tok:
        raise HTTPException(status_code=401, detail="Refresh token required")
    email = auth.decode_token(refresh_tok)
    if not email or not auth.get_user_by_email(email):
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
    access_token = auth.create_access_token(email)
    response = JSONResponse(content={"access_token": access_token, "token_type": "bearer"})
    response.set_cookie(value=access_token, **{**_cookie_params(), "max_age": 60 * auth.ACCESS_TOKEN_EXPIRE_MINUTES})
    return response


@router.get("/api/me", response_model=MeResponse)
def me(email: str = Depends(get_current_user)) -> MeResponse:
    user = auth.get_user_by_email(email) or {}
    return MeResponse(
        email=email,
        first_name=user.get("first_name") if isinstance(user, dict) else None,
        last_name=user.get("last_name") if isinstance(user, dict) else None,
        gender=user.get("gender") if isinstance(user, dict) else None,
        phone=user.get("phone") if isinstance(user, dict) else None,
        avatar_url=user.get("avatar_url") if isinstance(user, dict) else None,
    )


@router.put("/api/me", response_model=MeResponse)
def update_me(body: UpdateProfileRequest, email: str = Depends(get_current_user)) -> MeResponse:
    user = auth.get_user_by_email(email)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    avatar_url = (body.avatar_url or "").strip() or None
    conn = backend_db.get_connection()
    try:
        conn.execute("UPDATE users SET avatar_url = ? WHERE email = ?", (avatar_url, email.strip().lower()))
        conn.commit()
    finally:
        conn.close()

    user = auth.get_user_by_email(email) or {}
    return MeResponse(
        email=email,
        first_name=user.get("first_name") if isinstance(user, dict) else None,
        last_name=user.get("last_name") if isinstance(user, dict) else None,
        gender=user.get("gender") if isinstance(user, dict) else None,
        phone=user.get("phone") if isinstance(user, dict) else None,
        avatar_url=user.get("avatar_url") if isinstance(user, dict) else None,
    )
