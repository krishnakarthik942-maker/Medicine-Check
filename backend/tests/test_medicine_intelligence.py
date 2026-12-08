import io
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app
from app.services.prescription_service import (
    verify_prescription_and_package_photos,
    extract_prescription_from_text,
)

client = TestClient(app)


def test_paracetamol_500_vs_dolo_650_package():
    res = verify_prescription_and_package_photos(
        rx_raw_text="Paracetamol 500 mg\nTablet\n1 tablet BD Oral 5 days",
        pkg_front_text="Dolo 650\nTablet",
        pkg_back_text="Micro Labs Ltd",
    )
    assert res.outcome == "DIFFERENT FROM PRESCRIPTION"
    assert res.ingredient_outcome == "SAME_INGREDIENT_DIFFERENT_STRENGTH"
    assert res.potential_alternative_note is not None
    assert "fever" in (res.intended_use_note or "").lower()
    assert "not mean two medicines or strengths are interchangeable" in (res.intended_use_note or "").lower()


def test_same_ingredient_and_same_strength():
    res = verify_prescription_and_package_photos(
        rx_raw_text="Paracetamol 500 mg\nTablet",
        pkg_front_text="Calpol 500\nTablet",
        pkg_back_text="Paracetamol 500 mg",
    )
    assert res.outcome == "MATCHES PRESCRIPTION DETAILS"
    assert res.ingredient_outcome == "EXACT_INGREDIENT_MATCH"


def test_different_active_ingredient():
    res = verify_prescription_and_package_photos(
        rx_raw_text="Paracetamol 500 mg\nTablet",
        pkg_front_text="Brufen 400\nTablet",
        pkg_back_text="Ibuprofen 400 mg",
    )
    assert res.outcome == "DIFFERENT FROM PRESCRIPTION"
    assert res.ingredient_outcome == "DIFFERENT_INGREDIENT"


def test_combination_medicine_multiple_strengths():
    res = verify_prescription_and_package_photos(
        rx_raw_text="Augmentin 625\nAmoxicillin 500 mg + Clavulanic Acid 125 mg\nTablet",
        pkg_front_text="Moxikind CV 625\nTablet",
        pkg_back_text="Amoxicillin 500 mg + Clavulanic Acid 125 mg",
    )
    assert res.outcome == "MATCHES PRESCRIPTION DETAILS"
    assert res.ingredient_outcome == "EXACT_INGREDIENT_MATCH"


def test_missing_package_composition_and_unreadable_image():
    res = verify_prescription_and_package_photos(
        rx_raw_text="Paracetamol 500 mg\nTablet",
        pkg_front_text="Unreadable blur",
        pkg_back_text="",
    )
    assert res.outcome == "NOT ENOUGH INFORMATION"
    assert res.ingredient_outcome == "INSUFFICIENT_INFORMATION"


def test_clinic_header_not_detected_as_medicine_name():
    rx = extract_prescription_from_text(
        "City Care Clinic\nDr. Sharma\nDate: 08/12/2026\nDolo 650\nParacetamol 650 mg\nTablet"
    )
    assert rx.medicine_name in {"Dolo 650", "Paracetamol 650 mg"}


def test_package_strength_not_treated_as_prescribed_dose():
    res = verify_prescription_and_package_photos(
        rx_raw_text="Paracetamol 500 mg\nTablet",
        pkg_front_text="Calpol 500\nTablet",
        pkg_back_text="Paracetamol 500 mg",
    )
    dose_row = next(r for r in res.comparison_table if r.field == "Prescribed dose")
    assert dose_row.prescription == "Missing"
    assert "package shows strength, not dose" in dose_row.package


def test_ambiguous_ocr_does_not_fabricate_brand():
    res = verify_prescription_and_package_photos(
        rx_raw_text="Paracetamol 500 mg\nTablet",
        pkg_front_text="Dolo",  # ambiguous without 650
        pkg_back_text="",
    )
    assert res.outcome == "NOT ENOUGH INFORMATION"
