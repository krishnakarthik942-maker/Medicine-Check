from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict
from app.models.medicine import VerificationStatus


class MedicineBase(BaseModel):
    brand_name: str = Field(..., min_length=1, max_length=255)
    generic_name: str = Field(..., min_length=1, max_length=255)
    active_ingredients: str = Field(..., min_length=1)
    strength: str = Field(..., min_length=1, max_length=120)
    dosage_form: str = Field(..., min_length=1, max_length=120)
    manufacturer: str = Field(..., min_length=1, max_length=255)
    manufacturer_address: Optional[str] = None
    product_identifier: Optional[str] = None

    approved_uses: Optional[str] = None
    common_side_effects: Optional[str] = None
    warnings: Optional[str] = None
    interactions: Optional[str] = None
    storage_information: Optional[str] = None
    prescription_category: Optional[str] = None

    source_name: str = Field(..., min_length=1, max_length=255)
    source_url: Optional[str] = None
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED


class MedicineCreate(MedicineBase):
    pass


class MedicineUpdate(BaseModel):
    brand_name: Optional[str] = None
    generic_name: Optional[str] = None
    active_ingredients: Optional[str] = None
    strength: Optional[str] = None
    dosage_form: Optional[str] = None
    manufacturer: Optional[str] = None
    manufacturer_address: Optional[str] = None
    product_identifier: Optional[str] = None
    approved_uses: Optional[str] = None
    common_side_effects: Optional[str] = None
    warnings: Optional[str] = None
    interactions: Optional[str] = None
    storage_information: Optional[str] = None
    prescription_category: Optional[str] = None
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    verification_status: Optional[VerificationStatus] = None


class MedicineResponse(MedicineBase):
    id: int
    last_verified_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MedicineSourceResponse(BaseModel):
    id: int
    brand_name: str
    source_name: str
    source_url: Optional[str] = None
    verification_status: VerificationStatus
    last_verified_at: Optional[datetime] = None


class MedicineSearchResponse(BaseModel):
    total: int
    items: List[MedicineResponse]
