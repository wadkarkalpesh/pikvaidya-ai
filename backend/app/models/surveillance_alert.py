import enum
from datetime import datetime
from typing import Any, Optional
from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, JSON, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class AlertType(str, enum.Enum):
    OUTBREAK_SPIKE = "OUTBREAK_SPIKE"
    WEATHER_RISK = "WEATHER_RISK"
    REPEATED_REPORTS = "REPEATED_REPORTS"
    ADVISORY = "ADVISORY"


class AlertSeverity(str, enum.Enum):
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class AlertStatus(str, enum.Enum):
    PENDING_APPROVAL = "PENDING_APPROVAL"
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    DISMISSED_FALSE_ALERT = "DISMISSED_FALSE_ALERT"


class SurveillanceAlert(Base):
    __tablename__ = "surveillance_alerts"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    alert_key: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    alert_type: Mapped[AlertType] = mapped_column(
        Enum(AlertType, name="alert_type_enum", native_enum=False),
        nullable=False,
        index=True,
    )
    country: Mapped[str] = mapped_column(String(8), default="IN", nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(80), default="Maharashtra", nullable=False, index=True)
    district: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    taluka: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    crop: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    disease_name: Mapped[str] = mapped_column(String(180), nullable=False)
    severity: Mapped[AlertSeverity] = mapped_column(
        Enum(AlertSeverity, name="alert_severity_enum", native_enum=False),
        default=AlertSeverity.MODERATE,
        nullable=False,
    )
    status: Mapped[AlertStatus] = mapped_column(
        Enum(AlertStatus, name="alert_status_enum", native_enum=False),
        default=AlertStatus.PENDING_APPROVAL,
        nullable=False,
        index=True,
    )
    confidence_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    uncertainty_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    supporting_evidence: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    recommended_precautions: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    confirmed_cases_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    suspected_cases_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    requires_expert_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    approved_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    false_alert_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
