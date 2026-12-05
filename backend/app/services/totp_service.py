"""
PikVaidya AI — RFC 6238 TOTP Multi-Factor Authentication Service
===============================================================
Provides standard-library TOTP secret generation, otpauth:// URI creation,
constant-time 6-digit code verification (±30s clock skew tolerance), and
short-lived MFA challenge tokens for privileged accounts.
"""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import quote

import jwt

from app.core.config import settings


def generate_totp_secret(num_bytes: int = 20) -> str:
    """Generates a Base32-encoded TOTP secret (160-bit default)."""
    raw = secrets.token_bytes(num_bytes)
    return base64.b32encode(raw).decode("ascii").rstrip("=")


def _normalize_b32(secret: str) -> bytes:
    cleaned = secret.strip().replace(" ", "").upper()
    pad_len = (-len(cleaned)) % 8
    return base64.b32decode(cleaned + ("=" * pad_len), casefold=True)


def compute_totp_code(secret: str, for_time: Optional[int] = None, interval: int = 30, digits: int = 6) -> str:
    """Computes an RFC 6238 TOTP code using HMAC-SHA1."""
    key = _normalize_b32(secret)
    ts = int(time.time()) if for_time is None else int(for_time)
    counter = ts // interval
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**digits)
    return str(code_int).zfill(digits)


def verify_totp_code(secret: Optional[str], code: Optional[str], window: int = 1, interval: int = 30) -> bool:
    """Verifies a 6-digit TOTP code with ±window step tolerance using constant-time comparison."""
    if not secret or not code:
        return False
    cleaned_code = code.strip()
    if not cleaned_code.isdigit() or len(cleaned_code) != 6:
        return False
    now = int(time.time())
    try:
        for offset in range(-window, window + 1):
            expected = compute_totp_code(secret, for_time=now + (offset * interval), interval=interval)
            if hmac.compare_digest(expected, cleaned_code):
                return True
    except Exception:
        return False
    return False


def build_otpauth_uri(secret: str, account_email: str, issuer: str = "PikVaidya AI") -> str:
    """Builds an otpauth:// URI compatible with Google Authenticator / Authy."""
    label = f"{quote(issuer)}:{quote(account_email)}"
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"


def create_mfa_challenge_token(user_id: int) -> str:
    """Issues a short-lived (5 minute) JWT used strictly to complete MFA verification."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=5)
    payload = {"exp": expire, "sub": str(user_id), "type": "mfa_challenge"}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def verify_mfa_challenge_token(token: str) -> Optional[int]:
    """Validates an MFA challenge token and returns the user_id, or None if invalid/expired."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if payload.get("type") != "mfa_challenge":
            return None
        sub = payload.get("sub")
        return int(sub) if sub is not None else None
    except (jwt.PyJWTError, ValueError):
        return None
