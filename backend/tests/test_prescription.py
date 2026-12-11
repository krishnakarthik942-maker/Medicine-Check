import io
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app
from app.schemas.prescription import (
    IngredientStrength,
    PrescriptionConfirmRequest,
    PackageExtracted,
)
from app.services.prescription_service import compare_prescription_and_package

client = TestClient(app)


def _make_png() -> io.BytesIO:
    img = Image.new("RGB", (100, 50), color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def test_exact_ingredient_and_strength_match():
    rx = PrescriptionConfirmRequest(
        medicine_name="Dolo 650",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="650 mg")],
        dosage_form="Tablet",
        confirmed=True,
    )
    pkg = PackageExtracted(
        medicine_name="Dolo 650",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="650mg")],
        dosage_form="Tablet",
    )
    res = compare_prescription_and_package(rx, pkg)
    assert res.result == "SAME"


def test_different_ingredient():
    rx = PrescriptionConfirmRequest(
        medicine_name="Dolo 650",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="650 mg")],
        dosage_form="Tablet",
        confirmed=True,
    )
    pkg = PackageExtracted(
        medicine_name="Brufen 600",
        active_ingredients=[IngredientStrength(name="Ibuprofen", strength="600 mg")],
        dosage_form="Tablet",
    )
    res = compare_prescription_and_package(rx, pkg)
    assert res.result == "DIFFERENT"
    assert "Active Ingredients" in res.mismatched_fields


def test_different_strength():
    rx = PrescriptionConfirmRequest(
        medicine_name="Dolo 650",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="650 mg")],
        dosage_form="Tablet",
        confirmed=True,
    )
    pkg = PackageExtracted(
        medicine_name="Calpol 500",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="500 mg")],
        dosage_form="Tablet",
    )
    res = compare_prescription_and_package(rx, pkg)
    assert res.result == "DIFFERENT"
    assert "Strength" in res.mismatched_fields


def test_combination_medicine_multiple_ingredients():
    rx = PrescriptionConfirmRequest(
        medicine_name="Augmentin 625",
        active_ingredients=[
            IngredientStrength(name="Amoxicillin", strength="500 mg"),
            IngredientStrength(name="Clavulanic Acid", strength="125 mg"),
        ],
        dosage_form="Tablet",
        confirmed=True,
    )
    pkg = PackageExtracted(
        medicine_name="Moxikind CV 625",
        active_ingredients=[
            IngredientStrength(name="Amoxicillin", strength="500 mg"),
            IngredientStrength(name="Clavulanic Acid", strength="125 mg"),
        ],
        dosage_form="Tablet",
    )
    res = compare_prescription_and_package(rx, pkg)
    assert res.result == "SAME"


def test_different_dosage_form():
    rx = PrescriptionConfirmRequest(
        medicine_name="Calpol",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="500 mg")],
        dosage_form="Tablet",
        confirmed=True,
    )
    pkg = PackageExtracted(
        medicine_name="Calpol",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="500 mg")],
        dosage_form="Syrup",
    )
    res = compare_prescription_and_package(rx, pkg)
    assert res.result == "DIFFERENT"
    assert "Dosage Form" in res.mismatched_fields


def test_unreadable_prescription_and_package():
    res_rx = client.post(
        "/api/prescription/ocr",
        files={"file": ("rx.png", _make_png(), "image/png")},
    )
    assert res_rx.status_code == 200
    assert "active_ingredients" in res_rx.json()["uncertain_fields"]

    res_pkg = client.post(
        "/api/prescription/package-ocr",
        files={"file": ("pkg.png", _make_png(), "image/png")},
    )
    assert res_pkg.status_code == 200
    assert "active_ingredients" in res_pkg.json()["uncertain_fields"]


def test_missing_strength():
    rx = PrescriptionConfirmRequest(
        medicine_name="Dolo",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength=None)],
        dosage_form="Tablet",
        confirmed=True,
    )
    pkg = PackageExtracted(
        medicine_name="Dolo 650",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="650 mg")],
        dosage_form="Tablet",
    )
    res = compare_prescription_and_package(rx, pkg)
    assert res.result == "NOT_MATCHED"
    assert "Strength" in res.unknown_fields


def test_unconfirmed_prescription():
    rx = PrescriptionConfirmRequest(
        medicine_name="Dolo 650",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="650 mg")],
        dosage_form="Tablet",
        confirmed=False,
    )
    pkg = PackageExtracted(
        medicine_name="Dolo 650",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="650 mg")],
        dosage_form="Tablet",
    )
    res = compare_prescription_and_package(rx, pkg)
    assert res.result == "NOT_MATCHED"


