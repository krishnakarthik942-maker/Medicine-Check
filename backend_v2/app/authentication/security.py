"""Authentication, Special Admin Access Key, DB-backed user/admin sessions, rate limiting, and RBAC."""

import hmac
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import JWT_ALGORITHM, JWT_EXPIRE_MINUTES, JWT_SECRET, USER_JWT_EXPIRE_MINUTES, get_admin_access_key, get_db_path
from app.database import get_connection

security = HTTPBearer(auto_error=False)

_FAILED_LOGINS: Dict[str, List[float]] = {}
_RATE_WINDOW_SEC = 300.0
_MAX_FAILED_ATTEMPTS = 5
_REVOKED_JTIS: Set[str] = set()


def check_rate_limit(key: str) -> None:
    now = time.time()
    recent = [t for t in _FAILED_LOGINS.get(key, []) if now - t < _RATE_WINDOW_SEC]
    _FAILED_LOGINS[key] = recent
    if len(recent) >= _MAX_FAILED_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please wait 5 minutes before trying again.",
        )


def record_failed_login(key: str) -> None:
    now = time.time()
    recent = [t for t in _FAILED_LOGINS.get(key, []) if now - t < _RATE_WINDOW_SEC]
    recent.append(now)
    _FAILED_LOGINS[key] = recent


def clear_failed_logins(key: str) -> None:
    _FAILED_LOGINS.pop(key, None)


def verify_access_key(provided_key: str) -> bool:
    configured = get_admin_access_key()
    if not configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin access key is not configured on the backend server (set ADMIN_ACCESS_KEY).",
        )
    return hmac.compare_digest((provided_key or "").strip(), configured)


def create_access_token(username: str, role: str = "admin", admin_id: Optional[int] = None, db_path: Optional[Path] = None) -> str:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=JWT_EXPIRE_MINUTES)
    jti = secrets.token_hex(12)
    payload = {
        "sub": username,
        "role": role,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
    target_db = Path(db_path) if db_path else get_db_path()
    try:
        with get_connection(target_db) as conn:
            conn.execute(
                "INSERT INTO admin_sessions (admin_id, username, jti, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
                (admin_id, username, jti, exp.isoformat(), now.isoformat()),
            )
            conn.commit()
    except Exception:
        pass
    return token


def create_user_token(user_id: int, phone_e164: str, db_path: Optional[Path] = None) -> str:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=USER_JWT_EXPIRE_MINUTES)
    jti = secrets.token_hex(12)
    payload = {
        "sub": str(user_id),
        "phone": phone_e164,
        "role": "user",
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
    target_db = Path(db_path) if db_path else get_db_path()
    with get_connection(target_db) as conn:
        conn.execute(
            "INSERT INTO user_sessions (user_id, jti, expires_at, created_at) VALUES (?, ?, ?, ?)",
            (user_id, jti, exp.isoformat(), now.isoformat()),
        )
        conn.commit()
    return token


def revoke_token(jti: Optional[str], role: str = "admin", db_path: Optional[Path] = None) -> None:
    if not jti:
        return
    _REVOKED_JTIS.add(jti)
    now = datetime.now(timezone.utc).isoformat()
    target_db = Path(db_path) if db_path else get_db_path()
    table = "admin_sessions" if role == "admin" else "user_sessions"
    try:
        with get_connection(target_db) as conn:
            conn.execute(f"UPDATE {table} SET revoked_at = ? WHERE jti = ?", (now, jti))
            conn.commit()
    except Exception:
        pass


def require_admin(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> Dict[str, Any]:
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication token")
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token")

    jti = payload.get("jti")
    if jti in _REVOKED_JTIS:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has been logged out")
    if payload.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required")

    with get_connection(get_db_path()) as conn:
        sess = conn.execute("SELECT revoked_at FROM admin_sessions WHERE jti = ?", (jti,)).fetchone()
        if sess and sess["revoked_at"]:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has been logged out")
    return payload


def _resolve_user_from_token(token_str: str) -> Dict[str, Any]:
    try:
        payload = jwt.decode(token_str, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User session expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user token")

    if payload.get("role") != "user":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User session token required")

    jti = payload.get("jti")
    if jti in _REVOKED_JTIS:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User session logged out")

    user_id = int(payload.get("sub") or 0)
    with get_connection(get_db_path()) as conn:
        sess = conn.execute("SELECT revoked_at, expires_at FROM user_sessions WHERE jti = ?", (jti,)).fetchone()
        if not sess or sess["revoked_at"]:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User session is invalid or logged out")
        exp_dt = datetime.fromisoformat(sess["expires_at"])
        if exp_dt <= datetime.now(timezone.utc):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User session expired")
        user_row = conn.execute(
            "SELECT id, phone_e164, display_name, retention_days, is_active FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if not user_row or not user_row["is_active"]:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive or missing")

    return {
        "id": int(user_row["id"]),
        "phone_e164": user_row["phone_e164"],
        "display_name": user_row["display_name"] or "",
        "retention_days": int(user_row["retention_days"] or 90),
        "jti": jti,
        "role": "user",
    }


def require_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> Dict[str, Any]:
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in with your mobile number to continue")
    return _resolve_user_from_token(credentials.credentials)


def get_optional_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> Optional[Dict[str, Any]]:
    if not credentials or not credentials.credentials:
        return None
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        if payload.get("role") != "user":
            return None
        return _resolve_user_from_token(credentials.credentials)
    except Exception:
        return None
