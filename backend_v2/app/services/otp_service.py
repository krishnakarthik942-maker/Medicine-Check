"""Provider-independent Mobile OTP authentication service (India +91 default)."""

import hashlib
import hmac
import logging
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
from fastapi import HTTPException, status

from app.authentication.security import create_user_token
from app.config import (
    JWT_SECRET,
    OTP_MAX_ATTEMPTS,
    OTP_RESEND_COOLDOWN_SECONDS,
    OTP_TTL_SECONDS,
    SMS_WEBHOOK_TOKEN,
    SMS_WEBHOOK_URL,
    USER_JWT_EXPIRE_MINUTES,
)
from app.database import get_connection

logger = logging.getLogger("medicine_check.otp")


def normalize_indian_phone(raw_phone: str) -> str:
    """Validate and normalize Indian mobile numbers to +91XXXXXXXXXX."""
    digits = re.sub(r"[\s\-\(\)]", "", (raw_phone or "").strip())
    if digits.startswith("+91"):
        core = digits[3:]
    elif digits.startswith("91") and len(digits) == 12:
        core = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        core = digits[1:]
    else:
        core = digits
    if not re.fullmatch(r"[6-9]\d{9}", core):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a valid 10-digit Indian mobile number (with optional +91).",
        )
    return f"+91{core}"


def mask_phone(phone_e164: str) -> str:
    if len(phone_e164) >= 6:
        return f"{phone_e164[:3]} ******{phone_e164[-4:]}"
    return "******"


def _hash_otp(otp: str) -> str:
    salt = secrets.token_hex(8)
    digest = hmac.new(JWT_SECRET.encode("utf-8"), f"{salt}:{otp}".encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{salt}${digest}"


def _verify_otp_hash(otp: str, stored_hash: str) -> bool:
    if "$" not in stored_hash:
        return False
    salt, expected = stored_hash.split("$", 1)
    candidate = hmac.new(JWT_SECRET.encode("utf-8"), f"{salt}:{otp}".encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(candidate, expected)


class OTPProvider:
    name: str = "base"

    def send_otp(self, phone_e164: str, otp: str, ttl_seconds: int) -> Dict[str, Any]:
        raise NotImplementedError


class DevConsoleOTPProvider(OTPProvider):
    """Explicitly development-only OTP delivery (blocked when APP_ENV=production)."""

    name = "dev_console"

    def send_otp(self, phone_e164: str, otp: str, ttl_seconds: int) -> Dict[str, Any]:
        app_env = (os.getenv("APP_ENV") or "development").strip().lower()
        dev_enabled = (os.getenv("OTP_DEV_MODE") or "false").strip().lower() == "true"
        if app_env == "production" or not dev_enabled:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Real SMS provider is required in this environment (development OTP mode is disabled).",
            )
        # Log ONLY when explicitly running in local development mode; never returned in HTTP response!
        print(f"[DEV-MODE OTP ONLY — NOT REAL SMS] Mobile={mask_phone(phone_e164)} | Code={otp} | Valid={ttl_seconds}s")
        return {
            "delivered": False,
            "delivery_mode": "development_local",
            "message": "Development testing OTP generated on server terminal (real SMS delivery is inactive).",
        }


class WebhookSMSProvider(OTPProvider):
    """Provider-independent HTTP SMS webhook client (configured via SMS_WEBHOOK_URL & SMS_WEBHOOK_TOKEN)."""

    name = "sms_webhook"

    def send_otp(self, phone_e164: str, otp: str, ttl_seconds: int) -> Dict[str, Any]:
        url = os.getenv("SMS_WEBHOOK_URL", SMS_WEBHOOK_URL).strip()
        tok = os.getenv("SMS_WEBHOOK_TOKEN", SMS_WEBHOOK_TOKEN).strip()
        if not url:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="SMS_WEBHOOK_URL is not configured.",
            )
        headers = {"Content-Type": "application/json"}
        if tok:
            headers["Authorization"] = f"Bearer {tok}"
        resp = httpx.post(
            url,
            json={
                "to": phone_e164,
                "message": f"Your Medicine-Check verification code is {otp}. Valid for {ttl_seconds // 60} minutes.",
                "channel": "sms",
            },
            headers=headers,
            timeout=10.0,
        )
        if resp.status_code >= 400:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="SMS provider rejected delivery request")
        return {
            "delivered": True,
            "delivery_mode": "sms_provider",
            "message": "Verification OTP sent to your mobile number.",
        }


def resolve_otp_provider() -> OTPProvider:
    app_env = (os.getenv("APP_ENV") or "development").strip().lower()
    prov = (os.getenv("SMS_PROVIDER") or "dev_console").strip().lower()
    if prov == "webhook":
        return WebhookSMSProvider()
    if app_env == "production":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Production mode cannot use development OTP delivery. Configure SMS_PROVIDER.",
        )
    return DevConsoleOTPProvider()


