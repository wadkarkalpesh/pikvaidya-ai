"""
PikVaidya AI — Automated Tests: RFC 6238 TOTP Multi-Factor Authentication
=========================================================================
Covers TOTP secret generation, enrollment (/mfa/setup, /mfa/enable),
email/password login MFA enforcement, Google OAuth MFA challenge completion
(/mfa/verify), disabling MFA (/mfa/disable), and log redaction.
"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import redact_sensitive_text
from app.core.security import get_password_hash
from app.models.user import User, UserRole
from app.services.totp_service import compute_totp_code


def test_totp_mfa_enrollment_login_and_disable(client: TestClient, db: Session):
    admin = User(
        name="MFA Admin",
        email="totp.admin@example.com",
        password_hash=get_password_hash("AdminPass123"),
        role=UserRole.ADMIN,
        is_active=True,
        is_verified=True,
    )
    db.add(admin)
    db.commit()

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "totp.admin@example.com", "password": "AdminPass123"},
    )
    assert login_res.status_code == 200
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # Setup TOTP
    setup = client.post("/api/v1/auth/mfa/setup", headers=headers)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    assert setup.json()["otpauth_uri"].startswith("otpauth://totp/")

    # Wrong code rejected
    bad_enable = client.post("/api/v1/auth/mfa/enable", headers=headers, json={"totp_code": "000000"})
    assert bad_enable.status_code == 400

    # Valid code enables MFA
    valid_code = compute_totp_code(secret)
    ok_enable = client.post("/api/v1/auth/mfa/enable", headers=headers, json={"totp_code": valid_code})
    assert ok_enable.status_code == 200
    assert ok_enable.json()["mfa_enabled"] is True

    # Login without totp_code is blocked (403)
    no_mfa = client.post(
        "/api/v1/auth/login",
        json={"email": "totp.admin@example.com", "password": "AdminPass123"},
    )
    assert no_mfa.status_code == 403

    # Login with wrong totp_code is rejected (401)
    bad_mfa = client.post(
        "/api/v1/auth/login",
        json={"email": "totp.admin@example.com", "password": "AdminPass123", "totp_code": "999999"},
    )
    assert bad_mfa.status_code == 401

    # Login with valid totp_code succeeds
    ok_mfa = client.post(
        "/api/v1/auth/login",
        json={"email": "totp.admin@example.com", "password": "AdminPass123", "totp_code": compute_totp_code(secret)},
    )
    assert ok_mfa.status_code == 200
    assert ok_mfa.json()["portal_redirect"] == "/admin"

    # Disable MFA requires password + valid TOTP
    bad_disable = client.post(
        "/api/v1/auth/mfa/disable",
        headers=headers,
        json={"password": "WrongPassword", "totp_code": compute_totp_code(secret)},
    )
    assert bad_disable.status_code == 401

    ok_disable = client.post(
        "/api/v1/auth/mfa/disable",
        headers=headers,
        json={"password": "AdminPass123", "totp_code": compute_totp_code(secret)},
    )
    assert ok_disable.status_code == 200
    assert ok_disable.json()["mfa_enabled"] is False


def test_google_oauth_mfa_challenge_flow(client: TestClient, db: Session, monkeypatch):
    client_id = "test-mfa-client.apps.googleusercontent.com"
    redirect_uri = "http://localhost:5173/auth/google/callback"
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", client_id)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-mfa-secret")
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", redirect_uri)

    tech = User(
        name="Tech Engineer",
        email="tech.mfa@example.com",
        password_hash=get_password_hash("TechPass123"),
        role=UserRole.AI_ENGINEER,
        is_active=True,
        is_verified=True,
    )
    db.add(tech)
    db.commit()

    tok = client.post(
        "/api/v1/auth/login",
        json={"email": "tech.mfa@example.com", "password": "TechPass123"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}
    secret = client.post("/api/v1/auth/mfa/setup", headers=headers).json()["secret"]
    client.post("/api/v1/auth/mfa/enable", headers=headers, json={"totp_code": compute_totp_code(secret)})

    async def _fake_exchange(code: str, code_verifier: str, redirect_uri: str):
        return {"id_token": "mock.tech.id_token"}

    def _fake_verify(id_token_str: str, _request, audience: str = None):
        return {
            "iss": "https://accounts.google.com",
            "aud": client_id,
            "sub": "google-tech-sub-1",
            "email": "tech.mfa@example.com",
            "email_verified": True,
        }

    monkeypatch.setattr("app.api.routes.auth.exchange_code_for_tokens", _fake_exchange)
    monkeypatch.setattr("app.services.google_oauth_service.google_id_token.verify_oauth2_token", _fake_verify)

    start = client.get("/api/v1/auth/google/login").json()
    cb = client.post(
        "/api/v1/auth/google/callback",
        json={"code": "c-tech", "state": start["state"], "redirect_uri": redirect_uri},
    )
    assert cb.status_code == 200
    cb_data = cb.json()
    assert cb_data["mfa_required"] is True
    assert cb_data["access_token"] == ""
    challenge_token = cb_data["mfa_challenge_token"]
    assert challenge_token

    # Verify challenge with valid TOTP code issues real tokens & /technical redirect
    verify_res = client.post(
        "/api/v1/auth/mfa/verify",
        json={"mfa_challenge_token": challenge_token, "totp_code": compute_totp_code(secret)},
    )
    assert verify_res.status_code == 200
    verified = verify_res.json()
    assert verified["mfa_required"] is False
    assert verified["portal_redirect"] == "/technical"
    assert len(verified["access_token"]) > 20
    assert "pikvaidya_refresh_token" in verify_res.cookies

    scrubbed = redact_sensitive_text(f"mfa_secret={secret} totp_code=123456 mfa_challenge_token={challenge_token}")
    assert secret not in scrubbed
    assert "123456" not in scrubbed
    assert challenge_token not in scrubbed
