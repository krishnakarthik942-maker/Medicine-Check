"""Package detection orchestration service (OCR + conservative catalogue lookup + expiry checks)."""

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.matching.package_parser import (
    extract_ocr_medicine_identity,
    extract_package_fields_from_text,
    merge_view_fields,
    split_composition_and_strengths,
    validate_dates,
)
from app.ocr.package_ocr import extract_edge_and_red_crops_text, extract_package_text
from app.repositories.admin_repo import AdminRepository
from app.repositories.medicine_repo import MedicineRepository


def _is_exact_product_match(ocr_text: str, ocr_identity: Dict[str, Any], cat_item: Dict[str, Any]) -> bool:
    norm_ocr = " ".join((ocr_text or "").lower().replace("-", " ").split())
    cat_brand = " ".join((cat_item.get("brand_name") or "").lower().replace("-", " ").split())
    if not cat_brand or cat_brand not in norm_ocr:
        return False
    ocr_mfg = (ocr_identity.get("manufacturer") or "").lower()
    cat_mfg = (cat_item.get("manufacturer") or "").lower()
    if ocr_mfg and cat_mfg:
        ocr_first = ocr_mfg.replace("pt.", "").strip().split()[0] if ocr_mfg.replace("pt.", "").strip() else ""
        if ocr_first and len(ocr_first) >= 4 and ocr_first not in cat_mfg and cat_mfg.split()[0] not in ocr_mfg:
            return False
    return True


