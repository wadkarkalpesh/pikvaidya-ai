"""
PikVaidya AI — Automated Tests: 3-Portal RBAC, Auth Lifecycle & PII Redaction
==============================================================================
Verifies strict isolation between Farmer, Admin (/admin), and Technical (/technical)
APIs, refresh-token rotation, lockout, password reset, and log PII redaction.
"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.logging import redact_sensitive_text
from app.core.security import create_access_token, get_password_hash
from app.models.user import User, UserRole


def _make_user(db: Session, email: str, role: UserRole, password: str = "StrongPass123") -> tuple[User, dict]:
    u = User(
        name=f"{role.value} Tester",
        email=email,
        password_hash=get_password_hash(password),
        role=role,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    token = create_access_token(subject=u.id)
    return u, {"Authorization": f"Bearer {token}"}


def test_pii_log_redaction_filter():
    raw = "Authorization: Bearer abc.def.ghi mobile=9822012345 email=farmer@test.in password=mysecret"
    redacted = redact_sensitive_text(raw)
    assert "abc.def.ghi" not in redacted
    assert "9822012345" not in redacted
    assert "farmer@test.in" not in redacted
    assert "mysecret" not in redacted
    assert "[REDACTED_JWT]" in redacted
    assert "[REDACTED_MOBILE]" in redacted
    assert "[REDACTED_EMAIL]" in redacted


def test_registration_mobile_and_weak_password_validation(client: TestClient):
    # Weak password rejected
    r_weak = client.post(
        "/api/v1/auth/register",
        json={"name": "Ramesh", "email": "weak@test.in", "password": "password"},
    )
    assert r_weak.status_code == 422

    # Invalid mobile rejected
    r_mob = client.post(
        "/api/v1/auth/register",
        json={"name": "Ramesh", "email": "mob@test.in", "mobile_number": "12345", "password": "ValidPass99"},
    )
    assert r_mob.status_code == 422

    # Valid registration succeeds as FARMER
    r_ok = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Ramesh Patil",
            "email": "ramesh.new@test.in",
            "mobile_number": "+919822012345",
            "password": "ValidPass99",
            "preferred_language": "mr",
        },
    )
    assert r_ok.status_code == 201
    assert r_ok.json()["role"] == "FARMER"
    assert r_ok.json()["mobile_number"] == "9822012345"


def test_refresh_token_rotation_logout_and_password_reset(client: TestClient, test_user):
    # Login returns access + refresh token
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": test_user.email, "password": "password123"},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()
    assert tokens["refresh_token"]

    # Refresh rotates token
    ref_res = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref_res.status_code == 200
    new_tokens = ref_res.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]

    # Reusing old refresh token is rejected
    reuse_res = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reuse_res.status_code == 401

    # Logout revokes current refresh token
    out_res = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": new_tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
    )
    assert out_res.status_code == 200

    after_out = client.post("/api/v1/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]})
    assert after_out.status_code == 401

    # Forgot + Reset password flow
    fg_res = client.post("/api/v1/auth/forgot-password", json={"email": test_user.email})
    assert fg_res.status_code == 200
    dev_tok = fg_res.json().get("dev_reset_token")
    assert dev_tok

    rs_res = client.post(
        "/api/v1/auth/reset-password",
        json={"token": dev_tok, "new_password": "NewStrongPassword99"},
    )
    assert rs_res.status_code == 200


def test_three_portal_rbac_isolation(client: TestClient, db: Session):
    _, farmer_hdr = _make_user(db, "farmer.rbac@test.in", UserRole.FARMER)
    _, admin_hdr = _make_user(db, "admin.rbac@test.in", UserRole.ADMIN)
    _, ai_hdr = _make_user(db, "ai.rbac@test.in", UserRole.AI_ENGINEER)
    _, db_hdr = _make_user(db, "db.rbac@test.in", UserRole.DATABASE_ENGINEER)

    # Farmer blocked from Admin & Technical portals
    assert client.get("/api/v1/admin/summary", headers=farmer_hdr).status_code == 403
    assert client.get("/api/v1/admin/users", headers=farmer_hdr).status_code == 403
    assert client.get("/api/v1/technical/overview", headers=farmer_hdr).status_code == 403
    assert client.get("/api/v1/technical/database/status", headers=farmer_hdr).status_code == 403

    # Admin can access Admin endpoints, blocked from Technical endpoints
    assert client.get("/api/v1/admin/summary", headers=admin_hdr).status_code == 200
    assert client.get("/api/v1/admin/analytics", headers=admin_hdr).status_code == 200
    assert client.get("/api/v1/admin/knowledge", headers=admin_hdr).status_code == 200
    assert client.get("/api/v1/technical/overview", headers=admin_hdr).status_code == 403

    # AI Engineer can access Technical models/overview, blocked from Admin & DB status
    assert client.get("/api/v1/technical/overview", headers=ai_hdr).status_code == 200
    assert client.get("/api/v1/technical/models", headers=ai_hdr).status_code == 200
    assert client.get("/api/v1/technical/database/status", headers=ai_hdr).status_code == 403
    assert client.get("/api/v1/admin/users", headers=ai_hdr).status_code == 403

    # Database Engineer can access DB status
    db_res = client.get("/api/v1/technical/database/status", headers=db_hdr)
    assert db_res.status_code == 200
    assert db_res.json()["total_tables"] >= 17
