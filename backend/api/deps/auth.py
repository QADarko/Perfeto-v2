"""Authentication dependencies shared across API modules."""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException, Request

from backend import auth

AUTH_COOKIE_NAME = "perfeto_token"
AUTH_COOKIE_MAX_AGE = 60 * 60 * 24 * 7


def token_from_request(request: Request) -> Optional[str]:
    """Get token from Authorization Bearer or from httpOnly cookie."""
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return request.cookies.get(AUTH_COOKIE_NAME)


def get_current_user(request: Request) -> str:
    token = token_from_request(request)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    email = auth.decode_token(token)
    if not email:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    if not auth.get_user_by_email(email):
        raise HTTPException(status_code=401, detail="User not found")
    return email
