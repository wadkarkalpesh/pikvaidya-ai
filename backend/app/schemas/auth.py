from typing import Optional
from pydantic import BaseModel, EmailStr, Field


class Token(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    role: Optional[str] = None
    portal_redirect: Optional[str] = None
    mfa_required: bool = False
    mfa_challenge_token: Optional[str] = None


class TokenPayload(BaseModel):
    sub: Optional[str] = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=8)
    new_password: str = Field(..., min_length=6)


class GoogleStatusResponse(BaseModel):
    enabled: bool
    redirect_uri: str


class GoogleAuthStartResponse(BaseModel):
    authorization_url: str
    state: str
    expires_in: int = 600


class GoogleCallbackRequest(BaseModel):
    code: Optional[str] = None
    state: Optional[str] = None
    redirect_uri: Optional[str] = None
    error: Optional[str] = None
    error_description: Optional[str] = None


class MFASetupResponse(BaseModel):
    secret: str
    otpauth_uri: str


class MFACodeRequest(BaseModel):
    totp_code: str = Field(..., min_length=6, max_length=8)


class MFADisableRequest(BaseModel):
    password: Optional[str] = None
    totp_code: str = Field(..., min_length=6, max_length=8)


class MFAVerifyChallengeRequest(BaseModel):
    mfa_challenge_token: str = Field(..., min_length=16)
    totp_code: str = Field(..., min_length=6, max_length=8)
