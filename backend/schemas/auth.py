from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.models.enums import IdDocType, Role
from app.schemas.common import ORMModel


class OTPRequest(BaseModel):
    identifier: str = Field(min_length=5, max_length=255, description="Phone number or email")


class OTPRequestResult(BaseModel):
    identifier: str
    channel: str
    expires_in_seconds: int
    debug_otp: Optional[str] = None


class VerifyOTPRequest(BaseModel):
    identifier: str = Field(min_length=5, max_length=255)
    code: str = Field(min_length=4, max_length=10, pattern=r"^\d+$")
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120, description="Required when creating a new account")
    role: Role = Field(default=Role.user, description="user or provider (new accounts only)")

    @field_validator("role")
    @classmethod
    def no_admin_signup(cls, v: Role) -> Role:
        if v == Role.admin:
            raise ValueError("Cannot sign up as admin")
        return v

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, v):
        return v.strip() if v else v


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(ORMModel):
    id: int
    full_name: str
    email: Optional[str]
    phone: Optional[str]
    role: str
    is_verified: bool
    college_email: Optional[str] = None
    college_email_verified: bool
    id_verification_status: str
    is_premium: bool = False
    has_profile: bool = False
    created_at: datetime


class AuthResult(BaseModel):
    user: UserOut
    tokens: TokenPair
    is_new_user: bool


class LinkConfirm(BaseModel):
    identifier: str
    code: str = Field(pattern=r"^\d+$", min_length=4, max_length=10)


class CollegeEmailRequest(BaseModel):
    email: str = Field(max_length=255)


class IdDocumentOut(ORMModel):
    id: int
    doc_type: str
    status: str
    rejection_reason: Optional[str]
    created_at: datetime


class UpdateMe(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)


class DeviceRegister(BaseModel):
    token: str = Field(min_length=20, max_length=512)
    platform: str = Field(default="android", pattern="^(android|ios|web)$")
