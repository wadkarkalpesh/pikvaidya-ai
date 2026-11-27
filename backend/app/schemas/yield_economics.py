"""
PikVaidya AI — Crop Production, Yield Intelligence & Farm Economics Schemas
==========================================================================
Pydantic v2 contracts for:
1. Crop production advisory & yield range estimation (Section 10)
2. Farm expense tracking across 12 categories, profitability, break-even,
   provenance tagging, and scenario comparison (Section 11)
"""

from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.farm_economics import ExpenseCategory

ProvenanceTag = Literal["farmer_entered", "market_reference", "model_estimated"]


# ---------------------------------------------------------------------------
# Section 10: Crop Production & Yield Intelligence
# ---------------------------------------------------------------------------

class YieldEstimateRequest(BaseModel):
    crop_name: str = Field(..., description="Supported crop: sugarcane, tomato, or onion")
    area_acres: float = Field(1.0, gt=0, description="Cultivated field area in acres")
    variety: Optional[str] = Field(None, description="Crop variety name (e.g. Co 86032, Abhinav, N-53)")
    growth_stage: Optional[str] = Field(None, description="Current growth stage (e.g. vegetative, flowering, grand_growth, maturity)")
    soil_type: Optional[str] = Field(None, description="Soil type (e.g. black_cotton, medium_loam, sandy_loam, clay_loam, saline_alkaline)")
    soil_suitability: Optional[str] = Field(None, description="Qualitative soil suitability: optimal, moderate, marginal, poor")
    soil_suitability_score: Optional[float] = Field(None, ge=0.0, le=1.0, description="Numeric soil suitability score (0.0 - 1.0)")
    irrigation_method: Optional[str] = Field("drip", description="Irrigation method: drip, sprinkler, furrow, flood, rainfed")
    disease_risk: Optional[str] = Field("low", description="Environmental disease risk: none, low, moderate, high")
    disease_present: bool = Field(False, description="Whether active foliar or root disease is present")
    disease_severity: Optional[str] = Field(None, description="Severity if disease present: HEALTHY, MILD, MODERATE, SEVERE")
    disease_name: Optional[str] = Field(None, description="Optional detected disease name")
    weather_stress: Optional[str] = Field("none", description="Weather stress: none, mild, moderate, severe, heat, drought, excess_rain")
    preferred_language: str = Field("en", description="Preferred language: en, mr, or hi")

    @field_validator("preferred_language")
    @classmethod
    def normalize_language(cls, v: str) -> str:
        lang = (v or "en").strip().lower()
        return lang if lang in ("en", "mr", "hi") else "en"


class YieldAdjustmentFactor(BaseModel):
    factor: str
    input_value: str
    multiplier: float
    rationale: str


class YieldEstimateResponse(BaseModel):
    crop_name: str
    area_acres: float
    growth_stage: str
    preferred_language: str
    growth_stage_guidance: Dict[str, str]
    management_schedule: Dict[str, List[str]]
    irrigation_schedule: Dict[str, List[str]]
    nutrient_schedule: Dict[str, List[str]]
    monitoring_reminders: Dict[str, List[str]]
    harvest_guidance: Dict[str, str]
    expected_yield_min: float
    expected_yield_expected: float
    expected_yield_max: float
    yield_unit: str = "tonnes/acre"
    total_expected_yield_min: float
    total_expected_yield_expected: float
    total_expected_yield_max: float
    total_yield_unit: str = "tonnes"
    baseline_range: Dict[str, Any]
    adjustment_factors: List[YieldAdjustmentFactor]
    assumptions: List[str]
    uncertainty_notes: Dict[str, str]
    non_guarantee_disclaimer: Dict[str, str]


# ---------------------------------------------------------------------------
# Section 11: Farm Cost & Profitability Intelligence
# ---------------------------------------------------------------------------

class ExpenseCreate(BaseModel):
    crop_name: str = Field(..., min_length=1, max_length=100)
    category: ExpenseCategory
    amount_inr: float = Field(..., ge=0.0, description="Expense amount in INR")
    farm_id: Optional[int] = None
    crop_cycle_id: Optional[int] = None
    quantity_note: Optional[str] = Field(None, max_length=255)
    incurred_date: Optional[date] = None
    notes: Optional[str] = None


class ExpenseItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    farm_id: Optional[int] = None
    crop_cycle_id: Optional[int] = None
    crop_name: str
    category: ExpenseCategory
    amount_inr: float
    quantity_note: Optional[str] = None
    source_type: str
    incurred_date: Optional[date] = None
    notes: Optional[str] = None
    created_at: datetime


class InlineExpenseItem(BaseModel):
    category: ExpenseCategory
    amount_inr: float = Field(..., ge=0.0)
    quantity_note: Optional[str] = None
    source_type: ProvenanceTag = "farmer_entered"


class ProvenanceValue(BaseModel):
    value: float
    unit: str
    source_type: ProvenanceTag
    note: Optional[str] = None


class ProfitabilityRequest(BaseModel):
    crop_name: str = Field(..., description="Supported crop: sugarcane, tomato, or onion")
    area_acres: float = Field(1.0, gt=0, description="Cultivated area in acres")
    farm_id: Optional[int] = Field(None, description="Optional farm ID filter for saved expenses")
    crop_cycle_id: Optional[int] = Field(None, description="Optional crop cycle ID filter for saved expenses")
    include_saved_expenses: bool = Field(True, description="Load saved farmer expenses from DB")
    inline_expenses: List[InlineExpenseItem] = Field(default_factory=list, description="Ad-hoc inline expenses")
    use_reference_cost_if_empty: bool = Field(
        True,
        description="Fallback to model-estimated Maharashtra baseline cost if no saved/inline expenses exist",
    )
    expected_yield_tonnes_per_acre: Optional[float] = Field(
        None, gt=0, description="Optional explicit yield per acre; otherwise estimated via yield_service"
    )
    sale_quantity_tonnes: Optional[float] = Field(
        None, gt=0, description="Optional total sale quantity in tonnes; overrides area * yield"
    )
    selling_price_per_tonne_inr: Optional[float] = Field(
        None, gt=0, description="Farmer-entered selling price per tonne (INR); otherwise uses market reference"
    )
    irrigation_method: Optional[str] = Field("drip")
    soil_type: Optional[str] = None
    variety: Optional[str] = None
    disease_present: bool = False
    disease_severity: Optional[str] = None
    weather_stress: Optional[str] = "none"
    preferred_language: str = "en"

    @field_validator("preferred_language")
    @classmethod
    def normalize_language(cls, v: str) -> str:
        lang = (v or "en").strip().lower()
        return lang if lang in ("en", "mr", "hi") else "en"


class YieldScenarioResult(BaseModel):
    tier: Literal["conservative", "baseline", "optimistic"]
    yield_tonnes_per_acre: float
    sale_quantity_tonnes: float
    gross_revenue_inr: float
    net_profit_inr: float
    source_type: ProvenanceTag


class ScenarioComparison(BaseModel):
    scenario_name: str
    label: Dict[str, str]
    total_cost_inr: float
    expected_yield_tonnes: float
    selling_price_per_tonne_inr: float
    gross_revenue_inr: float
    net_profit_inr: float
    break_even_selling_price_inr: float
    roi_percent: float
    cost_provenance: ProvenanceTag
    yield_provenance: ProvenanceTag
    price_provenance: ProvenanceTag
    assumptions: List[str]


class ProfitabilityResponse(BaseModel):
    crop_name: str
    area_acres: float
    preferred_language: str
    total_production_cost: ProvenanceValue
    cost_breakdown_by_category: Dict[str, Dict[str, Any]]
    sale_quantity: ProvenanceValue
    selling_price: ProvenanceValue
    gross_revenue: ProvenanceValue
    net_profit: ProvenanceValue
    cost_per_acre: ProvenanceValue
    cost_per_unit: ProvenanceValue
    break_even_selling_price: ProvenanceValue
    expected_revenue_range: Dict[str, Any]
    estimated_profit_or_loss: Dict[str, Any]
    yield_scenarios: List[YieldScenarioResult]
    scenario_comparisons: List[ScenarioComparison]
    assumptions: List[str]
    non_guarantee_disclaimer: Dict[str, str]
