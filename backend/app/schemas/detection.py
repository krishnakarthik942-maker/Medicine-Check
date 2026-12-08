from typing import Optional, List, Dict, Any
from pydantic import BaseModel


class FieldEvidence(BaseModel):
    value: Optional[str] = None
    confidence: Optional[float] = None
    source_text: Optional[str] = None
    bbox: Optional[List[int]] = None
    source_view: Optional[str] = None
    status: str  # "EXTRACTED", "UNCERTAIN", or "NOT_DETECTED"
    reason: Optional[str] = None


class ExtractedFields(BaseModel):
    brand_name: Optional[str] = None
    generic_name: Optional[str] = None
    active_ingredients: Optional[str] = None
    strength: Optional[str] = None
    manufacturer: Optional[str] = None
    batch_number: Optional[str] = None
    mfg_date: Optional[str] = None
    exp_date: Optional[str] = None
    licence_number: Optional[str] = None
    raw_text: str = ""
    field_evidence: Dict[str, FieldEvidence] = {}


class DetectionResultResponse(BaseModel):
    detection_id: str
    category_code: str  # A, B, C, or D
    category_label: str
    extracted_fields: ExtractedFields
    matched_medicine: Optional[Dict[str, Any]] = None
    matched_fields: List[str] = []
    mismatched_fields: List[str] = []
    missing_fields: List[str] = []
    suspicious_indicators: List[str] = []
    explanation: str
    recommended_next_steps: List[str]
    safety_disclaimer: str
    catalogue_match: Optional[Dict[str, Any]] = None
    debug_diagnostics: Optional[Dict[str, Any]] = None
