"""Comprehensive regression tests for prescription-to-package association, classification, and counts."""

from pathlib import Path

from app.config import get_db_path
from app.matching.prescription_parser import compare_multiple_packages_to_prescription


def _pkg(
    idx: int,
    brand: str,
    generic: str,
    strength: str,
    form: str = "Tablet",
    ocr_text: str = "READABLE OCR",
    target_rx_id: str = "",
):
    return {
        "package_index": idx,
        "target_rx_id": target_rx_id,
        "ocr_text": ocr_text,
        "ocr_confidence": 0.9 if ocr_text else 0.0,
        "catalogue_status": "VERIFIED" if ocr_text else "UNVERIFIED",
        "details": {
            "brand_name": brand,
            "generic_name": generic,
            "active_ingredients": f"{generic} {strength}".strip(),
            "strength": strength,
            "dosage_form": form,
        },
        "expiry_info": {"expiry_status": "NOT EXPIRED"},
        "conflicts": [],
    }


def _rx(rx_id: str, name: str, ingredients, strength: str, form: str = "Tablet"):
    return {
        "id": rx_id,
        "name": name,
        "ingredients": ingredients,
        "combined_strength": strength,
        "active_ingredients": f"{name} {strength}",
        "dosage_form": form,
    }


def test_exact_match_and_pharmacopeia_unit_equivalence():
    db = get_db_path()
    rx = [_rx("rx-1", "Paracetamol", ["Paracetamol"], "500 mg", "Tablet")]
    pkgs = [_pkg(0, "Crocin 500", "Paracetamol I.P.", "0.5 g", "Tablet")]
    res = compare_multiple_packages_to_prescription(rx, pkgs, db_path=db)
    assert res["overall_verdict"] == "MATCHED"
    assert res["item_results"][0]["classification"] == "MATCHED"
    assert res["summary_counts"]["matched_count"] == 1
    assert res["summary_counts"]["missing_count"] == 0
    assert res["summary_counts"]["extra_count"] == 0


def test_paracetamol_500_vs_dolo_650_strength_mismatch_not_double_counted():
    db = get_db_path()
    rx = [_rx("rx-1", "Paracetamol", ["Paracetamol"], "500 mg", "Tablet")]
    pkgs = [_pkg(0, "Dolo-650", "Paracetamol (Acetaminophen)", "650 mg", "Tablet", ocr_text="Dolo-650 Paracetamol IP 650 mg")]
    res = compare_multiple_packages_to_prescription(rx, pkgs, db_path=db)

    assert res["overall_verdict"] == "NOT MATCHED"
    item = res["item_results"][0]
    assert item["classification"] == "STRENGTH MISMATCH"
    assert item["verdict"] == "NOT MATCHED"
    assert item["strength_difference"] == "150 mg"
    assert "STRENGTH MISMATCH" in item["reason"]
    assert "150 mg" in item["reason"]

    sc = res["summary_counts"]
    assert sc["matched_count"] == 0
    assert sc["mismatched_count"] == 1
    assert sc["missing_count"] == 0
    assert sc["extra_count"] == 0
    assert sc["unverified_count"] == 0


def test_different_ingredients_and_dosage_forms():
    db = get_db_path()
    # Different ingredient
    res_diff = compare_multiple_packages_to_prescription(
        [_rx("rx-1", "Paracetamol", ["Paracetamol"], "500 mg", "Tablet")],
        [_pkg(0, "Brufen 400", "Ibuprofen", "400 mg", "Tablet")],
        db_path=db,
    )
    assert res_diff["overall_verdict"] == "NOT MATCHED"
    assert res_diff["summary_counts"]["missing_count"] == 1
    assert res_diff["summary_counts"]["extra_count"] == 1

    # Same ingredient + strength, different dosage form
    res_form = compare_multiple_packages_to_prescription(
        [_rx("rx-1", "Paracetamol", ["Paracetamol"], "500 mg", "Tablet")],
        [_pkg(0, "Calpol Syrup", "Paracetamol", "500 mg", "Syrup")],
        db_path=db,
    )
    assert res_form["overall_verdict"] == "NOT MATCHED"
    assert res_form["item_results"][0]["classification"] == "FORM MISMATCH"
    assert res_form["summary_counts"]["missing_count"] == 0
    assert res_form["summary_counts"]["extra_count"] == 0


def test_combination_medicine_not_treated_as_single_ingredient():
    db = get_db_path()
    rx_combo = [_rx("rx-1", "Amoxicillin + Clavulanic acid", ["Amoxicillin", "Clavulanic acid"], "500 mg + 125 mg", "Tablet")]
    # Single ingredient Amoxicillin must NOT match combination prescription
    res_single = compare_multiple_packages_to_prescription(
        rx_combo,
        [_pkg(0, "Mox 500", "Amoxicillin", "500 mg", "Tablet")],
        db_path=db,
    )
    assert res_single["overall_verdict"] == "NOT MATCHED"
    assert res_single["item_results"][0]["classification"] == "NOT MATCHED"

    # Matching combination Co-Amoxiclav 500/125 mg
    res_match = compare_multiple_packages_to_prescription(
        rx_combo,
        [_pkg(0, "Augmentin 625", "Co-amoxiclav", "500/125 mg", "Tablet")],
        db_path=db,
    )
    assert res_match["overall_verdict"] == "MATCHED"
    assert res_match["item_results"][0]["classification"] == "MATCHED"


def test_ocr_spelling_error_missing_extra_multiple_and_unverified():
    db = get_db_path()
    # OCR spelling error -> UNVERIFIED (requires confirmation, not auto-matched)
    res_typo = compare_multiple_packages_to_prescription(
        [_rx("rx-1", "Paracetomol", ["Paracetomol"], "500 mg", "Tablet")],
        [_pkg(0, "Crocin 500", "Paracetamol", "500 mg", "Tablet")],
        db_path=db,
    )
    assert res_typo["overall_verdict"] == "UNVERIFIED"
    assert res_typo["item_results"][0]["classification"] == "UNVERIFIED"

    # Multiple packages in reverse order + 1 missing + 1 extra
    rx_multi = [
        _rx("rx-1", "Paracetamol", ["Paracetamol"], "500 mg", "Tablet"),
        _rx("rx-2", "Metformin", ["Metformin"], "500 mg", "Tablet"),
        _rx("rx-3", "Telmisartan", ["Telmisartan"], "40 mg", "Tablet"),
    ]
    pkgs_multi = [
        _pkg(0, "Glycomet 500", "Metformin", "500 mg", "Tablet"),
        _pkg(1, "Crocin 500", "Paracetamol", "500 mg", "Tablet"),
        _pkg(2, "Cetirizine 10", "Cetirizine", "10 mg", "Tablet"),
    ]
    res_multi = compare_multiple_packages_to_prescription(rx_multi, pkgs_multi, db_path=db)
    sc = res_multi["summary_counts"]
    assert sc["matched_count"] == 2
    assert sc["missing_count"] == 1
    assert sc["extra_count"] == 1
    assert res_multi["overall_verdict"] == "NOT MATCHED"

    # Unreadable OCR package -> UNVERIFIED
    res_unreadable = compare_multiple_packages_to_prescription(
        [_rx("rx-1", "Paracetamol", ["Paracetamol"], "500 mg", "Tablet")],
        [_pkg(0, "", "", "", "Tablet", ocr_text="")],
        db_path=db,
    )
    assert res_unreadable["overall_verdict"] == "UNVERIFIED"
