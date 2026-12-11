"""Normal-user mobile OTP authentication routes."""

from typing import Any, Dict

from fastapi import APIRouter, Depends, Request

from app.authentication.security import require_user, revoke_token
from app.config import get_db_path
from app.schemas.user import SendOTPRequest, VerifyOTPRequest
from app.services.otp_service import request_otp_challenge, verify_otp_challenge

router = APIRouter(prefix="/api/auth", tags=["user-auth"])


@router.post("/otp/send")
def send_otp_endpoint(req: SendOTPRequest, request: Request) -> Dict[str, Any]:
    client_ip = request.client.host if request.client else "unknown"
    return request_otp_challenge(get_db_path(), req.phone, client_ip=client_ip)


@router.post("/otp/verify")
def verify_otp_endpoint(req: VerifyOTPRequest) -> Dict[str, Any]:
    return verify_otp_challenge(get_db_path(), req.phone, req.otp, challenge_id=req.challenge_id)


@router.post("/logout")
def user_logout_endpoint(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    revoke_token(user.get("jti"), role="user", db_path=get_db_path())
    return {"logged_out": True}
