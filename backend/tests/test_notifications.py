"""
PikVaidya AI — Automated Tests: Notifications & Alerts API
===========================================================
Tests listing user alerts, marking as read, badge counts, and authorization.
"""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.models.user import User
from app.models.notification import Notification, NotificationType, NotificationSeverity


def test_list_notifications_empty(client: TestClient, auth_headers: dict):
    response = client.get("/api/v1/notifications", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == []


def test_create_and_list_notifications(client: TestClient, auth_headers: dict, test_user: User, db: Session):
    # Seed notification
    n1 = Notification(
        user_id=test_user.id,
        title="High Blight Risk in Kolhapur",
        message="Prolonged humidity exceeds 85%. Scout tomato crops for early blight symptoms.",
        notification_type=NotificationType.WEATHER_ALERT,
        severity=NotificationSeverity.WARNING,
        is_read=False
    )
    db.add(n1)
    db.commit()

    # List
    response = client.get("/api/v1/notifications", headers=auth_headers)
    assert response.status_code == 200
    items = response.json()
    assert len(items) == 1
    assert items[0]["title"] == "High Blight Risk in Kolhapur"
    assert items[0]["is_read"] is False

    # Check unread count
    cnt_res = client.get("/api/v1/notifications/unread-count", headers=auth_headers)
    assert cnt_res.status_code == 200
    assert cnt_res.json()["unread_count"] == 1

    # Mark as read
    read_res = client.post(f"/api/v1/notifications/{items[0]['id']}/read", headers=auth_headers)
    assert read_res.status_code == 200
    assert read_res.json()["is_read"] is True

    # Re-check unread count
    cnt_res2 = client.get("/api/v1/notifications/unread-count", headers=auth_headers)
    assert cnt_res2.json()["unread_count"] == 0


def test_farmer_cannot_spoof_privileged_notification_or_target_other_user(
    client: TestClient, auth_headers: dict, test_user: User, other_user: User, db: Session
):
    # Farmer cannot spoof WEATHER_ALERT or EXPERT_REVIEW
    for ntype in ["WEATHER_ALERT", "EXPERT_REVIEW"]:
        res = client.post(
            "/api/v1/notifications/create",
            headers=auth_headers,
            json={
                "user_id": test_user.id,
                "title": "Spoofed Alert",
                "message": "Fake alert",
                "notification_type": ntype,
            },
        )
        assert res.status_code == 403

    # Farmer cannot create notification for another user
    res_other = client.post(
        "/api/v1/notifications/create",
        headers=auth_headers,
        json={
            "user_id": other_user.id,
            "title": "Spam",
            "message": "Cross-user notification",
            "notification_type": "CROP_RISK",
        },
    )
    assert res_other.status_code == 403

    # Farmer can create non-privileged CROP_RISK notification for self
    res_self = client.post(
        "/api/v1/notifications/create",
        headers=auth_headers,
        json={
            "user_id": test_user.id,
            "title": "Field Reminder",
            "message": "Check irrigation line",
            "notification_type": "CROP_RISK",
        },
    )
    assert res_self.status_code == 200

    # Deactivated user is blocked
    test_user.is_active = False
    db.commit()
    assert client.get("/api/v1/notifications", headers=auth_headers).status_code == 403

