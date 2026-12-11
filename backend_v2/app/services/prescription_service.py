"""Unified prescription OCR, single-package screening, and multi-medicine comparison service."""

import hashlib
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.matching.prescription_parser import (
    compare_multiple_packages_to_prescription,
    compare_package_to_prescription,
    extract_prescribed_medicines,
)
from app.ocr.engine import get_rapid_ocr
from app.ocr.handwriting_ocr import extract_handwritten_prescription_text
from app.repositories.admin_repo import AdminRepository
from app.services.detection_service import analyze_package_views


def redact_rx_ocr_text(text: str) -> str:
    red = re.sub(
        r"(?i)(Patient\s*Name\s*[:\-]?\s*|Name\s+of\s+P[a-z]*\s*[:\-]?\s*)([A-Za-z\s]{2,40}?)(?=\s+UHID|\s+Address|\s+Age|\n|$)",
        r"\1[REDACTED]",
        text or "",
    )
    red = re.sub(r"(?i)(UHID\s*[:\-]?\s*)[A-Z0-9\-]+", r"\1[REDACTED]", red)
    red = re.sub(r"(?i)(Ph(?:one)?\s*[:\-]?\s*)[\d\-\+\s]{7,18}", r"\1[REDACTED] ", red)
    red = re.sub(r"(?i)(Address\s*[:\-]?\s*)([^\n]{3,50})", r"\1[REDACTED]", red)
    return red


def extract_prescription(
    prescription_bytes: Optional[bytes],
    filename: str = "",
    manual_rx_text: Optional[str] = None,
) -> Dict[str, Any]:
    ocr_text = ""
    rx_conf = 0.0
    notice = ""
    if prescription_bytes:
        hw = extract_handwritten_prescription_text(prescription_bytes, get_rapid_ocr(), filename=filename)
        ocr_text = str(hw.get("text") or "")
        rx_conf = float(hw.get("confidence") or 0.0)
        notice = str(hw.get("notice") or "")

    used_manual = bool(manual_rx_text and manual_rx_text.strip())
    effective_text = (
        (manual_rx_text.strip() + ("\n" + ocr_text if ocr_text else "")).strip()
        if used_manual
        else ocr_text
    )
    items = extract_prescribed_medicines(effective_text)
    if used_manual:
        for it in items:
            if it.get("raw_line") and it["raw_line"] in (manual_rx_text or ""):
                it["source"] = "User-confirmed"
        if rx_conf == 0.0:
            rx_conf = 1.0

    return {
        "prescription_text": redact_rx_ocr_text(effective_text),
        "raw_ocr_only": redact_rx_ocr_text(ocr_text),
        "prescription_confidence": round(rx_conf, 2),
        "prescribed_medicines": items,
        "notice": notice,
    }


def verify_single_package_for_rx(
    db_path: Path,
    package_index: int,
    target_rx_id: str,
    views: List[Tuple[str, str, bytes]],
    manual_text: Optional[str] = None,
) -> Dict[str, Any]:
    hashes = [hashlib.sha256(b).hexdigest() for _, _, b in views if b]
    pkg_res = analyze_package_views(
        db_path=db_path,
        views=views,
        manual_text=manual_text,
        log_event=False,
    )
    fields = pkg_res["extracted_fields"]
    fields["sources"] = pkg_res["field_sources"]
    return {
        "package_index": package_index,
        "target_rx_id": target_rx_id,
        "image_hashes": hashes,
        "ocr_text": pkg_res["extracted_text"],
        "ocr_confidence": pkg_res["confidence"],
        "catalogue_status": pkg_res["status"],
        "details": fields,
        "expiry_info": {
            "expiry_status": pkg_res["expiry_status"],
            "expiry_note": pkg_res["expiry_note"],
        },
        "conflicts": pkg_res["conflicts"],
    }


def compare_multi_packages(
    db_path: Path,
    prescribed_medicines: List[Dict[str, Any]],
    packages: List[Dict[str, Any]],
    prescription_text: str = "",
    prescription_confidence: float = 0.0,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    cmp_out = compare_multiple_packages_to_prescription(prescribed_medicines, packages, db_path=db_path)
    out = {
        "report_id": f"RXM-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        "local_analyzed_at": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"),
        **cmp_out,
        "prescription_text": redact_rx_ocr_text(prescription_text),
        "prescription_confidence": prescription_confidence,
        "safety_warning": "Always verify medications with a licensed pharmacist or doctor. Expiry screening is separate from prescription equivalence.",
    }
    AdminRepository(db_path).log_prescription_verification("multi", out, user_id=user_id)
    return out


