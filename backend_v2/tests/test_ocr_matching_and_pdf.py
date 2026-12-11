import io
import sys
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.importers.unified_importer import UnifiedImporter  # noqa: E402
from app.matching.package_parser import extract_package_fields_from_text, validate_dates  # noqa: E402
from app.matching.prescription_parser import (  # noqa: E402
    compare_multiple_packages_to_prescription,
    extract_prescribed_medicines,
)
from app.reports.pdf_builder import (  # noqa: E402
    generate_multi_prescription_pdf,
    generate_package_screening_pdf,
    generate_single_prescription_pdf,
)
from app.services.detection_service import analyze_package_views  # noqa: E402
from app.services.prescription_service import redact_rx_ocr_text  # noqa: E402


def test_batch_expiry_parsing_and_validation():
    parsed = extract_package_fields_from_text(
        "Mfg. Lic. No. M/123/99  B.No. AB4567  MFG Date: 01/2025  EXP Date: 12/2027"
    )
    assert parsed["batch_number"] == "AB4567"  # Must NOT match M/123/99 licence number!
    assert parsed["mfg_date"] == "01/2025"
    assert parsed["exp_date"] == "12/2027"

    val_ok = validate_dates("01/2025", "12/2027", today=date(2026, 12, 11))
    assert val_ok["expiry_status"] == "NOT EXPIRED"

    val_exp = validate_dates("01/2022", "01/2025", today=date(2026, 12, 11))
    assert val_exp["expiry_status"] == "EXPIRED"

    # Unlabelled date pair flagged for confirmation rather than auto-assigned
    unlab = extract_package_fields_from_text("Lot A30129  JAN 23  JAN 25")
    assert len(unlab["unlabelled_dates"]) == 2
    assert unlab["exp_date"] == ""


def test_prescription_max_daily_dose_not_confused_with_strength():
    rx_txt = "1. Paracetamol 500 mg Tablet 1-0-1 x 5 days (Max 4 g/day)\n2. Co-Amoxiclav 500/125 mg Tablet BD"
    items = extract_prescribed_medicines(rx_txt)
    assert len(items) == 2
    assert items[0]["combined_strength"] == "500 mg"
    assert items[1]["combined_strength"] == "500 mg + 125 mg"


def test_unified_multi_prescription_matching_and_pdf(tmp_path):
    db_path = tmp_path / "rx_test.db"
    imp = UnifiedImporter(db_path)
    imp.seed_curated_aliases()

    rx_items = [
        {"id": "rx-1", "name": "Paracetamol", "ingredients": ["Paracetamol"], "combined_strength": "500 mg", "dosage_form": "Tablet"},
        {"id": "rx-2", "name": "Co-Amoxiclav", "ingredients": ["Amoxicillin", "Clavulanic acid"], "combined_strength": "500 mg + 125 mg", "dosage_form": "Tablet"},
    ]
    # Reverse order packages: Package 1 is Co-Amoxiclav MATCH, Package 2 is Dolo 650 (500mg vs 650mg MISMATCH)
    packages = [
        {
            "package_index": 0,
            "image_hashes": ["hash-1"],
            "ocr_text": "Co-amoxiclav 500/125mg Tablets SANDOZ",
            "ocr_confidence": 0.91,
            "catalogue_status": "UNVERIFIED",
            "details": {"brand_name": "Co-amoxiclav", "generic_name": "Amoxicillin + Clavulanic acid", "strength": "500 mg + 125 mg", "dosage_form": "Tablet"},
            "expiry_info": {"expiry_status": "NOT EXPIRED"},
        },
        {
            "package_index": 1,
            "image_hashes": ["hash-2"],
            "ocr_text": "Dolo 650 Paracetamol 650 mg Tablet",
            "ocr_confidence": 0.93,
            "catalogue_status": "MATCHED",
            "details": {"brand_name": "Dolo 650", "generic_name": "Paracetamol", "strength": "650 mg", "dosage_form": "Tablet"},
            "expiry_info": {"expiry_status": "NOT EXPIRED"},
        },
    ]

    out = compare_multiple_packages_to_prescription(rx_items, packages, db_path=db_path)
    assert out["overall_verdict"] == "NOT MATCHED"
    assert out["summary_counts"]["matched_count"] == 1
    assert out["summary_counts"]["mismatched_count"] == 1
    assert out["summary_counts"]["missing_count"] == 0
    assert out["summary_counts"]["extra_count"] == 0

    # PII redaction check
    red = redact_rx_ocr_text("Patient Name: Ramesh Kumar UHID: CC99881 Ph: 9876543210\nParacetamol 500 mg")
    assert "Ramesh" not in red and "CC99881" not in red and "9876543210" not in red

    # PDF generation (all 3 report types)
    p1 = generate_package_screening_pdf({"report_id": "MC-T1", "extracted_fields": {"brand_name": "Dolo 650"}, "status": "MATCHED"}, [])
    p2 = generate_single_prescription_pdf({"report_id": "RX-T1", "verdict": "NOT MATCHED", "reason": "500 mg vs 650 mg"}, [])
    p3 = generate_multi_prescription_pdf({"report_id": "RXM-T1", **out, "prescription_text": red}, None, [])
    assert p1.startswith(b"%PDF-1.4") and p2.startswith(b"%PDF-1.4") and p3.startswith(b"%PDF-1.4")


def test_real_image_package_ocr_when_available(tmp_path):
    """REAL-IMAGE OCR TEST (distinct from synthetic tests): tests actual Dolo 650 high-res photo if present."""
    real_img = Path(r"C:\Users\krish\Downloads\dolo650_original.jpg")
    if not real_img.exists():
        return  # Skip gracefully if external user download is absent
    db_path = tmp_path / "real_ocr.db"
    imp = UnifiedImporter(db_path)
    imp.import_records(
        source_code="real_test",
        source_name="Test",
        source_type="manual",
        source_path="",
        source_url="",
        records=[{"brand_name": "Dolo-650", "generic_name": "Paracetamol", "active_ingredients": "Paracetamol 650 mg", "strength_summary": "650 mg", "dosage_form": "Tablet", "manufacturer_name": "Micro Labs Ltd", "verified": 1}],
    )
    res = analyze_package_views(db_path=db_path, views=[("Front", real_img.name, real_img.read_bytes())], log_event=False)
    assert len(res["extracted_text"]) > 10
    assert "dolo" in res["extracted_text"].lower() or "paracetamol" in res["extracted_text"].lower()