def request_otp_challenge(
    db_path: Path,
    raw_phone: str,
    client_ip: str = "unknown",
    provider: Optional[OTPProvider] = None,
) -> Dict[str, Any]:
    phone_e164 = normalize_indian_phone(raw_phone)
    now = datetime.now(timezone.utc)
    window_start = (now - timedelta(minutes=15)).isoformat()
    active_provider = provider or resolve_otp_provider()

    with get_connection(db_path) as conn:
        # 1. Cooldown check against latest challenge for this phone
        latest = conn.execute(
            "SELECT resend_available_at FROM otp_challenges WHERE phone_e164 = ? ORDER BY id DESC LIMIT 1",
            (phone_e164,),
        ).fetchone()
        if latest:
            resend_dt = datetime.fromisoformat(latest["resend_available_at"])
            if now < resend_dt:
                wait_s = max(1, int((resend_dt - now).total_seconds()))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Please wait {wait_s} seconds before requesting another OTP.",
                )

        # 2. Abuse rate limit per phone & per IP (max 5 challenges per 15 minutes)
        phone_cnt = int(
            conn.execute(
                "SELECT COUNT(*) FROM otp_challenges WHERE phone_e164 = ? AND created_at >= ?",
                (phone_e164, window_start),
            ).fetchone()[0]
        )
        ip_cnt = int(
            conn.execute(
                "SELECT COUNT(*) FROM otp_challenges WHERE client_ip = ? AND created_at >= ?",
                (client_ip, window_start),
            ).fetchone()[0]
        )
        if phone_cnt >= 5 or ip_cnt >= 15:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="OTP request rate limit exceeded. Please try again later.",
            )

        otp_code = f"{secrets.randbelow(1000000):06d}"
        otp_hash = _hash_otp(otp_code)
        challenge_id = f"otp-{secrets.token_hex(12)}"
        expires_at = (now + timedelta(seconds=OTP_TTL_SECONDS)).isoformat()
        resend_at = (now + timedelta(seconds=OTP_RESEND_COOLDOWN_SECONDS)).isoformat()

        conn.execute(
            """
            INSERT INTO otp_challenges
            (challenge_id, phone_e164, otp_hash, expires_at, resend_available_at, attempts_left, client_ip, provider_name, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                challenge_id,
                phone_e164,
                otp_hash,
                expires_at,
                resend_at,
                OTP_MAX_ATTEMPTS,
                client_ip,
                active_provider.name,
                now.isoformat(),
            ),
        )
        conn.commit()

    delivery_info = active_provider.send_otp(phone_e164, otp_code, OTP_TTL_SECONDS)
    return {
        "challenge_id": challenge_id,
        "phone_masked": mask_phone(phone_e164),
        "expires_in_seconds": OTP_TTL_SECONDS,
        "resend_after_seconds": OTP_RESEND_COOLDOWN_SECONDS,
        "delivery_mode": delivery_info["delivery_mode"],
        "real_sms_delivered": bool(delivery_info["delivered"]),
        "message": delivery_info["message"],
    }


def verify_otp_challenge(
    db_path: Path,
    raw_phone: str,
    otp_code: str,
    challenge_id: Optional[str] = None,
) -> Dict[str, Any]:
    phone_e164 = normalize_indian_phone(raw_phone)
    otp_clean = re.sub(r"\s+", "", (otp_code or "").strip())
    if not re.fullmatch(r"\d{6}", otp_clean):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please enter the 6-digit OTP.")

    now = datetime.now(timezone.utc)
    with get_connection(db_path) as conn:
        if challenge_id:
            ch = conn.execute(
                "SELECT * FROM otp_challenges WHERE challenge_id = ? AND phone_e164 = ?",
                (challenge_id, phone_e164),
            ).fetchone()
        else:
            ch = conn.execute(
                "SELECT * FROM otp_challenges WHERE phone_e164 = ? ORDER BY id DESC LIMIT 1",
                (phone_e164,),
            ).fetchone()

        if not ch:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active OTP challenge found. Request a new OTP.")
        if ch["used_at"] is not None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This OTP has already been used. Request a new OTP.")
        if int(ch["attempts_left"]) <= 0:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Maximum verification attempts exceeded. Request a new OTP.")
        if now > datetime.fromisoformat(ch["expires_at"]):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP has expired. Please request a new OTP.")

        if not _verify_otp_hash(otp_clean, ch["otp_hash"]):
            remaining = int(ch["attempts_left"]) - 1
            conn.execute("UPDATE otp_challenges SET attempts_left = ? WHERE id = ?", (remaining, ch["id"]))
            conn.commit()
            if remaining <= 0:
                raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Incorrect OTP. Maximum attempts reached; request a new OTP.")
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid OTP. {remaining} attempt(s) remaining.")

        # Mark challenge as single-use consumed
        conn.execute("UPDATE otp_challenges SET used_at = ? WHERE id = ?", (now.isoformat(), ch["id"]))

        user_row = conn.execute("SELECT * FROM users WHERE phone_e164 = ?", (phone_e164,)).fetchone()
        is_new_user = False
        if not user_row:
            is_new_user = True
            cur = conn.execute(
                "INSERT INTO users (phone_e164, display_name, created_at, last_login_at) VALUES (?, '', ?, ?)",
                (phone_e164, now.isoformat(), now.isoformat()),
            )
            user_id = int(cur.lastrowid)
            display_name = ""
            retention_days = 90
        else:
            user_id = int(user_row["id"])
            display_name = user_row["display_name"] or ""
            retention_days = int(user_row["retention_days"] or 90)
            conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now.isoformat(), user_id))

        conn.execute(
            "INSERT INTO audit_logs (actor, action, target_type, target_id, details, outcome, created_at) VALUES (?, 'USER_OTP_LOGIN', 'user', ?, ?, 'SUCCESS', ?)",
            (f"user:{user_id}", str(user_id), f"new={is_new_user}", now.isoformat()),
        )
        conn.commit()

    token = create_user_token(user_id=user_id, phone_e164=phone_e164, db_path=db_path)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": USER_JWT_EXPIRE_MINUTES,
        "is_new_user": is_new_user,
        "user": {
            "id": user_id,
            "phone_e164": phone_e164,
            "phone_masked": mask_phone(phone_e164),
            "display_name": display_name,
            "retention_days": retention_days,
        },
    }
