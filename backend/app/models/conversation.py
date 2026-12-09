"""
PikVaidya AI — Persistent Conversation Threads & Consent-Gated Farmer Memory
============================================================================
SQLAlchemy ORM models for:
1. ConversationThread   - Multi-turn chat sessions owned by User or client_session_key
2. ConversationMessage  - Ordered user/assistant messages with tool/source/structured telemetry
3. FarmerMemory         - Consent-gated longitudinal farm & agronomic memory
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    JSON,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ConversationThread(Base):
    __tablename__ = "conversation_threads"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    session_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    client_session_key: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True, index=True
    )
    title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    active_crop: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    active_disease: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    active_farm_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("farms.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    messages: Mapped[List["ConversationMessage"]] = relationship(
        "ConversationMessage",
        back_populates="thread",
        cascade="all, delete-orphan",
        order_by="ConversationMessage.id",
    )


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    thread_id: Mapped[int] = mapped_column(
        ForeignKey("conversation_threads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    attachments_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    tools_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    sources_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    structured_data_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    thread: Mapped["ConversationThread"] = relationship(
        "ConversationThread", back_populates="messages"
    )


class FarmerMemory(Base):
    __tablename__ = "farmer_memories"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    client_session_key: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True, index=True
    )
    consent_granted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    farmer_location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    district: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    state: Mapped[str] = mapped_column(String(80), default="Maharashtra", nullable=False)
    country: Mapped[str] = mapped_column(String(8), default="IN", nullable=False)
    farm_size_acres: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    active_crop: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    crop_variety: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    sowing_date: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    growth_stage: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    soil_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    irrigation_system: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    water_availability: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    fertilizer_history: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    pesticide_history: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    previous_disease_observations: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    budget_constraints: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    farming_preferences: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
