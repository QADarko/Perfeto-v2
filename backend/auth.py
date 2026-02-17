"""
Secure authentication: password hashing (bcrypt), JWT tokens, rate limiting.
Designed for Principal Engineer standards: no plaintext passwords, short-lived tokens.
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

# -----------------------------------------------------------------------------
# Config (use env in production)
# -----------------------------------------------------------------------------
_DEFAULT_SECRET = "change-me-in-production-use-env"
SECRET_KEY = os.environ.get("PERFETO_SECRET_KEY") or _DEFAULT_SECRET
ALGORITHM = "HS256"

# Fail-fast in production if secret is still default (secure-by-default)
if os.environ.get("PERFETO_ENV") == "production" and SECRET_KEY == _DEFAULT_SECRET:
    raise RuntimeError(
        "PERFETO_SECRET_KEY must be set when PERFETO_ENV=production. "
        "Refusing to start with default secret."
    )
ACCESS_TOKEN_EXPIRE_MINUTES = 60
# Rate limit: max attempts per window per identifier (IP + email for login)
RATE_LIMIT_WINDOW_S = 900  # 15 min
RATE_LIMIT_MAX_ATTEMPTS = 10

# In-memory rate limit: (key -> list of attempt timestamps). In production use Redis.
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
# User store (JSON file under .perfeto)
# -----------------------------------------------------------------------------
USERS_FILE = Path(perfeto.PERFETO_DIR) / "users.json"


def _load_users() -> Dict[str, Dict[str, Any]]:
    if not USERS_FILE.exists():
        return {}
    try:
        data = perfeto.read_json(str(USERS_FILE))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_users(users: Dict[str, Dict[str, Any]]) -> None:
    USERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    perfeto.write_json(str(USERS_FILE), users)


def hash_password(password: str) -> str:
    # bcrypt limit is 72 bytes; truncate to avoid ValueError on long passwords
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


# Default admin for initial access (change password after first login in production)
DEFAULT_ADMIN_EMAIL = "admin@perfeto.local"
DEFAULT_ADMIN_PASSWORD = "Admin123!"


def ensure_admin_user() -> None:
    """Create default admin user if no users exist (e.g. first run)."""
    users = _load_users()
    if users:
        return
    users[DEFAULT_ADMIN_EMAIL] = {
        "email": DEFAULT_ADMIN_EMAIL,
        "hashed_password": hash_password(DEFAULT_ADMIN_PASSWORD),
    }
    _save_users(users)


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    users = _load_users()
    key = email.strip().lower()
    return users.get(key)


def create_user(email: str, password: str) -> Dict[str, Any]:
    email = email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Invalid email")
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise HTTPException(status_code=400, detail="Password must contain letters and numbers")
    users = _load_users()
    if email in users:
        raise HTTPException(status_code=400, detail="Email already registered")
    users[email] = {
        "email": email,
        "hashed_password": hash_password(password),
    }
    _save_users(users)
    return {"email": email}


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


def decode_token(token: str) -> Optional[str]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload.get("sub")
    except JWTError:
        return None


# Ensure default admin exists when auth module is loaded
ensure_admin_user()
