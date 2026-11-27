import pytest
from fastapi.testclient import TestClient


def test_register_success(client: TestClient):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Anil Deshmukh",
            "email": "anil@example.com",
            "password": "strongpassword123",
            "preferred_language": "mr",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "anil@example.com"
    assert data["name"] == "Anil Deshmukh"
    assert data["preferred_language"] == "mr"
    assert data["role"] == "FARMER"
    assert data["is_active"] is True
    assert "password" not in data
    assert "password_hash" not in data
    assert "id" in data


def test_register_duplicate_email(client: TestClient, test_user):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Duplicate Ramesh",
            "email": test_user.email,
            "password": "anotherpassword",
            "preferred_language": "en",
        },
    )
    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]


def test_login_success_json(client: TestClient, test_user):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "ramesh@example.com",
            "password": "password123",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_login_success_form(client: TestClient, test_user):
    response = client.post(
        "/api/v1/auth/login",
        data={
            "username": "ramesh@example.com",
            "password": "password123",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_login_incorrect_password(client: TestClient, test_user):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "ramesh@example.com",
            "password": "wrongpassword",
        },
    )
    assert response.status_code == 401
    assert "Incorrect email or password" in response.json()["detail"]


def test_login_nonexistent_user(client: TestClient):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "nobody@example.com",
            "password": "somepassword",
        },
    )
    assert response.status_code == 401
    assert "Incorrect email or password" in response.json()["detail"]


def test_me_without_token(client: TestClient):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_me_with_valid_token(client: TestClient, auth_headers: dict, test_user):
    response = client.get("/api/v1/auth/me", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == test_user.id
    assert data["email"] == test_user.email
    assert data["name"] == test_user.name


def test_me_with_expired_token(client: TestClient, test_user):
    from datetime import timedelta
    from app.core.security import create_access_token
    expired_token = create_access_token(test_user.id, expires_delta=timedelta(minutes=-30))
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Could not validate credentials"


def test_me_with_invalid_signature_token(client: TestClient, test_user):
    import jwt
    from datetime import datetime, timedelta, timezone
    forged_token = jwt.encode(
        {"sub": str(test_user.id), "exp": datetime.now(timezone.utc) + timedelta(minutes=15)},
        "completely-wrong-secret-key-12345678",
        algorithm="HS256"
    )
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged_token}"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Could not validate credentials"


def test_me_with_malformed_token(client: TestClient):
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-valid-jwt-token"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Could not validate credentials"


def test_me_with_non_integer_sub(client: TestClient):
    import jwt
    from datetime import datetime, timedelta, timezone
    from app.core.config import settings
    token = jwt.encode(
        {"sub": "not-an-integer", "exp": datetime.now(timezone.utc) + timedelta(minutes=15)},
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM
    )
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Could not validate credentials"


def test_register_prevents_role_escalation(client: TestClient):
    for attempted_role in ["ADMIN", "EXPERT"]:
        email = f"escalate_{attempted_role.lower()}@example.com"
        response = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Privilege Escalation Attempt",
                "email": email,
                "password": "strongpassword123",
                "role": attempted_role,
            },
        )
        assert response.status_code == 201
        assert response.json()["role"] == "FARMER"


def test_login_malformed_json_returns_400(client: TestClient):
    response = client.post(
        "/api/v1/auth/login",
        content=b"{malformed-json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400


def test_config_rejects_insecure_secret_and_wildcard_cors_in_prod_and_staging():
    from pydantic import ValidationError
    from app.core.config import Settings, INSECURE_DEFAULT_SECRET_KEY

    for env in ["production", "staging"]:
        with pytest.raises(ValidationError):
            Settings(ENVIRONMENT=env, SECRET_KEY=INSECURE_DEFAULT_SECRET_KEY)
        with pytest.raises(ValidationError):
            Settings(
                ENVIRONMENT=env,
                SECRET_KEY="a-very-secure-secret-key-at-least-32-chars-long",
                CORS_ORIGINS=["*"],
            )


def test_rate_limit_bypass_only_in_testing(monkeypatch):
    from starlette.requests import Request
    from fastapi import HTTPException
    from app.core.config import settings
    from app.core.rate_limit import SlidingWindowRateLimiter

    limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/login",
        "headers": [(b"x-test-bypass-rate-limit", b"1")],
        "client": ("10.0.0.1", 12345),
    }
    req = Request(scope)

    # Bypass allowed in testing
    monkeypatch.setattr(settings, "ENVIRONMENT", "testing")
    limiter.check(req)
    limiter.check(req)

    # Bypass blocked in production
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    limiter.check(req)  # 1st allowed
    with pytest.raises(HTTPException) as exc:
        limiter.check(req)  # 2nd must fail with 429
    assert exc.value.status_code == 429

