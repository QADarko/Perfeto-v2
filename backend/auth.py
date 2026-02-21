"""
Secure authentication: password hashing (bcrypt), JWT tokens, rate limiting.
Uses SQLite for user storage (backend.db); migrates from users.json on first run if present.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import bcrypt
from fastapi import HTTPException, Request, status
from jose import JWTError, jwt

import perfeto
from backend import db

# -----------------------------------------------------------------------------
# Config (use env in production)
# -----------------------------------------------------------------------------
_DEFAULT_SECRET = "change-me-in-production-use-env"
SECRET_KEY = os.environ.get("PERFETO_SECRET_KEY") or _DEFAULT_SECRET
ALGORITHM = "HS256"

if os.environ.get("PERFETO_ENV") == "production" and SECRET_KEY == _DEFAULT_SECRET:
    raise RuntimeError(
        "PERFETO_SECRET_KEY must be set when PERFETO_ENV=production. "
        "Refusing to start with default secret."
    )
ACCESS_TOKEN_EXPIRE_MINUTES = 60
REFRESH_TOKEN_EXPIRE_DAYS = 7
RATE_LIMIT_WINDOW_S = 900
RATE_LIMIT_MAX_ATTEMPTS = 10

_rate: Dict[str, List[float]] = {}


def _rate_limit_key(req: Request, email: str = "") -> str:
    forwarded = req.headers.get("x-forwarded-for")
    ip = forwarded.split(",")[0].strip() if forwarded else (req.client.host if req.client else "unknown")
    return f"{ip}:{email}".lower()


def check_rate_limit(req: Request, email: str = "") -> None:
    now = time.time()
    key = _rate_limit_key(req, email)
    cutoff = now - RATE_LIMIT_WINDOW_S
    if key not in _rate:
        _rate[key] = []
    _rate[key] = [t for t in _rate[key] if t > cutoff]
    if len(_rate[key]) >= RATE_LIMIT_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts. Try again later.",
        )
    _rate[key].append(now)


# -----------------------------------------------------------------------------
# User store (SQLite via backend.db)
# -----------------------------------------------------------------------------
def _migrate_users_json_if_present() -> None:
    """One-time: if users.json exists and DB has no users, import from JSON."""
    users_file = Path(perfeto.PERFETO_DIR) / "users.json"
    if not users_file.exists():
        return
    existing = db.user_list_all()
    if existing:
        return
    try:
        data = perfeto.read_json(str(users_file))
        if isinstance(data, dict):
            db.user_migrate_from_json(data)
    except Exception:
        pass


def hash_password(password: str) -> str:
    raw = password.encode("utf-8")
    if len(raw) > 72:
        raw = raw[:72]
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    raw = plain.encode("utf-8")
    if len(raw) > 72:
        raw = raw[:72]
    try:
        return bcrypt.checkpw(raw, hashed.encode("utf-8"))
    except Exception:
        return False


DEFAULT_ADMIN_EMAIL = "admin@perfeto.local"
DEFAULT_ADMIN_PASSWORD = "Admin123!"


def setup_complete() -> bool:
    """True if at least one user exists (first-admin setup already done)."""
    return len(db.user_list_all()) > 0


def ensure_admin_user() -> None:
    """Seed default admin only when NOT in production. In production use one-time create-first-admin flow."""
    if os.environ.get("PERFETO_ENV") == "production":
        return
    _migrate_users_json_if_present()
    if db.user_get(DEFAULT_ADMIN_EMAIL):
        return
    db.user_create(DEFAULT_ADMIN_EMAIL, hash_password(DEFAULT_ADMIN_PASSWORD))


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    return db.user_get(email)


def create_user(
    email: str,
    password: str,
    *,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    gender: Optional[str] = None,
    phone: Optional[str] = None,
    avatar_url: Optional[str] = None,
) -> Dict[str, Any]:
    email = email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Invalid email")
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise HTTPException(status_code=400, detail="Password must contain letters and numbers")
    if db.user_get(email):
        raise HTTPException(status_code=400, detail="Registration failed. Please try a different email or sign in.")
    # Basic, optional profile fields – validated lightly and stored if present.
    first_name = (first_name or "").strip() or None
    last_name = (last_name or "").strip() or None
    gender = (gender or "").strip() or None
    phone = (phone or "").strip() or None
    avatar_url = (avatar_url or "").strip() or None
    if gender and gender.lower() not in {"male", "female", "other", "prefer_not_say"}:
        raise HTTPException(status_code=400, detail="Invalid gender value")
    if phone and len(phone) > 64:
        raise HTTPException(status_code=400, detail="Phone number is too long")
    db.user_create(
        email,
        hash_password(password),
        first_name=first_name,
        last_name=last_name,
        gender=gender,
        phone=phone,
        avatar_url=avatar_url,
    )
    return {
        "email": email,
        "first_name": first_name,
        "last_name": last_name,
        "gender": gender,
        "phone": phone,
        "avatar_url": avatar_url,
    }


def authenticate_user(email: str, password: str) -> Optional[Dict[str, Any]]:
    user = get_user_by_email(email)
    if not user:
        return None
    if not verify_password(password, user.get("hashed_password", "")):
        return None
    return {"email": user["email"]}


# -----------------------------------------------------------------------------
# JWT
# -----------------------------------------------------------------------------
def create_access_token(subject: str) -> str:
    from datetime import datetime, timezone, timedelta
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": subject, "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(subject: str) -> str:
    from datetime import datetime, timezone, timedelta
    expire = datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {"sub": subject, "exp": expire, "type": "refresh"}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[str]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload.get("sub")
    except JWTError:
        return None


def get_email_from_api_key(token: str) -> Optional[str]:
    """If token looks like an API key (perfeto_...), look up by hash and return user email."""
    if not token or not token.startswith("perfeto_"):
        return None
    key_hash = db.api_key_hash(token)
    return db.api_key_get_email_by_hash(key_hash)


ensure_admin_user()
