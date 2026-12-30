"""
PikVaidya AI — Context-Aware Agricultural Advisory Schemas
==========================================================
Pydantic v2 schemas defining input context requests and structured multilingual
recommendation payloads incorporating ML diagnosis, disease knowledge, and microclimate.
"""

from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field, ConfigDict


class WeatherTelemetrySchema(BaseModel):
    temperature_c: float = Field(..., description="Ambient temperature in Celsius")
    relative_humidity_pct: float = Field(..., description="Relative humidity percentage")
    wind_speed_kmh: float = Field(..., description="Wind speed in km/h")
    precipitation_mm: float = Field(..., description="Precipitation in mm")
    precipitation_probability_6h: float = Field(..., description="Rain probability in next 6 hours")
    weather_condition: str = Field(..., description="WMO weather summary")
    is_live: bool = Field(True, description="Whether live API telemetry was successfully resolved")
    is_stale_or_unavailable: bool = Field(False, description="True if fallback/manual/stale telemetry is used")
    limitation_notice: Optional[Dict[str, str]] = Field(None, description="Trilingual notice when live weather was unavailable")
    spray_suitability: str = Field(..., description="Spray safety status: OPTIMAL, UNFAVOURABLE_RAIN_RISK, etc.")
    is_safe_to_spray: bool = Field(..., description="Boolean gating flag for spray operations")
    fungal_risk_level: str = Field(..., description="Fungal infection conduciveness: HIGH, MODERATE, LOW")
    spray_guidance: Dict[str, str] = Field(..., description="Multilingual spray directive ('en', 'mr', 'hi')")


class AdvisoryGenerateRequest(BaseModel):
    crop_name: str = Field("sugarcane", description="Target crop (e.g. sugarcane, tomato, onion)")
    predicted_disease: str = Field(..., description="Predicted disease class: Healthy, Mosaic, RedRot, Rust, Yellow, etc.")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Model classification confidence score")
    severity: Optional[str] = Field("UNAVAILABLE", description="Severity category: HEALTHY, MILD, MODERATE, SEVERE")
    affected_area_percentage: Optional[float] = Field(None, ge=0.0, le=100.0, description="Foliar lesion surface area %")
    latitude: Optional[float] = Field(None, description="GPS latitude of the farm")
    longitude: Optional[float] = Field(None, description="GPS longitude of the farm")
    temperature: Optional[float] = Field(None, description="Manual ambient temperature override (°C)")
    humidity: Optional[float] = Field(None, description="Manual relative humidity override (%)")
    crop_stage: Optional[str] = Field("grand_growth", description="Crop growth stage: germination, tillering, grand_growth, maturity")
    preferred_language: Optional[str] = Field("mr", description="Primary UI language: 'mr' (Marathi), 'en' (English), 'hi' (Hindi)")


class AdvisoryChemicalPrescription(BaseModel):
    # Backwards-compatible fields
    chemical_name: str = Field(..., description="Standard generic chemical formulation")
    trade_examples: str = Field(..., description="Common commercially available trade names in India")
    dosage: str = Field(..., description="Approved application dosage per liter or per hectare")
    dilution_rate: str = Field(..., description="Water dilution requirements")
    phi_days: int = Field(..., description="Pre-Harvest Interval in days")
    cibrc_status: str = Field(..., description="Statutory approval body (CIBRC, ICAR)")
    target_pathogen_or_vector: str = Field(..., description="Biological target (e.g. Fungal pathogen or insect vector)")
    ppe_guidelines: Dict[str, str] = Field(..., description="Mandatory protective gear instructions")

    # Full CIBRC chemical label verification fields
    crop_registration: str = Field(..., description="Explicit CIBRC crop registration status for target crop")
    target_disease_or_pest: str = Field(..., description="Explicit target disease, pathogen, or insect vector")
    product_label_verified: bool = Field(True, description="True only when active ingredient, dosage, and PHI are verified")
    active_ingredient: str = Field(..., description="Verified generic active ingredient")
    approved_dosage: str = Field(..., description="Verified CIBRC approved dosage")
    application_method: str = Field(..., description="Application method (e.g. Foliar spray, Sett dip)")
    max_applications: str = Field(..., description="Maximum applications per season / spray interval guidance")
    ppe: Dict[str, str] = Field(..., description="Mandatory PPE instructions (en, mr, hi)")
    re_entry_interval_rei: str = Field(..., description="Re-Entry Interval (REI) before safe field re-entry")
    pre_harvest_interval_phi: str = Field(..., description="Formatted Pre-Harvest Interval (PHI) safety window")
    environmental_precautions: Dict[str, str] = Field(..., description="Pollinator, drift, water-body, and rain precautions")


class AdvisorySectionsAK(BaseModel):
    """Structured A-K agronomic guidance sections in English, Marathi, and Hindi."""
    problem_explanation: Dict[str, str]
    possible_causes: Dict[str, str]
    immediate_precautions: Dict[str, str]
    cultural_management: Dict[str, str]
    preventive_management: Dict[str, str]
    irrigation_considerations: Dict[str, str]
    nutrient_management: Dict[str, str]
    biological_management: Dict[str, str]
    chemical_management: Dict[str, str]
    monitoring_schedule: Dict[str, str]
    expert_consultation_guidance: Dict[str, str]


class PrioritizedManagementPlan(BaseModel):
    """Phase 6 ordered 6-tier management plan."""
    immediate_actions: Dict[str, str]
    cultural_and_preventive: Dict[str, str]
    water_and_nutrient_management: Dict[str, str]
    biological_and_non_chemical: Dict[str, str]
    verified_chemical_treatment: Dict[str, str]
    monitoring_and_followup: Dict[str, str]


class ContextualAdvisoryResponse(BaseModel):
    crop_name: str
    disease_id: str
    disease_name: Dict[str, str]
    scientific_name: str
    pathogen_type: str
    is_disease_verified: bool = True
    confidence: float
    confidence_tier: str  # HIGH, MODERATE, LOW_INCONCLUSIVE
    severity: str
    affected_area_percentage: Optional[float]
    is_chemical_permitted: bool
    chemical_suppression_reason: Optional[Dict[str, str]] = None
    weather_telemetry: Optional[WeatherTelemetrySchema] = None
    overview: Dict[str, str]
    cultural_practices: Dict[str, List[str]]
    biological_controls: Dict[str, List[str]]
    chemical_prescriptions: List[AdvisoryChemicalPrescription]
    advisory_sections: AdvisorySectionsAK
    prioritized_plan: Optional[PrioritizedManagementPlan] = None
    spray_window_directive: Dict[str, str]
    expert_consultation_notice: Dict[str, str]
    statutory_disclaimer: Dict[str, str]
    reference_sources: List[Dict[str, str]]

    model_config = ConfigDict(from_attributes=True)