def test_same_brand_different_strength_and_different_brand_same_ingredients():
    # Same brand, different strength -> DIFFERENT
    rx1 = PrescriptionConfirmRequest(
        medicine_name="Telma",
        active_ingredients=[IngredientStrength(name="Telmisartan", strength="40 mg")],
        dosage_form="Tablet",
        confirmed=True,
    )
    pkg1 = PackageExtracted(
        medicine_name="Telma",
        active_ingredients=[IngredientStrength(name="Telmisartan", strength="20 mg")],
        dosage_form="Tablet",
    )
    assert compare_prescription_and_package(rx1, pkg1).result == "DIFFERENT"

    # Different brand, identical verified ingredients and strengths -> SAME
    rx2 = PrescriptionConfirmRequest(
        medicine_name="Dolo 650",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="650 mg")],
        dosage_form="Tablet",
        confirmed=True,
    )
    pkg2 = PackageExtracted(
        medicine_name="P-650",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="650 mg")],
        dosage_form="Tablet",
    )
    assert compare_prescription_and_package(rx2, pkg2).result == "SAME"


def test_patient_profile_age_and_allergy_safety_alerts():
    from app.schemas.prescription import PatientProfile

    rx = PrescriptionConfirmRequest(
        medicine_name="Dolo 650",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="650 mg")],
        dosage_form="Tablet",
        confirmed=True,
    )
    pkg = PackageExtracted(
        medicine_name="Dolo 650",
        active_ingredients=[IngredientStrength(name="Paracetamol", strength="650 mg")],
        dosage_form="Tablet",
    )

    child_res = compare_prescription_and_package(
        rx, pkg, patient_profile=PatientProfile(age_years=6, age_category="child")
    )
    assert any("Child profile" in a for a in child_res.safety_alerts)

    older_res = compare_prescription_and_package(
        rx,
        pkg,
        patient_profile=PatientProfile(
            age_years=72, age_category="older_adult", known_allergies=["Paracetamol"]
        ),
    )
    assert any("Older-adult profile" in a for a in older_res.safety_alerts)
    assert any("CONFIRMED ALLERGY ALERT" in a for a in older_res.safety_alerts)


def test_verify_photos_front_back_combined_and_release_type():
    from app.services.prescription_service import verify_prescription_and_package_photos

    # Front + back combined match
    res_match = verify_prescription_and_package_photos(
        rx_raw_text="Dolo 650\nParacetamol 650 mg\nTablet\n1 tablet BD Oral 5 days",
        pkg_front_text="Dolo 650\nTablet",
        pkg_back_text="Paracetamol 650 mg\nMfd by Micro Labs",
    )
    assert res_match.outcome == "MATCHES PRESCRIPTION DETAILS"

    # Modified-release vs Immediate-release -> DIFFERENT FROM PRESCRIPTION
    res_rel = verify_prescription_and_package_photos(
        rx_raw_text="Metformin 500 mg SR Tablet",
        pkg_front_text="Metformin 500 mg IR Tablet",
        pkg_back_text="Immediate Release",
    )
    assert res_rel.outcome == "DIFFERENT FROM PRESCRIPTION"

    # Same ingredient, different strength -> potential alternative note
    res_alt = verify_prescription_and_package_photos(
        rx_raw_text="Dolo 650\nParacetamol 650 mg\nTablet",
        pkg_front_text="Calpol 500\nTablet",
        pkg_back_text="Paracetamol 500 mg",
    )
    assert res_alt.outcome == "DIFFERENT FROM PRESCRIPTION"
    assert res_alt.potential_alternative_note is not None


