import re
from datetime import datetime
from difflib import SequenceMatcher
from typing import Optional, List, Tuple
from sqlalchemy.orm import Session
from app.models.medicine import Medicine
from app.schemas.detection import ExtractedFields


def _normalize(val: Optional[str]) -> str:
    if not val:
        return ""
    return re.sub(r"\s+", " ", val.strip().lower())


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()


def parse_expiry_date(exp_str: Optional[str]) -> Tuple[Optional[datetime], bool]:
    """Return (parsed_date, is_valid_format)."""
    if not exp_str:
        return None, False
    cleaned = exp_str.strip()
    for fmt in ("%m/%Y", "%m-%Y", "%m/%y", "%m-%y", "%b %Y", "%B %Y", "%b%Y", "%d/%m/%Y"):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt, True
        except ValueError:
            continue
    return None, False


def find_best_medicine_match(db: Session, extracted: ExtractedFields) -> Optional[Medicine]:
    medicines = db.query(Medicine).all()
    if not medicines:
        return None

    best_med = None
    best_score = 0.0

    for med in medicines:
        score = 0.0
        if extracted.brand_name:
            score += _similarity(extracted.brand_name, med.brand_name) * 0.4
        if extracted.generic_name:
            score += _similarity(extracted.generic_name, med.generic_name) * 0.25
        if extracted.strength:
            score += _similarity(extracted.strength, med.strength) * 0.2
        if extracted.manufacturer:
            score += _similarity(extracted.manufacturer, med.manufacturer) * 0.15

        if score > best_score and score >= 0.35:
            best_score = score
            best_med = med

    return best_med


def analyze_indicators(
    extracted: ExtractedFields,
    matched_med: Optional[Medicine],
) -> dict:
    matched_fields: List[str] = []
    mismatched_fields: List[str] = []
    missing_fields: List[str] = []
    suspicious_indicators: List[str] = []

    for field_name, label in [
        ("brand_name", "Brand Name"),
        ("generic_name", "Generic Name"),
        ("strength", "Strength"),
        ("manufacturer", "Manufacturer"),
        ("batch_number", "Batch Number"),
        ("exp_date", "Expiry Date"),
    ]:
        if not getattr(extracted, field_name):
            missing_fields.append(label)

    # Check expiry date
    is_expired = False
    if extracted.exp_date:
        exp_dt, valid_fmt = parse_expiry_date(extracted.exp_date)
        if not valid_fmt:
            suspicious_indicators.append(
                f"Unusual or unreadable expiry date format: '{extracted.exp_date}'."
            )
        elif exp_dt and exp_dt < datetime.now().replace(day=1):
            is_expired = True
            suspicious_indicators.append(
                f"Medicine appears expired (printed expiry: {extracted.exp_date})."
            )

    if matched_med:
        if extracted.brand_name:
            sim = _similarity(extracted.brand_name, matched_med.brand_name)
            if sim >= 0.85:
                matched_fields.append("Brand Name")
            else:
                mismatched_fields.append("Brand Name")
                suspicious_indicators.append(
                    f"Brand name '{extracted.brand_name}' differs from database record '{matched_med.brand_name}'."
                )

        if extracted.generic_name:
            if _normalize(extracted.generic_name) in _normalize(matched_med.generic_name):
                matched_fields.append("Generic Name")
            else:
                mismatched_fields.append("Generic Name")
                suspicious_indicators.append(
                    f"Generic name '{extracted.generic_name}' does not match '{matched_med.generic_name}'."
                )

        if extracted.strength:
            if _normalize(extracted.strength).replace(" ", "") == _normalize(matched_med.strength).replace(" ", ""):
                matched_fields.append("Strength")
            else:
                mismatched_fields.append("Strength")
                suspicious_indicators.append(
                    f"Strength '{extracted.strength}' differs from '{matched_med.strength}'."
                )

        if extracted.manufacturer:
            if _similarity(extracted.manufacturer, matched_med.manufacturer) >= 0.6:
                matched_fields.append("Manufacturer")
            else:
                mismatched_fields.append("Manufacturer")
                suspicious_indicators.append(
                    f"Manufacturer '{extracted.manufacturer}' differs from '{matched_med.manufacturer}'."
                )

    # Determine category A, B, C, or D
    if is_expired:
        category_code = "D"
        category_label = "Expired medicine information detected."
        explanation = (
            "The extracted expiry date indicates this medicine may be expired. "
            "Do not consume expired medication."
        )
    elif len(missing_fields) >= 4 and not matched_med:
        category_code = "C"
        category_label = "Insufficient information to assess."
        explanation = (
            "Too few readable fields were extracted from the image to perform a reliable comparison. "
            "Try taking a clearer, well-lit photo or verify directly with a pharmacist."
        )
    elif mismatched_fields or suspicious_indicators:
        category_code = "B"
        category_label = "Potentially suspicious packaging."
        explanation = (
            "One or more extracted details differ from the reference record or show suspicious indicators. "
            "Note that OCR misreads or regional packaging variations can also cause differences."
        )
    else:
        category_code = "A"
        category_label = "No obvious discrepancy detected."
        explanation = (
            "The readable packaging fields align with the reference database record and no expiry "
            "or mismatch indicators were found. However, a photo match never proves physical authenticity."
        )

    next_steps = [
        "Consult a licensed pharmacist or doctor if you have any doubts about this medicine.",
        "Check the physical seal, batch number, and expiry date directly on the package.",
        "If you suspect a counterfeit or substandard product, report it to the manufacturer or CDSCO.",
    ]

    return {
        "category_code": category_code,
        "category_label": category_label,
        "matched_fields": matched_fields,
        "mismatched_fields": mismatched_fields,
        "missing_fields": missing_fields,
        "suspicious_indicators": suspicious_indicators,
        "explanation": explanation,
        "recommended_next_steps": next_steps,
        "safety_disclaimer": (
            "Screening results are risk indicators only. A database match or photo analysis never "
            "conclusively proves physical authenticity."
        ),
    }