def analyze_package_views(
    db_path: Optional[Path],
    views: List[Tuple[str, str, bytes]],
    manual_text: Optional[str] = None,
    manual_batch: Optional[str] = None,
    manual_mfg: Optional[str] = None,
    manual_exp: Optional[str] = None,
    log_event: bool = True,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Analyze 1+ package photographs (Front/Back/Side) and return normalized detection response."""
    med_repo = MedicineRepository(db_path)
    seen_hashes: Dict[str, str] = {}
    view_outputs: List[Tuple[str, str, float]] = []
    per_view_pkg: List[Tuple[str, Dict[str, Any]]] = []
    ocr_confidences: List[float] = []

    for view_label, fname, raw_bytes in views:
        digest = hashlib.sha256(raw_bytes).hexdigest()
        if digest in seen_hashes:
            view_outputs.append((view_label, seen_hashes[digest], 0.0))
            per_view_pkg.append((view_label, extract_package_fields_from_text(seen_hashes[digest])))
            continue
        ocr_res = extract_package_text(raw_bytes, fname)
        main_txt = str(ocr_res["text"])
        main_pkg = extract_package_fields_from_text(main_txt)
        # Skip heavy border/red-ink crop passes if main pass already found batch + mfg + exp
        has_all_pkg_meta = bool(main_pkg.get("batch_number") and main_pkg.get("mfg_date") and main_pkg.get("exp_date"))
        edge_txt = "" if has_all_pkg_meta else extract_edge_and_red_crops_text(raw_bytes)
        combined_view_txt = f"{main_txt} {edge_txt}".strip()
        seen_hashes[digest] = combined_view_txt
        if ocr_res["confidence"]:
            ocr_confidences.append(float(ocr_res["confidence"]))
        view_outputs.append((view_label, combined_view_txt, float(ocr_res["confidence"])))
        per_view_pkg.append((view_label, extract_package_fields_from_text(combined_view_txt)))

    raw_ocr_text = " | ".join(f"[{lbl}] {txt}" for lbl, txt, _ in view_outputs if txt).strip()
    plain_ocr_text = " ".join(txt for _, txt, _ in view_outputs if txt).strip()

    used_manual = bool(manual_text and manual_text.strip())
    effective_text = (manual_text.strip() + " " + plain_ocr_text).strip() if used_manual else plain_ocr_text

    ocr_identity = extract_ocr_medicine_identity(effective_text, db_path=db_path)
    merged_pkg, pkg_sources, pkg_conflicts = merge_view_fields(per_view_pkg)
    if used_manual:
        man_pkg = extract_package_fields_from_text(manual_text.strip())
        for k in ("batch_number", "mfg_date", "exp_date"):
            if man_pkg.get(k) and not merged_pkg.get(k):
                merged_pkg[k] = man_pkg[k]
                pkg_sources[k] = "User-confirmed"

    if manual_batch and manual_batch.strip():
        merged_pkg["batch_number"] = manual_batch.strip()
        pkg_sources["batch_number"] = "User-confirmed"
    if manual_mfg and manual_mfg.strip():
        merged_pkg["mfg_date"] = manual_mfg.strip()
        pkg_sources["mfg_date"] = "User-confirmed"
    if manual_exp and manual_exp.strip():
        merged_pkg["exp_date"] = manual_exp.strip()
        pkg_sources["exp_date"] = "User-confirmed"

    expiry_validation = validate_dates(merged_pkg.get("mfg_date", ""), merged_pkg.get("exp_date", ""))

    # Conservative database lookup: NEVER overwrite physical OCR brand with a different catalogue brand
    cat_candidate = med_repo.match_ocr_text(effective_text)
    if not cat_candidate and ocr_identity.get("generic_name"):
        cat_candidate = med_repo.match_ocr_text(ocr_identity["generic_name"])
    exact_match = bool(cat_candidate and _is_exact_product_match(effective_text, ocr_identity, cat_candidate))

    field_sources: Dict[str, str] = {}
    catalogue_derived_fields: List[str] = []
    same_composition_candidates: List[Dict[str, Any]] = []

    if exact_match and cat_candidate is not None:
        cat_generic, cat_strength = split_composition_and_strengths(cat_candidate.get("active_ingredients") or "")
        extracted_fields = {
            "brand_name": ocr_identity.get("brand_name") or cat_candidate.get("brand_name") or "",
            "generic_name": ocr_identity.get("generic_name") or cat_candidate.get("generic_name") or cat_generic or "",
            "active_ingredients": ocr_identity.get("active_ingredients") or cat_candidate.get("active_ingredients") or "",
            "strength": ocr_identity.get("strength") or cat_candidate.get("strength") or cat_strength or "",
            "dosage_form": ocr_identity.get("dosage_form") or cat_candidate.get("dosage_form") or "",
            "manufacturer": ocr_identity.get("manufacturer") or cat_candidate.get("manufacturer") or "",
            "batch_number": merged_pkg.get("batch_number") or "",
            "mfg_date": merged_pkg.get("mfg_date") or "",
            "exp_date": merged_pkg.get("exp_date") or "",
        }
        for key in ("brand_name", "generic_name", "active_ingredients", "strength", "dosage_form", "manufacturer"):
            val = extracted_fields[key]
            if not val:
                field_sources[key] = "Not detected"
            elif ocr_identity.get(key):
                field_sources[key] = "User-confirmed" if used_manual and not plain_ocr_text else "OCR-extracted"
            else:
                field_sources[key] = "Catalogue-derived"
                catalogue_derived_fields.append(key)
    else:
        extracted_fields = {
            "brand_name": ocr_identity.get("brand_name") or "",
            "generic_name": ocr_identity.get("generic_name") or "",
            "active_ingredients": ocr_identity.get("active_ingredients") or "",
            "strength": ocr_identity.get("strength") or "",
            "dosage_form": ocr_identity.get("dosage_form") or "",
            "manufacturer": ocr_identity.get("manufacturer") or "",
            "batch_number": merged_pkg.get("batch_number") or "",
            "mfg_date": merged_pkg.get("mfg_date") or "",
            "exp_date": merged_pkg.get("exp_date") or "",
        }
        for key in ("brand_name", "generic_name", "active_ingredients", "strength", "dosage_form", "manufacturer"):
            if extracted_fields[key]:
                field_sources[key] = (
                    "Catalogue/Synonym-derived"
                    if key == "generic_name" and ocr_identity.get("composition_source")
                    else ("User-confirmed" if used_manual and not plain_ocr_text else "OCR-extracted")
                )
            else:
                field_sources[key] = "Not detected"
        if ocr_identity.get("generic_name"):
            same_composition_candidates = med_repo.find_same_composition_candidates(ocr_identity["generic_name"], limit=5)

    for k in ("batch_number", "mfg_date", "exp_date"):
        field_sources[k] = pkg_sources.get(k) or "Not detected"

    missing_fields: List[str] = []
    if not extracted_fields["brand_name"]:
        missing_fields.append("Brand name")
    if not extracted_fields["generic_name"]:
        missing_fields.append("Generic name")
    if not extracted_fields["active_ingredients"]:
        missing_fields.append("Active ingredients")
    if not extracted_fields["strength"]:
        missing_fields.append("Strength")
    if not extracted_fields["dosage_form"]:
        missing_fields.append("Dosage form")
    if not extracted_fields["manufacturer"]:
        missing_fields.append("Manufacturer")
    if not extracted_fields["batch_number"]:
        missing_fields.append("Batch number")
    if not extracted_fields["mfg_date"]:
        missing_fields.append("Manufacturing date")
    if not extracted_fields["exp_date"]:
        missing_fields.append("Expiry date")

    unlabelled_dates = merged_pkg.get("unlabelled_dates") or []
    conf = round(sum(ocr_confidences) / len(ocr_confidences), 2) if ocr_confidences else (0.75 if (exact_match or extracted_fields["active_ingredients"]) else 0.0)

    if exact_match:
        status_label = "MATCHED"
        cat_code = "A"
        cat_label = "Matched in Medicine Catalogue"
        explanation = f"Exact product match: {cat_candidate['brand_name']} ({cat_candidate.get('manufacturer') or 'Unknown manufacturer'}). Check batch, dates, and warnings carefully."
    elif extracted_fields["active_ingredients"] or extracted_fields["brand_name"]:
        status_label = "UNVERIFIED"
        cat_code = "C"
        cat_label = "Extracted from Packaging (Not in Local Catalogue)"
        explanation = (
            f"Identified package details from OCR ({extracted_fields['brand_name'] or extracted_fields['generic_name']}). "
            "No exact brand/manufacturer record matched the local catalogue."
        )
    else:
        status_label = "UNVERIFIED"
        cat_code = "C"
        cat_label = "Unverified / Insufficient OCR Data"
        explanation = "Could not extract clear medicine text from the uploaded image(s). Upload a sharper close-up or confirm printed values manually."

    suspicious_indicators: List[str] = list(pkg_conflicts) + list(expiry_validation["warnings"])
    if unlabelled_dates and (not extracted_fields["mfg_date"] or not extracted_fields["exp_date"]):
        suspicious_indicators.append(
            f"Unlabelled date tokens detected ({', '.join(unlabelled_dates)}). Confirm which is Mfg Date and Exp Date manually."
        )

    result: Dict[str, Any] = {
        "report_id": f"MC-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        "analyzed_at": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"),
        "status": status_label,
        "category_code": cat_code,
        "category_label": cat_label,
        "confidence": conf,
        "explanation": explanation,
        "extracted_text": raw_ocr_text,
        "extracted_fields": extracted_fields,
        "field_sources": field_sources,
        "catalogue_derived_fields": catalogue_derived_fields,
        "catalogue_match": cat_candidate if exact_match else None,
        "same_composition_candidates": same_composition_candidates,
        "detected_unlabelled_dates": unlabelled_dates,
        "expiry_status": expiry_validation["expiry_status"],
        "expiry_note": expiry_validation["expiry_note"],
        "conflicts": pkg_conflicts,
        "missing_fields": missing_fields,
        "suspicious_indicators": suspicious_indicators,
        "recommended_next_steps": [
            "Compare extracted active ingredients, strength, batch number, and expiry date against your physical strip and prescription.",
            "If batch or expiry dates are faint or unlabelled, upload a close-up photo or confirm them manually.",
        ],
        "disclaimer": (
            "Medicine-Check screening and catalogue matching are informational aids only and do not prove "
            "physical authenticity or clinical safety. Always consult a licensed pharmacist or physician."
        ),
    }
    if log_event and db_path:
        AdminRepository(db_path).log_package_screening(result, user_id=user_id)
    return result
