from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class FarmBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    area: float = Field(..., gt=0, description="Area in acres or hectares")
    soil_type: str = Field(..., min_length=1, max_length=100)
    irrigation: str = Field(..., min_length=1, max_length=100)
    village: Optional[str] = Field(None, max_length=120)
    taluka: Optional[str] = Field(None, max_length=120)
    district: Optional[str] = Field(None, max_length=120)
    state: str = Field("Maharashtra", max_length=80)
    country: str = Field("IN", max_length=8)
    location_consent: bool = False
    latitude: Optional[float] = Field(None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(None, ge=-180.0, le=180.0)


class FarmCreate(FarmBase):
    pass


class FarmUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    area: Optional[float] = Field(None, gt=0)
    soil_type: Optional[str] = Field(None, min_length=1, max_length=100)
    irrigation: Optional[str] = Field(None, min_length=1, max_length=100)
    village: Optional[str] = Field(None, max_length=120)
    taluka: Optional[str] = Field(None, max_length=120)
    district: Optional[str] = Field(None, max_length=120)
    state: Optional[str] = Field(None, max_length=80)
    country: Optional[str] = Field(None, max_length=8)
    location_consent: Optional[bool] = None
    latitude: Optional[float] = Field(None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(None, ge=-180.0, le=180.0)


class FarmResponse(FarmBase):
    id: int
    user_id: int
    location_consent_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
