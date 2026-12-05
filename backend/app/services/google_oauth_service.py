"""
PikVaidya AI — Google OAuth 2.0 / OpenID Connect Service
=======================================================
Implements Authorization Code Flow with PKCE (S256), strict redirect-URI
allowlisting, CSRF state token generation, and server-side Google ID token
verification via `google-auth`.
"""

import base64
import hashlib
import logging
import secrets
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException, status
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from app.core.config import settings
from app.models.user import UserRole, ADMIN_PORTAL_ROLES, TECHNICAL_PORTAL_ROLES

logger = logging.getLogger(__name__)

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
VALID_GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


def is_google_oauth_configured() -> bool:
    return bool(
        settings.GOOGLE_CLIENT_ID
        and settings.GOOGLE_CLIENT_ID.strip()
        and settings.GOOGLE_CLIENT_SECRET
        and settings.GOOGLE_CLIENT_SECRET.strip()
    )


def validate_redirect_uri(redirect_uri: Optional[str]) -> str:
    """Validates redirect_uri against the configured allowlist to prevent open-redirect attacks."""
    target = (redirect_uri or settings.GOOGLE_REDIRECT_URI).strip()
    allowed = {uri.strip().rstrip("/") for uri in settings.GOOGLE_ALLOWED_REDIRECT_URIS}
    if target.rstrip("/") not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unauthorized OAuth redirect_uri.",
        )
    return target


def generate_pkce_pair() -> Tuple[str, str]:
    """Generates a PKCE (code_verifier, code_challenge) pair using S256."""
    code_verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return code_verifier, code_challenge


def build_authorization_url(state: str, code_challenge: str, redirect_uri: str) -> str:
    """Constructs the Google OIDC Authorization Code + PKCE URL."""
    if not is_google_oauth_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Sign-In is not configured on this server.",
        )
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}"


async def exchange_code_for_tokens(
    code: str,
    code_verifier: str,
    redirect_uri: str,
) -> Dict[str, Any]:
    """Exchanges an authorization code and PKCE verifier for Google OAuth tokens."""
    if not is_google_oauth_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Sign-In is not configured on this server.",
        )

    payload = {
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
        "grant_type": "authorization_code",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                GOOGLE_TOKEN_ENDPOINT,
                data=payload,
                headers={"Accept": "application/json"},
            )
    except httpx.HTTPError as exc:
        logger.warning("Google token exchange network failure: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to reach Google authentication servers. Please try again.",
        )

    if resp.status_code != 200:
        logger.warning("Google token exchange rejected with HTTP %s", resp.status_code)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google authorization code exchange failed or expired.",
        )

    data = resp.json()
    if not isinstance(data, dict) or not data.get("id_token"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google token response did not include an ID token.",
        )
    return data


def verify_google_id_token(id_token_str: str) -> Dict[str, Any]:
    """Verifies Google ID token signature, issuer, audience, expiration, and verified email."""
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Sign-In is not configured on this server.",
        )
    try:
        claims = google_id_token.verify_oauth2_token(
            id_token_str,
            google_requests.Request(),
            audience=settings.GOOGLE_CLIENT_ID,
        )
    except ValueError as exc:
        logger.warning("Google ID token validation failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google ID token.",
        )
    except Exception as exc:
        logger.warning("Google ID token verification error: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to verify Google ID token.",
        )

    iss = claims.get("iss")
    aud = claims.get("aud")
    sub = claims.get("sub")
    email = claims.get("email")
    email_verified = claims.get("email_verified")

    if iss not in VALID_GOOGLE_ISSUERS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Untrusted Google token issuer.",
        )
    if aud != settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google token audience mismatch.",
        )
    if not sub or not email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google ID token missing required identity claims.",
        )
    if email_verified is not True:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Google account email must be verified before signing in.",
        )

    return {
        "sub": str(sub),
        "email": str(email).strip().lower(),
        "name": str(claims.get("name") or email.split("@")[0]).strip()[:255],
        "email_verified": True,
    }


def portal_redirect_for_role(role: UserRole) -> str:
    """Returns the authorized portal route for a user's role."""
    if role in ADMIN_PORTAL_ROLES:
        return "/admin"
    if role in TECHNICAL_PORTAL_ROLES:
        return "/technical"
    return "/"