def test_verify_photos_endpoint_with_real_images():
    res = client.post(
        "/api/prescription/verify-photos",
        files={
            "prescription_file": ("rx.png", _make_png(), "image/png"),
            "package_front_file": ("front.png", _make_png(), "image/png"),
            "package_back_file": ("back.png", _make_png(), "image/png"),
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["outcome"] == "NOT ENOUGH INFORMATION"
    assert len(data["comparison_table"]) == 9


def test_pdf_prescription_ocr_and_corrupted_pdf():
    from PIL import ImageDraw, ImageFont

    img = Image.new("RGB", (800, 300), color="white")
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=24)
    d.text((30, 30), "Rx\nDolo 650\nParacetamol 650 mg\nTablet\n1 tablet BD Oral 5 days", fill="black", font=font)
    pdf_buf = io.BytesIO()
    img.save(pdf_buf, format="PDF")
    pdf_buf.seek(0)

    res = client.post(
        "/api/prescription/ocr",
        files={"file": ("rx.pdf", pdf_buf, "application/pdf")},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["ocr_available"] is True
    assert any("Paracetamol" in i["name"] for i in data["active_ingredients"])

    # Corrupted PDF rejected cleanly with 400
    bad_res = client.post(
        "/api/prescription/ocr",
        files={"file": ("bad.pdf", io.BytesIO(b"%PDF-1.4\ncorrupt"), "application/pdf")},
    )
    assert bad_res.status_code == 400


def test_final_decision_engine_all_four_outcomes():
    """Verify verify_prescription_and_package_photos returns explicit final_decision for SAME, DIFFERENT, NOT_MATCHED, and INSUFFICIENT_INFORMATION."""
    from unittest.mock import patch
    from app.services import prescription_service
    from app.schemas.prescription import PrescriptionExtracted, PackageExtracted, IngredientStrength

    rx_amox = PrescriptionExtracted(
        medicine_name="Amoxicillin 500",
        active_ingredients=[IngredientStrength(name="Amoxicillin", strength="500 mg")],
        dosage_form="Tablet",
        prescribed_dose="1 tablet",
        frequency="Every 8 hours",
        route="By mouth",
        ocr_available=True,
    )
    pkg_same = PackageExtracted(
        medicine_name="Amoxil 500",
        active_ingredients=[IngredientStrength(name="Amoxicillin", strength="500 mg")],
        dosage_form="Tablet",
        ocr_available=True,
    )
    pkg_diff_strength = PackageExtracted(
        medicine_name="Amoxil 250",
        active_ingredients=[IngredientStrength(name="Amoxicillin", strength="250 mg")],
        dosage_form="Tablet",
        ocr_available=True,
    )
    pkg_not_matched = PackageExtracted(
        medicine_name="Metformin 500",
        active_ingredients=[IngredientStrength(name="Metformin", strength="500 mg")],
        dosage_form="Tablet",
        ocr_available=True,
    )
    pkg_uncertain_missing = PackageExtracted(
        medicine_name="i labag",
        active_ingredients=[],
        dosage_form=None,
        uncertain_fields=["medicine_name"],
        ocr_available=True,
    )

    with patch.object(prescription_service, "extract_prescription_from_text") as mock_rx, \
         patch.object(prescription_service, "extract_package_from_text") as mock_pkg:
        mock_rx.return_value = rx_amox

        mock_pkg.return_value = pkg_same
        res_same = prescription_service.verify_prescription_and_package_photos("rx", "front", "back")
        assert res_same.final_decision == "SAME"
        assert res_same.decision_reasons

        mock_pkg.return_value = pkg_diff_strength
        res_diff = prescription_service.verify_prescription_and_package_photos("rx", "front", "back")
        assert res_diff.final_decision == "DIFFERENT"
        assert res_diff.decision_reasons

        mock_pkg.return_value = pkg_not_matched
        res_not_matched = prescription_service.verify_prescription_and_package_photos("rx", "front", "back")
        assert res_not_matched.final_decision == "DIFFERENT"

        pkg_unmatched_brand = PackageExtracted(
            medicine_name="UnrecognizedXyzBrand 100",
            active_ingredients=[],
            dosage_form=None,
            uncertain_fields=[],
            ocr_available=True,
        )
        mock_pkg.return_value = pkg_unmatched_brand
        res_nm = prescription_service.verify_prescription_and_package_photos("rx", "front", "back")
        assert res_nm.final_decision == "NOT_MATCHED"

        mock_pkg.return_value = pkg_uncertain_missing
        res_insuff = prescription_service.verify_prescription_and_package_photos("rx", "front", "back")
        assert res_insuff.final_decision == "INSUFFICIENT_INFORMATION"
        assert res_insuff.missing_information


def test_dynamic_dosage_comparison_14_scenarios():
    """Verify unit-aware dynamic dosage comparison across diverse medicines and all 14 required scenarios."""
    from unittest.mock import patch
    from app.services import prescription_service
    from app.schemas.prescription import PrescriptionExtracted, PackageExtracted, IngredientStrength

    with patch.object(prescription_service, "extract_prescription_from_text") as mock_rx, \
         patch.object(prescription_service, "extract_package_from_text") as mock_pkg:

        # 1. Equivalent units: 0.5 g vs 500 mg (Metformin)
        mock_rx.return_value = PrescriptionExtracted(
            medicine_name="Metformin 0.5g",
            active_ingredients=[IngredientStrength(name="Metformin", strength="0.5 g")],
            dosage_form="Tablet",
            prescribed_dose="1 tablet",
            frequency="Twice daily",
            ocr_available=True,
        )
        mock_pkg.return_value = PackageExtracted(
            medicine_name="Glycomet 500",
            active_ingredients=[IngredientStrength(name="Metformin", strength="500 mg")],
            dosage_form="Tablet",
            ocr_available=True,
        )
        res = prescription_service.verify_prescription_and_package_photos("rx", "f", "b")
        assert res.final_decision == "SAME"

        # 2. Same ingredient, different strength (Atorvastatin 20 mg vs 10 mg)
        mock_rx.return_value = PrescriptionExtracted(
            medicine_name="Atorvastatin 20",
            active_ingredients=[IngredientStrength(name="Atorvastatin", strength="20 mg")],
            dosage_form="Tablet",
            prescribed_dose="1 tablet",
            frequency="Once daily",
            ocr_available=True,
        )
        mock_pkg.return_value = PackageExtracted(
            medicine_name="Atorva 10",
            active_ingredients=[IngredientStrength(name="Atorvastatin", strength="10 mg")],
            dosage_form="Tablet",
            ocr_available=True,
        )
        res = prescription_service.verify_prescription_and_package_photos("rx", "f", "b")
        assert res.final_decision == "DIFFERENT"

        # 3. mg vs mcg conversion (Levothyroxine 0.05 mg vs 50 mcg)
        mock_rx.return_value = PrescriptionExtracted(
            medicine_name="Levothyroxine 0.05mg",
            active_ingredients=[IngredientStrength(name="Levothyroxine", strength="0.05 mg")],
            dosage_form="Tablet",
            prescribed_dose="1 tablet",
            frequency="Once daily",
            ocr_available=True,
        )
        mock_pkg.return_value = PackageExtracted(
            medicine_name="Thyronorm 50mcg",
            active_ingredients=[IngredientStrength(name="Levothyroxine", strength="50 mcg")],
            dosage_form="Tablet",
            ocr_available=True,
        )
        res = prescription_service.verify_prescription_and_package_photos("rx", "f", "b")
        assert res.final_decision == "SAME"

        # 4. Combination medicine matching all ingredients
        mock_rx.return_value = PrescriptionExtracted(
            medicine_name="Augmentin 625",
            active_ingredients=[
                IngredientStrength(name="Amoxicillin", strength="500 mg"),
                IngredientStrength(name="Clavulanic Acid", strength="125 mg"),
            ],
            dosage_form="Tablet",
            ocr_available=True,
        )
        mock_pkg.return_value = PackageExtracted(
            medicine_name="Moxikind-CV 625",
            active_ingredients=[
                IngredientStrength(name="Amoxicillin", strength="500 mg"),
                IngredientStrength(name="Clavulanic Acid", strength="125 mg"),
            ],
            dosage_form="Tablet",
            ocr_available=True,
        )
        res = prescription_service.verify_prescription_and_package_photos("rx", "f", "b")
        assert res.final_decision == "SAME"

        # 5. Missing combination ingredient (Losartan + HCTZ vs Losartan alone)
        mock_rx.return_value = PrescriptionExtracted(
            medicine_name="Losartan H",
            active_ingredients=[
                IngredientStrength(name="Losartan", strength="50 mg"),
                IngredientStrength(name="Hydrochlorothiazide", strength="12.5 mg"),
            ],
            dosage_form="Tablet",
            ocr_available=True,
        )
        mock_pkg.return_value = PackageExtracted(
            medicine_name="Losar 50",
            active_ingredients=[IngredientStrength(name="Losartan", strength="50 mg")],
            dosage_form="Tablet",
            ocr_available=True,
        )
        res = prescription_service.verify_prescription_and_package_photos("rx", "f", "b")
        assert res.final_decision == "DIFFERENT"

        # 6. Tablet vs Capsule (Omeprazole 20 mg)
        mock_rx.return_value = PrescriptionExtracted(
            medicine_name="Omeprazole 20",
            active_ingredients=[IngredientStrength(name="Omeprazole", strength="20 mg")],
            dosage_form="Capsule",
            ocr_available=True,
        )
        mock_pkg.return_value = PackageExtracted(
            medicine_name="Omez 20",
            active_ingredients=[IngredientStrength(name="Omeprazole", strength="20 mg")],
            dosage_form="Tablet",
            ocr_available=True,
        )
        res = prescription_service.verify_prescription_and_package_photos("rx", "f", "b")
        assert res.final_decision == "DIFFERENT"

        # 7. Immediate-release vs Modified-release
        mock_rx.return_value = PrescriptionExtracted(
            medicine_name="Metformin 500",
            active_ingredients=[IngredientStrength(name="Metformin", strength="500 mg")],
            dosage_form="Tablet",
            ocr_available=True,
        )
        mock_pkg.return_value = PackageExtracted(
            medicine_name="Metformin SR 500",
            active_ingredients=[IngredientStrength(name="Metformin", strength="500 mg")],
            dosage_form="Tablet",
            ocr_available=True,
        )
        res = prescription_service.verify_prescription_and_package_photos("Metformin 500 mg immediate release tablet", "Metformin SR 500 mg", "back")
        assert res.final_decision == "DIFFERENT"

        # 8. Liquid concentration (100 mg/5 ml vs 20 mg/ml Ibuprofen) + administered volume
        mock_rx.return_value = PrescriptionExtracted(
            medicine_name="Ibuprofen Suspension",
            active_ingredients=[IngredientStrength(name="Ibuprofen", strength="100 mg/5 ml")],
            dosage_form="Syrup",
            prescribed_dose="5 ml",
            frequency="Every 6 hours",
            ocr_available=True,
        )
        mock_pkg.return_value = PackageExtracted(
            medicine_name="Ibugesic",
            active_ingredients=[IngredientStrength(name="Ibuprofen", strength="20 mg/ml")],
            dosage_form="Syrup",
            ocr_available=True,
        )
        res = prescription_service.verify_prescription_and_package_photos("rx", "f", "b")
        assert res.final_decision == "SAME"
        assert "5 ml" in res.dosage_instructions
        assert "Every 6 hours" in res.dosage_instructions

        # 9. Injection concentration vs administered dose
        mock_rx.return_value = PrescriptionExtracted(
            medicine_name="Gentamicin Injection",
            active_ingredients=[IngredientStrength(name="Gentamicin", strength="40 mg/ml")],
            dosage_form="Injection",
            prescribed_dose="2 ml",
            frequency="Once daily",
            ocr_available=True,
        )
        mock_pkg.return_value = PackageExtracted(
            medicine_name="Genticyn",
            active_ingredients=[IngredientStrength(name="Gentamicin", strength="40 mg/ml")],
            dosage_form="Injection",
            ocr_available=True,
        )
        res = prescription_service.verify_prescription_and_package_photos("rx", "f", "b")
        assert res.final_decision == "SAME"
        assert "2 ml" in res.dosage_instructions

        # 10 & 11 & 14. Tablets per administration, frequency, and package strength != prescribed dose
        mock_rx.return_value = PrescriptionExtracted(
            medicine_name="Azithromycin 250",
            active_ingredients=[IngredientStrength(name="Azithromycin", strength="250 mg")],
            dosage_form="Tablet",
            prescribed_dose="2 tablets",
            frequency="Once daily",
            ocr_available=True,
        )
        mock_pkg.return_value = PackageExtracted(
            medicine_name="Azee 250",
            active_ingredients=[IngredientStrength(name="Azithromycin", strength="250 mg")],
            dosage_form="Tablet",
            ocr_available=True,
        )
        res = prescription_service.verify_prescription_and_package_photos("rx", "f", "b")
        assert res.final_decision == "SAME"
        assert "2 tablets" in res.dosage_instructions
        assert "Once daily" in res.dosage_instructions

        # 12 & 13. Missing/ambiguous dosage & uncertain package OCR -> INSUFFICIENT_INFORMATION
        mock_pkg.return_value = PackageExtracted(
            medicine_name=None,
            active_ingredients=[],
            dosage_form=None,
            ocr_available=False,
        )
        res = prescription_service.verify_prescription_and_package_photos("rx", "f", "b")
        assert res.final_decision == "INSUFFICIENT_INFORMATION"
        assert res.missing_information
