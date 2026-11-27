"""
PikVaidya AI — Segregated Farmer Feedback Database Model
=========================================================
Captures post-advisory farmer ratings and field treatment outcomes in strict
isolation from curated ML training datasets and expert-verified records.
`is_verified_by_expert` is ALWAYS False on creation.
"""

import enum
from datetime import datetime
from typing import Optional
from sqlalchemy import String, Integer, Text, Boolean, DateTime, ForeignKey, Enum, func
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class TreatmentOutcome(str, enum.Enum):
    IMPROVED = "improved"
    NO_CHANGE = "no_change"
    WORSENED = "worsened"
    NOT_APPLIED = "not_applied"


class FarmerFeedback(Base):
    __tablename__ = "farmer_feedback"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    diagnosis_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("diagnoses.id", ondelete="SET NULL"), nullable=True, index=True
    )
    session_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    crop_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    treatment_outcome: Mapped[TreatmentOutcome] = mapped_column(
        Enum(
            TreatmentOutcome,
            name="treatment_outcome_enum",
            native_enum=False,
            values_callable=lambda enum_cls: [e.value for e in enum_cls],
        ),
        nullable=False,
    )
    feedback_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_verified_by_expert: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
