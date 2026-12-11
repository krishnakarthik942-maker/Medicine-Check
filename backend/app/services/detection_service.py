from pathlib import Path
import time
import uuid
from typing import Dict, Optional
from sqlalchemy.orm import Session
from app.config import get_settings
from app.schemas.detection import DetectionResultResponse
from app.services import ocr_service, matching_service, catalogue_matching_service

settings = get_settings()

# In-memory store for recent detection results (suitable for single-instance; can be moved to DB/Redis)
_DETECTION_RESULTS: Dict[str, DetectionResultResponse] = {}


def analyze_package(
    db: Session,
    image_bytes: Optional[bytes] = None,
    filename: Optional[str] = None,
    manual_text: Optional[str] = None,
) -> DetectionResultResponse:
    t0 = time.perf_counter()
    raw_text = ""
    line_evidence = []
    ocr_available = True

    if image_bytes and filename:
        if settings.DEBUG:
            debug_dir = Path(settings.UPLOAD_DIR) / "debug"
            debug_dir.mkdir(parents=True, exist_ok=True)
            ext = Path(filename).suffix or ".bin"
            (debug_dir / f"last_upload{ext}").write_bytes(image_bytes)
        ocr_text, line_evidence, ocr_available = ocr_service.run_ocr_multi_psm_with_evidence(image_bytes)
        raw_text = ocr_text

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

    if manual_text and manual_text.strip():
        raw_text = f"{raw_text}\n{manual_text.strip()}".strip()

    extracted = ocr_service.extract_fields_from_text(raw_text, line_evidence=line_evidence)
    matched_med = matching_service.find_best_medicine_match(db, extracted)
    analysis = matching_service.analyze_indicators(extracted, matched_med)

    matched_med_dict = None
    if matched_med:
        matched_med_dict = {
            "id": matched_med.id,
            "brand_name": matched_med.brand_name,
            "generic_name": matched_med.generic_name,
            "strength": matched_med.strength,
            "dosage_form": matched_med.dosage_form,
            "manufacturer": matched_med.manufacturer,
            "verification_status": matched_med.verification_status.value,
            "source_name": matched_med.source_name,
        }

    detection_id = str(uuid.uuid4())
    result = DetectionResultResponse(
        detection_id=detection_id,
        category_code=analysis["category_code"],
        category_label=analysis["category_label"],
        extracted_fields=extracted,
        matched_medicine=matched_med_dict,
        matched_fields=analysis["matched_fields"],
        mismatched_fields=analysis["mismatched_fields"],
        missing_fields=analysis["missing_fields"],
        suspicious_indicators=analysis["suspicious_indicators"],
        explanation=analysis["explanation"],
        recommended_next_steps=analysis["recommended_next_steps"],
        safety_disclaimer=analysis["safety_disclaimer"],
        catalogue_match=catalogue_matching_service.match_catalogue(db, extracted),
        debug_diagnostics=(
            {
                "ocr_available": ocr_available,
                "raw_ocr_text": raw_text,
                "processing_ms": elapsed_ms,
            }
            if settings.DEBUG
            else None
        ),
    )
    _DETECTION_RESULTS[detection_id] = result
    return result


def get_detection_result(detection_id: str) -> Optional[DetectionResultResponse]:
    return _DETECTION_RESULTS.get(detection_id)


def analyze_package_views(
    db: Session,
    views: Dict[str, bytes],
) -> DetectionResultResponse:
    """Process front/back/side views of one medicine package independently and combine evidence."""
    t0 = time.perf_counter()
    combined_lines = []
    combined_evidence = []
    any_ocr_ok = False
    per_view_fields = {}

    for view_name, img_bytes in views.items():
        if not img_bytes:
            continue
        txt, recs, ok = ocr_service.run_ocr_multi_psm_with_evidence(img_bytes)
        if ok:
            any_ocr_ok = True
        if txt:
            combined_lines.append(txt)
        for rec in recs:
            rec_copy = dict(rec)
            rec_copy["source_view"] = view_name
            combined_evidence.append(rec_copy)
        per_view_fields[view_name] = ocr_service.extract_fields_from_text(txt, line_evidence=recs)

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    raw_text = "\n".join(combined_lines).strip()
    extracted = ocr_service.extract_fields_from_text(raw_text, line_evidence=combined_evidence)

    # Detect cross-view conflicts
    conflict_notes = []
    for fname in ["brand_name", "generic_name", "strength", "manufacturer", "batch_number", "mfg_date", "exp_date"]:
        view_vals = []
        for vn, vf in per_view_fields.items():
            v = getattr(vf, fname, None)
            if v:
                view_vals.append((vn, v))
        norm_set = {v.strip().lower().replace(" ", "") for _, v in view_vals}
        if len(norm_set) > 1:
            detail = ", ".join(f"{vn}: {v}" for vn, v in view_vals)
            conflict_notes.append(f"Conflicting {fname} across views ({detail})")
            ev = extracted.field_evidence.get(fname)
            if ev:
                ev.status = "UNCERTAIN"
                ev.reason = f"Conflicting values across views ({detail})"
    matched_med = matching_service.find_best_medicine_match(db, extracted)
    analysis = matching_service.analyze_indicators(extracted, matched_med)

    matched_med_dict = None
    if matched_med:
        matched_med_dict = {
            "id": matched_med.id,
            "brand_name": matched_med.brand_name,
            "generic_name": matched_med.generic_name,
            "strength": matched_med.strength,
            "dosage_form": matched_med.dosage_form,
            "manufacturer": matched_med.manufacturer,
            "verification_status": matched_med.verification_status.value,
            "source_name": matched_med.source_name,
        }

    detection_id = str(uuid.uuid4())
    result = DetectionResultResponse(
        detection_id=detection_id,
        category_code=analysis["category_code"],
        category_label=analysis["category_label"],
        extracted_fields=extracted,
        matched_medicine=matched_med_dict,
        matched_fields=analysis["matched_fields"],
        mismatched_fields=analysis["mismatched_fields"],
        missing_fields=analysis["missing_fields"],
        suspicious_indicators=analysis["suspicious_indicators"],
        explanation=analysis["explanation"],
        recommended_next_steps=analysis["recommended_next_steps"],
        safety_disclaimer=analysis["safety_disclaimer"],
        catalogue_match=catalogue_matching_service.match_catalogue(db, extracted),
        debug_diagnostics=(
            {
                "ocr_available": any_ocr_ok,
                "raw_ocr_text": raw_text,
                "processing_ms": elapsed_ms,
                "views_processed": list(views.keys()),
            }
            if settings.DEBUG
            else None
        ),
    )
    _DETECTION_RESULTS[detection_id] = result
    return result
