import enum
from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class ReferralType(str, enum.Enum):
    SOIL_SAMPLE = "soil_sample"
    DISEASE_SAMPLE = "disease_sample"


class ReferralStatus(str, enum.Enum):
    REGISTERED = "REGISTERED"
    IN_TRANSIT = "IN_TRANSIT"
    TESTING = "TESTING"
    LAB_CONFIRMED = "LAB_CONFIRMED"
    REPORT_UPLOADED = "REPORT_UPLOADED"
    CLOSED = "CLOSED"


class LabReferral(Base):
    __tablename__ = "lab_referrals"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    diagnosis_id: Mapped[Optional[int]] = mapped_column(ForeignKey("diagnoses.id", ondelete="SET NULL"), nullable=True, index=True)
    soil_report_id: Mapped[Optional[int]] = mapped_column(ForeignKey("soil_reports.id", ondelete="SET NULL"), nullable=True, index=True)
    referral_type: Mapped[ReferralType] = mapped_column(
        Enum(ReferralType, name="referral_type_enum", native_enum=False),
        nullable=False,
    )
    lab_id: Mapped[str] = mapped_column(String(80), nullable=False)
    lab_name: Mapped[str] = mapped_column(String(200), nullable=False)
    crop: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(80), default="Maharashtra", nullable=False)
    district: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    sample_tracking_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    farmer_share_consent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[ReferralStatus] = mapped_column(
        Enum(ReferralStatus, name="referral_status_enum", native_enum=False),
        default=ReferralStatus.REGISTERED,
        nullable=False,
    )
    expert_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    lab_result_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    lab_report_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    verified_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
