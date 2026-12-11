"""Pydantic schemas for normal-user OTP authentication and private user profile/history."""

from typing import Optional
from pydantic import BaseModel, Field


class SendOTPRequest(BaseModel):
    phone: str = Field(..., min_length=10, max_length=20)


class VerifyOTPRequest(BaseModel):
    phone: str = Field(..., min_length=10, max_length=20)
    otp: str = Field(..., min_length=4, max_length=10)
    challenge_id: Optional[str] = None


class UserProfileUpdateRequest(BaseModel):
    display_name: Optional[str] = Field(None, max_length=80)
    retention_days: Optional[int] = Field(None, ge=1, le=365)