def verify_single_rx_vs_photos(
    db_path: Path,
    rx_bytes: Optional[bytes],
    rx_filename: str,
    pkg_views: List[Tuple[str, str, bytes]],
    prescription_text: str = "",
    manual_rx_text: str = "",
    package_text: str = "",
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    ext = extract_prescription(rx_bytes, filename=rx_filename, manual_rx_text=(manual_rx_text or prescription_text))
    pkg_res = analyze_package_views(db_path=db_path, views=pkg_views, manual_text=package_text, log_event=False)
    pkg_fields = pkg_res["extracted_fields"]
    pkg_fields["sources"] = pkg_res["field_sources"]

    # Unified comparison using the single shared engine (multi engine for 1 package + single item fallback)
    cmp_out = compare_package_to_prescription(ext["prescribed_medicines"], pkg_fields, pkg_res["extracted_text"])
    verdict = cmp_out["verdict"]
    matched_rx = cmp_out["matched_prescribed_item"]
    reason = cmp_out["reason"]

    rx_details = {
        "brand_name": matched_rx["name"] if matched_rx else "Not detected",
        "generic_name": ", ".join(matched_rx.get("ingredients", [])) if matched_rx else "Not detected",
        "active_ingredients": matched_rx["active_ingredients"] if matched_rx else "Not detected",
        "strength": matched_rx["combined_strength"] if matched_rx else "Not detected",
        "dosage_form": (matched_rx.get("dosage_form") or "Not specified") if matched_rx else "Not detected",
        "frequency_duration": (matched_rx.get("frequency_duration") or "") if matched_rx else "",
    }
    pkg_details = {
        **pkg_fields,
        "brand_name": pkg_fields.get("brand_name") or "Not detected",
        "generic_name": pkg_fields.get("generic_name") or "Not detected",
        "active_ingredients": pkg_fields.get("active_ingredients") or "Not detected",
        "strength": pkg_fields.get("strength") or "Not detected",
        "dosage_form": pkg_fields.get("dosage_form") or "Not detected",
        "manufacturer": pkg_fields.get("manufacturer") or "Not detected",
    }
    comparison_table = [
        {"field": "Active Ingredients", "prescription": rx_details["generic_name"], "package": pkg_details["generic_name"], "result": "Match" if verdict == "MATCHED" else ("Mismatch" if "ingredient mismatch" in reason.lower() else "Checked")},
        {"field": "Individual / Combined Strength", "prescription": rx_details["strength"], "package": pkg_details["strength"], "result": "Match" if verdict == "MATCHED" else ("Mismatch" if "strength mismatch" in reason.lower() else "Unverified")},
        {"field": "Dosage Form", "prescription": rx_details["dosage_form"], "package": pkg_details["dosage_form"], "result": "Match" if (matched_rx and matched_rx.get("dosage_form") and pkg_fields.get("dosage_form") and matched_rx["dosage_form"].lower() == pkg_fields["dosage_form"].lower()) else ("Mismatch" if "dosage form mismatch" in reason.lower() else "Info")},
        {"field": "Brand / Product", "prescription": rx_details["brand_name"], "package": pkg_details["brand_name"], "result": pkg_res["status"]},
        {"field": "Manufacturer", "prescription": "Not specified", "package": pkg_details["manufacturer"], "result": "Info"},
    ]
    missing_info = [label for k, label in (("batch_number", "Batch number"), ("mfg_date", "Manufacturing date"), ("exp_date", "Expiry date")) if not pkg_fields.get(k)]
    if not matched_rx:
        missing_info.insert(0, "Relevant prescribed medicine entry")

    local_ts = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    out = {
        "report_id": f"RX-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        "analyzed_at": local_ts,
        "local_analyzed_at": local_ts,
        "verdict": verdict,
        "outcome": verdict,
        "reason": reason,
        "summary": reason,
        "decision_reasons": cmp_out["reasons"],
        "prescribed_medicines": ext["prescribed_medicines"],
        "matched_prescribed_item": matched_rx,
        "unmatched_prescribed_items": cmp_out["unmatched_prescribed_items"],
        "catalogue_status": pkg_res["status"],
        "expiry_status": pkg_res["expiry_status"],
        "confidence": round((ext["prescription_confidence"] + pkg_res["confidence"]) / 2.0, 2),
        "prescription_confidence": ext["prescription_confidence"],
        "package_confidence": pkg_res["confidence"],
        "prescription_details": rx_details,
        "package_details": pkg_details,
        "comparison_table": comparison_table,
        "missing_information": missing_info,
        "safety_warning": "Always verify medications with a licensed pharmacist or doctor. Never change dosage based solely on automated screening.",
        "prescription_text": ext["prescription_text"],
        "package_text": pkg_res["extracted_text"],
        "prescription_medicine": matched_rx,
        "package_medicine": pkg_res["catalogue_match"],
    }
    AdminRepository(db_path).log_prescription_verification("single", out, user_id=user_id)
    return out
