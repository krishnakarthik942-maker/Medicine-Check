from typing import Optional, List, Literal
from pydantic import BaseModel, Field


class IngredientStrength(BaseModel):
    name: str = Field(..., min_length=1)
    strength: Optional[str] = None


class PrescriptionExtracted(BaseModel):
    medicine_name: Optional[str] = None
    active_ingredients: List[IngredientStrength] = []
    dosage_form: Optional[str] = None
    prescribed_dose: Optional[str] = None
    frequency: Optional[str] = None
    route: Optional[str] = None
    duration: Optional[str] = None
    raw_text: str = ""
    uncertain_fields: List[str] = []
    ocr_available: bool = True


class PrescriptionConfirmRequest(BaseModel):
    medicine_name: Optional[str] = None
    active_ingredients: List[IngredientStrength] = []
    dosage_form: Optional[str] = None
    prescribed_dose: Optional[str] = None
    frequency: Optional[str] = None
    route: Optional[str] = None
    duration: Optional[str] = None
    confirmed: bool = True


class PackageExtracted(BaseModel):
    medicine_name: Optional[str] = None
    active_ingredients: List[IngredientStrength] = []
    dosage_form: Optional[str] = None
    manufacturer: Optional[str] = None
    raw_text: str = ""
    uncertain_fields: List[str] = []
    ocr_available: bool = True


class PatientProfile(BaseModel):
    age_years: Optional[int] = Field(None, ge=0, le=120)
    weight_kg: Optional[float] = Field(None, gt=0, le=300)
    age_category: Optional[Literal["child", "adult", "older_adult"]] = None
    known_allergies: List[str] = []
    current_medicines: List[str] = []


class PrescriptionCompareRequest(BaseModel):
    prescription: PrescriptionConfirmRequest
    package: PackageExtracted
    patient_profile: Optional[PatientProfile] = None


class FieldComparison(BaseModel):
    field: str
    status: Literal["MATCHED", "MISMATCHED", "UNKNOWN"]
    prescription_value: Optional[str] = None
    package_value: Optional[str] = None
    note: str


class PrescriptionCompareResponse(BaseModel):
    result: Literal["SAME", "DIFFERENT", "NOT_MATCHED"]
    summary: str
    field_comparisons: List[FieldComparison]
    matched_fields: List[str]
    mismatched_fields: List[str]
    unknown_fields: List[str]
    safety_alerts: List[str] = []
    safety_warning: str


class AutoVerifyRow(BaseModel):
    field: str
    prescription: str
    package: str
    result: Literal["Match", "Mismatch", "Missing", "Uncertain"]


class AutoVerifyResponse(BaseModel):
    final_decision: Literal[
        "SAME",
        "DIFFERENT",
        "NOT_MATCHED",
        "INSUFFICIENT_INFORMATION",
    ] = "INSUFFICIENT_INFORMATION"
    decision_reasons: List[str] = []
    missing_information: List[str] = []
    prescription_medicine: Optional[str] = None
    package_medicine: Optional[str] = None
    outcome: Literal[
        "MATCHES PRESCRIPTION DETAILS",
        "DIFFERENT FROM PRESCRIPTION",
        "NOT ENOUGH INFORMATION",
    ]
    ingredient_outcome: Literal[
        "EXACT_INGREDIENT_MATCH",
        "SAME_INGREDIENT_DIFFERENT_STRENGTH",
        "PARTIAL_INGREDIENT_MATCH",
        "DIFFERENT_INGREDIENT",
        "COMBINATION_MISMATCH",
        "INSUFFICIENT_INFORMATION",
    ] = "INSUFFICIENT_INFORMATION"
    summary: str
    comparison_table: List[AutoVerifyRow]
    dosage_instructions: str
    intended_use_note: Optional[str] = None
    potential_alternative_note: Optional[str] = None
    safety_warning: str
    prescription_ocr_available: bool = True
    package_ocr_available: bool = True
    ocr_confidence: Optional[float] = None
    debug_diagnostics: Optional[dict] = None
