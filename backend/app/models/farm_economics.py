"""
PikVaidya AI — Farm Economics & Expense Ledger Database Model
=============================================================
Stores farmer-entered production expenses across 12 standardized
agricultural cost categories for crop profitability & break-even intelligence.
"""

import enum
from datetime import date, datetime
from typing import Optional
from sqlalchemy import String, Float, Date, DateTime, Text, ForeignKey, Enum, func
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class ExpenseCategory(str, enum.Enum):
    LAND_PREPARATION = "land_preparation"
    SEEDS_PLANTING_MATERIALS = "seeds_planting_materials"
    FERTILIZERS = "fertilizers"
    CROP_PROTECTION = "crop_protection"
    IRRIGATION = "irrigation"
    ELECTRICITY_FUEL = "electricity_fuel"
    LABOUR = "labour"
    MACHINERY = "machinery"
    HARVESTING = "harvesting"
    TRANSPORTATION = "transportation"
    STORAGE = "storage"
    OTHER_COSTS = "other_costs"


ALL_EXPENSE_CATEGORIES = tuple(c.value for c in ExpenseCategory)


class FarmExpense(Base):
    __tablename__ = "farm_expenses"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    farm_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("farms.id", ondelete="SET NULL"), nullable=True, index=True
    )
    crop_cycle_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("crop_cycles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    crop_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    category: Mapped[ExpenseCategory] = mapped_column(
        Enum(
            ExpenseCategory,
            name="expense_category_enum",
            native_enum=False,
            values_callable=lambda enum_cls: [e.value for e in enum_cls],
        ),
        nullable=False,
        index=True,
    )
    amount_inr: Mapped[float] = mapped_column(Float, nullable=False)
    quantity_note: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source_type: Mapped[str] = mapped_column(
        String(50), default="farmer_entered", nullable=False
    )
    incurred_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
