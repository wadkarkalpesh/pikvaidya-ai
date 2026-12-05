"""
PikVaidya AI — Automated Tests: Google OAuth 2.0 / OIDC & Security
===================================================================
Covers PKCE + CSRF state validation, ID token verification (issuer, audience,
signature/expiration, verified email), first-time registration, account linking,
duplicate prevention, RBAC portal restrictions, MFA guard, unlink safety,
logout/revocation, and local email/password coexistence.
"""

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import redact_sensitive_text
from app.core.security import get_password_hash, hash_token
from app.models.auth_tokens import OAuthStateToken
from app.models.user import User, UserRole


TEST_CLIENT_ID = "test-google-client-id.apps.googleusercontent.com"
TEST_CLIENT_SECRET = "test-google-client-secret-value"
TEST_REDIRECT_URI = "http://localhost:5173/auth/google/callback"


def _configure_google(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", TEST_CLIENT_ID)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", TEST_CLIENT_SECRET)
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", TEST_REDIRECT_URI)
    monkeypatch.setattr(settings, "PRIVILEGED_MFA_REQUIRED", False)


def _mock_google_exchange_and_claims(monkeypatch, claims: dict):
    async def _fake_exchange(code: str, code_verifier: str, redirect_uri: str):
        assert code
        assert len(code_verifier) >= 43
        assert redirect_uri == TEST_REDIRECT_URI
        return {"id_token": "mock.google.id_token", "access_token": "mock.google.access"}

    def _fake_verify(id_token_str: str, _request, audience: str = None):
        assert id_token_str == "mock.google.id_token"
        assert audience == TEST_CLIENT_ID
        return claims

    monkeypatch.setattr(
        "app.api.routes.auth.exchange_code_for_tokens",
        _fake_exchange,
    )
    monkeypatch.setattr(
        "app.services.google_oauth_service.google_id_token.verify_oauth2_token",
        _fake_verify,
    )


def test_google_status_never_leaks_secret(client: TestClient, monkeypatch):
    _configure_google(monkeypatch)
    res = client.get("/api/v1/auth/google/status")
    assert res.status_code == 200
    body = res.json()
    assert body["enabled"] is True
    assert body["redirect_uri"] == TEST_REDIRECT_URI
    assert TEST_CLIENT_SECRET not in res.text


def test_google_login_url_uses_pkce_and_rejects_unauthorized_redirect(client: TestClient, monkeypatch):
    _configure_google(monkeypatch)

    bad = client.get("/api/v1/auth/google/login", params={"redirect_uri": "https://evil.example/cb"})
    assert bad.status_code == 400
    assert "unauthorized" in bad.json()["detail"].lower()

    ok = client.get("/api/v1/auth/google/login", params={"redirect_uri": TEST_REDIRECT_URI})
    assert ok.status_code == 200
    data = ok.json()
    parsed = urlparse(data["authorization_url"])
    qs = parse_qs(parsed.query)
    assert parsed.netloc == "accounts.google.com"
    assert qs["code_challenge_method"] == ["S256"]
    assert len(qs["code_challenge"][0]) >= 43
    assert qs["state"][0] == data["state"]
    assert qs["redirect_uri"][0] == TEST_REDIRECT_URI


def test_first_time_google_registration_and_existing_login_no_duplicates(
    client: TestClient, db: Session, monkeypatch
):
    _configure_google(monkeypatch)
    _mock_google_exchange_and_claims(
        monkeypatch,
        {
            "iss": "https://accounts.google.com",
            "aud": TEST_CLIENT_ID,
            "sub": "google-sub-farmer-001",
            "email": "ramesh.google@example.com",
            "email_verified": True,
            "name": "Ramesh Google",
        },
    )

    start1 = client.get("/api/v1/auth/google/login").json()
    cb1 = client.post(
        "/api/v1/auth/google/callback",
        json={"code": "auth-code-1", "state": start1["state"], "redirect_uri": TEST_REDIRECT_URI},
    )
    assert cb1.status_code == 200
    tok1 = cb1.json()
    assert tok1["role"] == "FARMER"
    assert tok1["portal_redirect"] == "/"
    assert "pikvaidya_refresh_token" in cb1.cookies

    user = db.query(User).filter(User.email == "ramesh.google@example.com").first()
    assert user is not None
    assert user.google_sub == "google-sub-farmer-001"
    assert user.password_hash is None
    assert user.auth_provider == "google"
    assert user.is_verified is True
    assert user.role == UserRole.FARMER

    # Google-only account cannot log in with email/password
    bad_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "ramesh.google@example.com", "password": "SomePassword123"},
    )
    assert bad_pw.status_code == 401

    # Second Google login uses same account without creating duplicate
    start2 = client.get("/api/v1/auth/google/login").json()
    cb2 = client.post(
        "/api/v1/auth/google/callback",
        json={"code": "auth-code-2", "state": start2["state"], "redirect_uri": TEST_REDIRECT_URI},
    )
    assert cb2.status_code == 200
    assert db.query(User).filter(User.email == "ramesh.google@example.com").count() == 1

    # Replay of used state is rejected
    replay = client.post(
        "/api/v1/auth/google/callback",
        json={"code": "auth-code-2", "state": start2["state"], "redirect_uri": TEST_REDIRECT_URI},
    )
    assert replay.status_code == 400


