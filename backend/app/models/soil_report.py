"""
PikVaidya AI — Soil Health Card & Nutrient Report SQLAlchemy Model
==================================================================
Stores measured laboratory Soil Health Card values, farmer-reported soil tests,
or explicit provenance metadata without fabricating unmeasured parameters.
"""

from datetime import datetime
from typing import List, Optional
from sqlalchemy import String, Float, Text, DateTime, ForeignKey, JSON, func
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class SoilReport(Base):
    __tablename__ = "soil_reports"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    farm_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("farms.id", ondelete="SET NULL"), nullable=True, index=True
    )

    crop_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    growth_stage: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    soil_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Measured physicochemical & macronutrient parameters (None when not measured)
    ph: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ec_ds_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    organic_carbon_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    nitrogen_kg_ha: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    phosphorus_kg_ha: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    potassium_kg_ha: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Secondary & micronutrient parameters (ppm)
    zinc_ppm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    iron_ppm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    boron_ppm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sulphur_ppm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    manganese_ppm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    copper_ppm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    soil_moisture_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Provenance & raw document audit fields
    source_type: Mapped[str] = mapped_column(
        String(64), default="farmer_reported", nullable=False
    )  # "measured_lab_report", "farmer_reported", "estimated_regional"
    measured_parameters: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    raw_report_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    raw_extracted_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    measured_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
