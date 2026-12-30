from datetime import datetime
from typing import Literal, Optional, Dict, Any
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.models.diagnosis import DiagnosisSeverity, DiagnosisStatus


class DiagnosisBase(BaseModel):
    notes: Optional[str] = None
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    soil_moisture: Optional[float] = None


class DiagnosisCreate(DiagnosisBase):
    pass


class DiagnosisSummaryResponse(BaseModel):
    id: int
    crop_cycle_id: int
    crop_name: str
    disease_name_en: Optional[str] = None
    disease_name_mr: Optional[str] = None
    confidence: Optional[float] = None
    severity: Optional[DiagnosisSeverity] = None
    status: DiagnosisStatus
    health_trend: str = "not_evaluated"
    treatment_applied: Optional[str] = None
    image_path: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DiagnosisDetailResponse(BaseModel):
    id: int
    user_id: int
    crop_cycle_id: int
    crop_name: str
    image_path: str
    image_filename: str
    image_hash: str
    heatmap_path: Optional[str] = None
    
    # AI Diagnosis Fields
    disease_name_en: Optional[str] = None
    disease_name_mr: Optional[str] = None
    pathogen_type: Optional[str] = None
    confidence: Optional[float] = None
    severity: Optional[DiagnosisSeverity] = None
    affected_area_percentage: Optional[float] = None
    
    # Bilingual Advisory & Safety Status
    advisory_status: Optional[str] = None
    symptoms_en: Optional[str] = None
    symptoms_mr: Optional[str] = None
    recommendations_en: Optional[str] = None
    recommendations_mr: Optional[str] = None
    
    # Environmental telemetry
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    soil_moisture: Optional[float] = None
    
    status: DiagnosisStatus
    notes: Optional[str] = None
    parent_diagnosis_id: Optional[int] = None
    treatment_applied: Optional[str] = None
    health_trend: str = "not_evaluated"
    follow_up_notes: Optional[str] = None
    follow_up_history_json: Optional[str] = None
    verification_tier: str = "ai_predicted"
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DiagnosisFollowUpRequest(BaseModel):
    health_trend: Literal["improving", "worsening", "unchanged", "not_evaluated"]
    treatment_applied: Optional[str] = Field(None, max_length=255)
    actions_taken: Optional[str] = Field(None, max_length=500)
    follow_up_notes: Optional[str] = Field(None, max_length=1000)

    @model_validator(mode="after")
    def require_observation_for_trend(self):
        if self.health_trend != "not_evaluated" and not (self.follow_up_notes and self.follow_up_notes.strip()):
            raise ValueError(
                "Supporting field observation (follow_up_notes) is required before marking crop condition as improving, worsening, or unchanged."
            )
        return self


class DiagnosisFollowUpComparisonResponse(BaseModel):
    baseline_diagnosis_id: int
    followup_diagnosis: DiagnosisDetailResponse
    baseline_disease_en: Optional[str] = None
    followup_disease_en: Optional[str] = None
    confidence_delta: Optional[float] = None
    comparison_summary: str
    ground_truth_notice: str = (
        "Farmer-reported follow-up observations and AI screening comparisons are unverified field records, "
        "not confirmed scientific or laboratory ground truth."
    )


class PredictResponse(BaseModel):
    crop: str
    predicted_class: str
    confidence: float
    class_scores: Dict[str, float]
    model_version: str
    explanation_status: str
    heatmap_path: Optional[str] = None
    advisory_status: Optional[str] = None
    details: Optional[Dict[str, Any]] = None

    model_config = ConfigDict(from_attributes=True)