def test_account_linking_existing_verified_email_and_duplicate_protection(
    client: TestClient, db: Session, monkeypatch
):
    _configure_google(monkeypatch)
    existing = User(
        name="Existing Farmer",
        email="suresh@example.com",
        password_hash=get_password_hash("StrongPass123"),
        role=UserRole.FARMER,
        is_active=True,
        is_verified=False,
    )
    db.add(existing)
    db.commit()
    db.refresh(existing)

    _mock_google_exchange_and_claims(
        monkeypatch,
        {
            "iss": "accounts.google.com",
            "aud": TEST_CLIENT_ID,
            "sub": "google-sub-suresh-999",
            "email": "suresh@example.com",
            "email_verified": True,
            "name": "Suresh",
        },
    )

    start = client.get("/api/v1/auth/google/login").json()
    res = client.post(
        "/api/v1/auth/google/callback",
        json={"code": "code-link", "state": start["state"], "redirect_uri": TEST_REDIRECT_URI},
    )
    assert res.status_code == 200
    db.refresh(existing)
    assert existing.google_sub == "google-sub-suresh-999"
    assert existing.auth_provider == "local+google"
    assert existing.is_verified is True

    # Existing email/password login still works after Google linking
    local_login = client.post(
        "/api/v1/auth/login",
        json={"email": "suresh@example.com", "password": "StrongPass123"},
    )
    assert local_login.status_code == 200

    # Different google_sub for same email is rejected (409)
    _mock_google_exchange_and_claims(
        monkeypatch,
        {
            "iss": "https://accounts.google.com",
            "aud": TEST_CLIENT_ID,
            "sub": "google-sub-hijack-attempt",
            "email": "suresh@example.com",
            "email_verified": True,
        },
    )
    start_hijack = client.get("/api/v1/auth/google/login").json()
    hijack_res = client.post(
        "/api/v1/auth/google/callback",
        json={"code": "code-hijack", "state": start_hijack["state"], "redirect_uri": TEST_REDIRECT_URI},
    )
    assert hijack_res.status_code == 409


def test_cancelled_expired_state_and_invalid_tokens(
    client: TestClient, db: Session, monkeypatch
):
    _configure_google(monkeypatch)

    # Cancelled login
    cancelled = client.post(
        "/api/v1/auth/google/callback",
        json={"error": "access_denied", "error_description": "User cancelled"},
    )
    assert cancelled.status_code == 400
    assert "cancelled" in cancelled.json()["detail"].lower()

    # Expired OAuth state
    raw_state = "expired-state-token-value-123456"
    db.add(
        OAuthStateToken(
            state_hash=hash_token(raw_state),
            code_verifier="v" * 64,
            redirect_uri=TEST_REDIRECT_URI,
            flow_type="login",
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
            used=False,
        )
    )
    db.commit()
    expired_res = client.post(
        "/api/v1/auth/google/callback",
        json={"code": "c1", "state": raw_state, "redirect_uri": TEST_REDIRECT_URI},
    )
    assert expired_res.status_code == 400
    assert "expired" in expired_res.json()["detail"].lower()

    # Invalid issuer
    _mock_google_exchange_and_claims(
        monkeypatch,
        {
            "iss": "https://evil.example.com",
            "aud": TEST_CLIENT_ID,
            "sub": "s1",
            "email": "x@example.com",
            "email_verified": True,
        },
    )
    s_iss = client.get("/api/v1/auth/google/login").json()
    assert (
        client.post(
            "/api/v1/auth/google/callback",
            json={"code": "c", "state": s_iss["state"], "redirect_uri": TEST_REDIRECT_URI},
        ).status_code
        == 401
    )

    # Wrong audience
    _mock_google_exchange_and_claims(
        monkeypatch,
        {
            "iss": "https://accounts.google.com",
            "aud": "other-app-client-id",
            "sub": "s1",
            "email": "x@example.com",
            "email_verified": True,
        },
    )
    s_aud = client.get("/api/v1/auth/google/login").json()
    assert (
        client.post(
            "/api/v1/auth/google/callback",
            json={"code": "c", "state": s_aud["state"], "redirect_uri": TEST_REDIRECT_URI},
        ).status_code
        == 401
    )

    # Unverified email
    _mock_google_exchange_and_claims(
        monkeypatch,
        {
            "iss": "https://accounts.google.com",
            "aud": TEST_CLIENT_ID,
            "sub": "s1",
            "email": "unverified@example.com",
            "email_verified": False,
        },
    )
    s_unv = client.get("/api/v1/auth/google/login").json()
    assert (
        client.post(
            "/api/v1/auth/google/callback",
            json={"code": "c", "state": s_unv["state"], "redirect_uri": TEST_REDIRECT_URI},
        ).status_code
        == 403
    )

    # Expired / bad signature from google-auth
    def _raise_bad_token(*_args, **_kwargs):
        raise ValueError("Token expired")

    monkeypatch.setattr(
        "app.services.google_oauth_service.google_id_token.verify_oauth2_token",
        _raise_bad_token,
    )
    s_exp = client.get("/api/v1/auth/google/login").json()
    assert (
        client.post(
            "/api/v1/auth/google/callback",
            json={"code": "c", "state": s_exp["state"], "redirect_uri": TEST_REDIRECT_URI},
        ).status_code
        == 401
    )


