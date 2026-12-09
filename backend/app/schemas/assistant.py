"""PikVaidya AI — Agricultural RAG Assistant Schemas.
=================================================
Pydantic v2 schemas for conversational agricultural queries, multimodal inputs,
and LLM agent tool orchestration responses.
"""

from datetime import datetime
from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field, ConfigDict, model_validator


class ChatQueryRequest(BaseModel):
    message: Optional[str] = Field(None, description="Farmer's conversational question in Marathi, Hindi, or English")
    query: Optional[str] = Field(None, description="Query alias for message")
    session_id: Optional[str] = Field(None, description="Optional UUID to continue previous dialogue session")
    client_session_key: Optional[str] = Field(None, description="Optional client session key for anonymous persistence")
    crop: Optional[str] = Field("sugarcane", description="Target crop context")
    diagnosis_id: Optional[int] = Field(None, description="Optional ID of prior diagnosis to bind into context")
    farm_id: Optional[int] = Field(None, description="Optional ID of farm to bind GPS and microclimate into context")
    preferred_language: Optional[str] = Field(None, description="Preferred response language ('mr', 'hi', 'en')")
    language: Optional[str] = Field(None, description="Language code alias")
    diagnostic_context: Optional[Dict[str, Any]] = Field(None, description="Optional foliar diagnostic findings")
    weather_context: Optional[Dict[str, Any]] = Field(None, description="Optional live weather conditions")

    @model_validator(mode="before")
    @classmethod
    def populate_message(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if "query" in data and not data.get("message"):
                data["message"] = data["query"]
            elif "message" in data and not data.get("query"):
                data["query"] = data["message"]
        return data


class ToolExecutionTrace(BaseModel):
    tool_name: str = Field(..., description="Name of the invoked tool (e.g., crop_diagnosis_tool, weather_risk_tool)")
    status: str = Field(default="SUCCESS", description="Execution status: SUCCESS, SKIPPED, or FAILED")
    summary: str = Field(..., description="Summary of tool execution output")
    latency_ms: float = Field(default=0.0, description="Execution duration in milliseconds")


class MultimodalChatRequest(BaseModel):
    message: Optional[str] = Field(None, description="Farmer text query")
    image_base64: Optional[str] = Field(None, description="Base64 encoded JPEG/PNG foliar image")
    images_base64: List[str] = Field(default_factory=list, description="List of multiple base64 encoded images")
    image_filename: Optional[str] = Field(None, description="Optional filename of uploaded image")
    pdf_base64: Optional[str] = Field(None, description="Base64 encoded PDF agricultural document or soil card")
    pdf_filename: Optional[str] = Field(None, description="Optional filename of uploaded PDF")
    voice_transcript: Optional[str] = Field(None, description="Transcribed voice speech in Marathi/Hindi/English")
    session_id: Optional[str] = Field(None, description="Dialogue session ID for conversational memory")
    client_session_key: Optional[str] = Field(None, description="Client session key for anonymous persistent threads & memory")
    save_memory: bool = Field(True, description="Whether to persist extracted farm context into FarmerMemory")
    crop: Optional[str] = Field(None, description="Target crop (sugarcane, tomato, onion, or auto)")
    farm_id: Optional[int] = Field(None, description="Optional farm ID to bind GPS coordinates")
    diagnosis_id: Optional[int] = Field(None, description="Optional prior diagnosis ID to bind")
    language: Optional[str] = Field(None, description="Preferred language code ('mr', 'hi', 'en')")
    latitude: Optional[float] = Field(None, description="WGS84 GPS latitude")
    longitude: Optional[float] = Field(None, description="WGS84 GPS longitude")
    district: Optional[str] = Field(None, description="Optional Maharashtra district name (e.g. Pune, Kolhapur)")
    soil_data: Optional[Dict[str, Any]] = Field(None, description="Optional measured soil parameters (pH, EC, OC, N, P, K, etc.)")
    expenses: Optional[List[Dict[str, Any]]] = Field(None, description="Optional farm expenses for profitability calculation")
    sale_price_per_unit: Optional[float] = Field(None, description="Optional expected selling price per tonne (INR)")
    farm_area_acres: Optional[float] = Field(None, description="Optional cultivated plot area in acres")
    edit_message_id: Optional[int] = Field(None, description="Optional message ID to edit/truncate thread from before re-running")


class MultimodalChatResponse(BaseModel):
    session_id: str
    query: str
    language: str
    reply: str
    answer: str
    tools_invoked: List[ToolExecutionTrace] = Field(default_factory=list)
    diagnostic_result: Optional[Dict[str, Any]] = None
    diagnostic_results: List[Dict[str, Any]] = Field(default_factory=list)
    weather_result: Optional[Dict[str, Any]] = None
    surveillance_result: Optional[Dict[str, Any]] = None
    irrigation_result: Optional[Dict[str, Any]] = None
    ecosystem_result: Optional[Dict[str, Any]] = None
    soil_result: Optional[Dict[str, Any]] = None
    yield_result: Optional[Dict[str, Any]] = None
    economics_result: Optional[Dict[str, Any]] = None
    clarification_needed: Optional[str] = None
    farmer_memory: Optional[Dict[str, Any]] = None
    weather_limitation: Optional[str] = None
    sources: List[Dict[str, str]] = Field(default_factory=list)
    retrieved_sources: List[Dict[str, str]] = Field(default_factory=list)
    key_recommendations: List[str] = Field(default_factory=list)
    is_grounded: bool = True
    statutory_disclaimer: str
    active_crop: Optional[str] = None
    active_disease: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ChatQueryResponse(BaseModel):
    session_id: str
    query: str
    language: str
    answer: str
    reply: Optional[str] = None
    key_recommendations: List[str]
    retrieved_sources: List[Dict[str, str]]
    sources: Optional[List[Dict[str, str]]] = None
    is_grounded: bool
    statutory_disclaimer: str
    active_crop: Optional[str] = None
    active_disease: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class KnowledgeChunkResponse(BaseModel):
    chunk_id: str
    disease_id: str
    crop: str
    disease_name: str
    scientific_name: str
    section: str
    language: str
    snippet: str
    metadata: Dict[str, Any]

    model_config = ConfigDict(from_attributes=True)


class ConversationMessageSchema(BaseModel):
    id: int
    thread_id: int
    role: str
    content: str
    language: str
    attachments_json: Optional[Any] = None
    tools_json: Optional[Any] = None
    sources_json: Optional[Any] = None
    structured_data_json: Optional[Dict[str, Any]] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationThreadSummarySchema(BaseModel):
    id: int
    session_id: str
    title: Optional[str] = None
    language: str
    active_crop: Optional[str] = None
    active_disease: Optional[str] = None
    active_farm_id: Optional[int] = None
    message_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationThreadRenameRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    client_key: Optional[str] = None
    client_session_key: Optional[str] = None


class ConversationThreadDetailSchema(BaseModel):
    id: int
    session_id: str
    title: Optional[str] = None
    language: str
    active_crop: Optional[str] = None
    active_disease: Optional[str] = None
    active_farm_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    messages: List[ConversationMessageSchema] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class FarmerMemoryUpdateRequest(BaseModel):
    """Accepts both frontend field names and backend field names for maximum compatibility."""
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    client_session_key: Optional[str] = None
    consent_granted: Optional[bool] = None
    clear_memory: bool = False

    # Backend canonical fields
    farmer_location: Optional[str] = None
    district: Optional[str] = None
    farm_size_acres: Optional[float] = Field(None, ge=0.0)
    active_crop: Optional[str] = None
    crop_variety: Optional[str] = None
    sowing_date: Optional[str] = None
    growth_stage: Optional[str] = None
    soil_type: Optional[str] = None
    irrigation_system: Optional[str] = None
    water_availability: Optional[str] = None
    fertilizer_history: Optional[Any] = None
    pesticide_history: Optional[Any] = None
    previous_disease_observations: Optional[Any] = None
    budget_constraints: Optional[str] = None
    farming_preferences: Optional[str] = None

    # Frontend alias fields (accepted and mapped via model_validator)
    farmer_name: Optional[str] = Field(None, exclude=True)  # maps to farmer_location
    mobile: Optional[str] = Field(None, exclude=True)       # stored in farming_preferences
    primary_crop: Optional[str] = Field(None, exclude=True) # maps to active_crop
    memory_consent: Optional[bool] = Field(None, exclude=True)  # maps to consent_granted
    location_consent: Optional[bool] = Field(None, exclude=True)  # informational only
    irrigation: Optional[str] = Field(None, exclude=True)   # maps to irrigation_system

    @model_validator(mode="after")
    def map_frontend_aliases(self) -> "FarmerMemoryUpdateRequest":
        # Map frontend field names to backend canonical names
        if self.farmer_name is not None and self.farmer_location is None:
            self.farmer_location = self.farmer_name
        if self.primary_crop is not None and self.active_crop is None:
            self.active_crop = self.primary_crop
        if self.memory_consent is not None and self.consent_granted is None:
            self.consent_granted = self.memory_consent
        if self.irrigation is not None and self.irrigation_system is None:
            self.irrigation_system = self.irrigation
        # Append mobile to farming_preferences if provided
        if self.mobile and self.mobile.strip():
            existing = self.farming_preferences or ""
            if f"mobile:{self.mobile}" not in existing:
                self.farming_preferences = (
                    f"mobile:{self.mobile.strip()}" + (f"; {existing}" if existing else "")
                )
        return self


class FarmerMemoryResponse(BaseModel):
    id: Optional[int] = None
    user_id: Optional[int] = None
    client_session_key: Optional[str] = None
    consent_granted: bool = True
    farmer_location: Optional[str] = None
    district: Optional[str] = None
    farm_size_acres: Optional[float] = None
    active_crop: Optional[str] = None
    crop_variety: Optional[str] = None
    sowing_date: Optional[str] = None
    growth_stage: Optional[str] = None
    soil_type: Optional[str] = None
    irrigation_system: Optional[str] = None
    water_availability: Optional[str] = None
    fertilizer_history: Optional[Any] = None
    pesticide_history: Optional[Any] = None
    previous_disease_observations: Optional[Any] = None
    budget_constraints: Optional[str] = None
    farming_preferences: Optional[str] = None
    updated_at: Optional[datetime] = None

    # Frontend-compatible alias fields (populated from canonical fields)
    farmer_name: Optional[str] = None
    primary_crop: Optional[str] = None
    memory_consent: Optional[bool] = None
    irrigation: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="after")
    def populate_frontend_aliases(self) -> "FarmerMemoryResponse":
        """Mirror backend fields into frontend-expected aliases for seamless UI compatibility."""
        if self.farmer_name is None and self.farmer_location:
            self.farmer_name = self.farmer_location
        if self.primary_crop is None and self.active_crop:
            self.primary_crop = self.active_crop
        if self.memory_consent is None:
            self.memory_consent = self.consent_granted
        if self.irrigation is None and self.irrigation_system:
            self.irrigation = self.irrigation_system
        return self
