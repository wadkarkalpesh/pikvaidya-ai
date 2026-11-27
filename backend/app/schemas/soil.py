"""
PikVaidya AI — Soil & Nutrient Intelligence Pydantic Schemas
=============================================================
Defines request/response contracts with explicit parameter status
(LOW/OPTIMAL/HIGH/SALINE/ACIDIC/ALKALINE/NOT_MEASURED), provenance flags,
and multilingual (EN/MR/HI) stage-specific nutrient recommendations.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict


class SoilParameterStatus(str, Enum):
    LOW = "LOW"
    OPTIMAL = "OPTIMAL"
    HIGH = "HIGH"
    SALINE = "SALINE"
    ACIDIC = "ACIDIC"
    ALKALINE = "ALKALINE"
    NOT_MEASURED = "NOT_MEASURED"


class SoilSourceType(str, Enum):
    MEASURED_LAB_REPORT = "measured_lab_report"
    FARMER_REPORTED = "farmer_reported"
    ESTIMATED_REGIONAL = "estimated_regional"


class SoilParameterEvaluation(BaseModel):
    """Evaluation of an individual soil metric against ICAR/MPKV standards."""
    parameter: str = Field(..., description="Canonical parameter key (e.g. ph, nitrogen_kg_ha)")
    label: Dict[str, str] = Field(..., description="Trilingual parameter display name (en, mr, hi)")
    value: Optional[float] = Field(None, description="Measured numeric value, or None if unmeasured")
    unit: str = Field(..., description="Measurement unit (e.g. kg/ha, ppm, dS/m, %)")
    status: SoilParameterStatus = Field(..., description="Agronomic classification status")
    provenance: str = Field(
        ...,
        description="Value provenance: measured_lab_report, farmer_reported, estimated_regional, or not_measured",
    )
    is_measured: bool = Field(..., description="True when derived from an actual lab/farmer measurement")
    is_estimated: bool = Field(False, description="True only for regional baseline assumptions")
    reference_range: str = Field(..., description="ICAR/MPKV target optimal range")
    interpretation: Dict[str, str] = Field(..., description="Trilingual agronomic interpretation")
    corrective_action: Optional[Dict[str, str]] = Field(
        None, description="Trilingual corrective guidance if outside optimal range"
    )


class SoilAnalysisRequest(BaseModel):
    """Input payload for soil nutrient interpretation and stage-specific advisory."""
    farm_id: Optional[int] = Field(None, description="Optional linked farm ID")
    crop_name: str = Field("sugarcane", description="Target crop: sugarcane, tomato, or onion")
    growth_stage: Optional[str] = Field("vegetative", description="Crop growth stage")
    soil_type: Optional[str] = Field(None, description="Soil texture/class (e.g. black_cotton, loamy)")
    district: Optional[str] = Field(None, description="Maharashtra district for optional regional context")

    ph: Optional[float] = Field(None, ge=0.0, le=14.0, description="Soil pH")
    ec_ds_m: Optional[float] = Field(None, ge=0.0, le=50.0, description="Electrical conductivity (dS/m)")
    organic_carbon_pct: Optional[float] = Field(None, ge=0.0, le=20.0, description="Organic carbon (%)")
    nitrogen_kg_ha: Optional[float] = Field(None, ge=0.0, le=5000.0, description="Available Nitrogen (kg/ha)")
    phosphorus_kg_ha: Optional[float] = Field(None, ge=0.0, le=1000.0, description="Available Phosphorus (kg/ha)")
    potassium_kg_ha: Optional[float] = Field(None, ge=0.0, le=5000.0, description="Available Potassium (kg/ha)")
    zinc_ppm: Optional[float] = Field(None, ge=0.0, le=500.0, description="DTPA Zinc (ppm)")
    iron_ppm: Optional[float] = Field(None, ge=0.0, le=500.0, description="DTPA Iron (ppm)")
    boron_ppm: Optional[float] = Field(None, ge=0.0, le=100.0, description="Hot-water Boron (ppm)")
    sulphur_ppm: Optional[float] = Field(None, ge=0.0, le=1000.0, description="Available Sulphur (ppm)")
    manganese_ppm: Optional[float] = Field(None, ge=0.0, le=500.0, description="DTPA Manganese (ppm)")
    copper_ppm: Optional[float] = Field(None, ge=0.0, le=500.0, description="DTPA Copper (ppm)")
    soil_moisture_pct: Optional[float] = Field(None, ge=0.0, le=100.0, description="Gravimetric/volumetric soil moisture (%)")

    source_type: str = Field(
        "farmer_reported",
        description="Source provenance: measured_lab_report, farmer_reported, or estimated_regional",
    )
    measured_at: Optional[datetime] = Field(None, description="Date of lab soil sampling")
    save_report: bool = Field(True, description="Whether to persist report to database")


class StageNutrientRecommendation(BaseModel):
    """Crop- and stage-specific fertigation & soil amendment guidance."""
    crop_name: str
    growth_stage: str
    stage_label: Dict[str, str]
    recommended_npk_ratio: str
    nutrient_guidance: Dict[str, List[str]]
    micronutrient_advice: Dict[str, List[str]]
    amendment_advice: Dict[str, List[str]]


class SoilAnalysisResponse(BaseModel):
    """Complete soil intelligence output with strict measurement honesty."""
    report_id: Optional[int] = None
    crop_name: str
    growth_stage: str
    soil_type: Optional[str] = None
    source_type: str
    measured_parameters: List[str] = Field(default_factory=list)
    unmeasured_parameters: List[str] = Field(default_factory=list)
    parameter_evaluations: List[SoilParameterEvaluation] = Field(default_factory=list)
    regional_baseline_context: Optional[Dict[str, Any]] = None
    stage_recommendations: StageNutrientRecommendation
    overall_soil_health_summary: Dict[str, str]
    data_honesty_notice: Dict[str, str]
    citations: List[Dict[str, str]]
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class SoilReportRecordSchema(BaseModel):
    """Serialized persisted SoilReport database entity."""
    id: int
    user_id: Optional[int] = None
    farm_id: Optional[int] = None
    crop_name: Optional[str] = None
    growth_stage: Optional[str] = None
    soil_type: Optional[str] = None
    ph: Optional[float] = None
    ec_ds_m: Optional[float] = None
    organic_carbon_pct: Optional[float] = None
    nitrogen_kg_ha: Optional[float] = None
    phosphorus_kg_ha: Optional[float] = None
    potassium_kg_ha: Optional[float] = None
    zinc_ppm: Optional[float] = None
    iron_ppm: Optional[float] = None
    boron_ppm: Optional[float] = None
    sulphur_ppm: Optional[float] = None
    manganese_ppm: Optional[float] = None
    copper_ppm: Optional[float] = None
    soil_moisture_pct: Optional[float] = None
    source_type: str
    measured_parameters: List[str] = Field(default_factory=list)
    raw_report_filename: Optional[str] = None
    measured_at: Optional[datetime] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SoilReportDetailResponse(BaseModel):
    """Persisted report combined with live ICAR/MPKV interpretation."""
    report: SoilReportRecordSchema
    analysis: SoilAnalysisResponse
