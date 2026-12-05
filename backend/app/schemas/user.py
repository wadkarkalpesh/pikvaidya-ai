import re
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, ConfigDict, Field, computed_field, field_validator
from app.models.user import UserRole


_COMMON_WEAK_PASSWORDS = {"123456", "12345678", "password", "qwerty", "abcdef", "admin123", "pikvaidya"}


def _validate_strong_password(v: str) -> str:
    if len(v) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    if v.strip().lower() in _COMMON_WEAK_PASSWORDS:
        raise ValueError("Password is too weak or commonly used. Please choose a stronger password.")
    return v


def _validate_indian_mobile(v: Optional[str]) -> Optional[str]:
    if v is None or v.strip() == "":
        return None
    cleaned = re.sub(r"[\s\-]", "", v.strip())
    if cleaned.startswith("+91"):
        cleaned = cleaned[3:]
    if not re.fullmatch(r"[6-9]\d{9}", cleaned):
        raise ValueError("Mobile number must be a valid 10-digit Indian mobile number.")
    return cleaned


class UserBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    email: EmailStr
    mobile_number: Optional[str] = Field(None, max_length=20)
    preferred_language: str = Field(default="en", max_length=10)
    role: UserRole = UserRole.FARMER


class UserCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    email: EmailStr
    mobile_number: Optional[str] = Field(None, max_length=20)
    password: str = Field(..., min_length=6)
    preferred_language: str = Field(default="en", max_length=10)

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return _validate_strong_password(v)

    @field_validator("mobile_number")
    @classmethod
    def check_mobile(cls, v: Optional[str]) -> Optional[str]:
        return _validate_indian_mobile(v)


class UserUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    mobile_number: Optional[str] = Field(None, max_length=20)
    preferred_language: Optional[str] = Field(None, max_length=10)
    password: Optional[str] = Field(None, min_length=6)


class FarmerProfileUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    mobile_number: Optional[str] = Field(None, max_length=20)
    preferred_language: Optional[str] = Field(None, max_length=10)


class UserResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    mobile_number: Optional[str] = None
    preferred_language: str
    role: UserRole
    is_active: bool
    is_verified: bool = False
    auth_provider: str = "local"
    mfa_enabled: bool = False
    google_linked_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def google_linked(self) -> bool:
        return self.google_linked_at is not None or "google" in (self.auth_provider or "")

    model_config = ConfigDict(from_attributes=True)
