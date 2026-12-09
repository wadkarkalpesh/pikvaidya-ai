from datetime import datetime
from typing import Any, Optional
from sqlalchemy import DateTime, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class CountryConfig(Base):
    __tablename__ = "country_configs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    country_code: Mapped[str] = mapped_column(String(8), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(80), default="configurable_pending_regional_validation", nullable=False)
    currency: Mapped[str] = mapped_column(String(12), default="USD", nullable=False)
    area_unit: Mapped[str] = mapped_column(String(24), default="hectares", nullable=False)
    temperature_unit: Mapped[str] = mapped_column(String(8), default="C", nullable=False)
    pesticide_regulator: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    privacy_framework: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    config_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