def test_rbac_portal_restrictions_privileged_mfa_and_logout(
    client: TestClient, db: Session, monkeypatch
):
    _configure_google(monkeypatch)
    _mock_google_exchange_and_claims(
        monkeypatch,
        {
            "iss": "https://accounts.google.com",
            "aud": TEST_CLIENT_ID,
            "sub": "google-farmer-rbac-1",
            "email": "farmer.rbac@example.com",
            "email_verified": True,
            "name": "RBAC Farmer",
        },
    )
    start = client.get("/api/v1/auth/google/login").json()
    tok = client.post(
        "/api/v1/auth/google/callback",
        json={"code": "c-rbac", "state": start["state"], "redirect_uri": TEST_REDIRECT_URI},
    ).json()
    headers = {"Authorization": f"Bearer {tok['access_token']}"}

    # Farmer blocked from Admin & Technical portals
    assert client.get("/api/v1/admin/analytics", headers=headers).status_code == 403
    assert client.get("/api/v1/technical/overview", headers=headers).status_code == 403

    # Google-only user cannot unlink Google without a local password
    unlink_fail = client.post("/api/v1/auth/google/unlink", headers=headers)
    assert unlink_fail.status_code == 400

    # Logout revokes refresh token
    assert client.post("/api/v1/auth/logout", headers=headers, json={"refresh_token": tok["refresh_token"]}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": tok["refresh_token"]}).status_code == 401

    # Privileged user with MFA enabled cannot bypass MFA via Google OAuth
    admin_user = User(
        name="MFA Admin",
        email="mfa.admin@example.com",
        password_hash=get_password_hash("AdminPass123"),
        role=UserRole.ADMIN,
        mfa_enabled=True,
        is_active=True,
        is_verified=True,
    )
    db.add(admin_user)
    db.commit()

    _mock_google_exchange_and_claims(
        monkeypatch,
        {
            "iss": "https://accounts.google.com",
            "aud": TEST_CLIENT_ID,
            "sub": "google-admin-mfa-1",
            "email": "mfa.admin@example.com",
            "email_verified": True,
        },
    )
    start_admin = client.get("/api/v1/auth/google/login").json()
    admin_cb = client.post(
        "/api/v1/auth/google/callback",
        json={"code": "c-admin", "state": start_admin["state"], "redirect_uri": TEST_REDIRECT_URI},
    )
    assert admin_cb.status_code == 403
    assert "mfa" in admin_cb.json()["detail"].lower()


def test_user_connect_and_disconnect_google_and_log_redaction(
    client: TestClient, db: Session, monkeypatch
):
    _configure_google(monkeypatch)
    user = User(
        name="Connect User",
        email="connect@example.com",
        password_hash=get_password_hash("StrongPass123"),
        role=UserRole.FARMER,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    db.commit()

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "connect@example.com", "password": "StrongPass123"},
    ).json()
    headers = {"Authorization": f"Bearer {login_res['access_token']}"}

    link_start = client.post("/api/v1/auth/google/link/start", headers=headers)
    assert link_start.status_code == 200
    state = link_start.json()["state"]

    _mock_google_exchange_and_claims(
        monkeypatch,
        {
            "iss": "https://accounts.google.com",
            "aud": TEST_CLIENT_ID,
            "sub": "google-sub-connect-1",
            "email": "connect@example.com",
            "email_verified": True,
        },
    )
    cb = client.post(
        "/api/v1/auth/google/callback",
        json={"code": "c-link", "state": state, "redirect_uri": TEST_REDIRECT_URI},
    )
    assert cb.status_code == 200

    unlink = client.post("/api/v1/auth/google/unlink", headers=headers)
    assert unlink.status_code == 200
    assert unlink.json()["auth_provider"] == "local"
    assert unlink.json()["google_linked"] is False

    # PII & OAuth secret redaction check
    scrubbed = redact_sensitive_text(
        "client_secret=super-secret id_token=abc.def.ghi /cb?code=4/xyz&state=st123 email=farmer@example.com"
    )
    assert "super-secret" not in scrubbed
    assert "abc.def.ghi" not in scrubbed
    assert "4/xyz" not in scrubbed
    assert "farmer@example.com" not in scrubbed
