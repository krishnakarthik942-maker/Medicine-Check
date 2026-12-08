import io
from unittest.mock import patch
from PIL import Image, ImageDraw, ImageFont
import pytesseract
from fastapi.testclient import TestClient
from app.main import app
from app.services import ocr_service

client = TestClient(app)


def _render_text_image(lines: list[str]) -> bytes:
    height = max(300, 40 + len(lines) * 50)
    img = Image.new("RGB", (800, height), color="white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=28)
    y = 30
    for line in lines:
        draw.text((30, y), line, fill="black", font=font)
        y += 50
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_tesseract_executable_available():
    version = pytesseract.get_tesseract_version()
    assert str(version).startswith("5.")


def test_actual_ocr_invocation_and_extraction():
    img_bytes = _render_text_image(["Dolo 650", "Paracetamol 650 mg", "Tablet"])
    preprocessed = ocr_service.preprocess_image_for_ocr(img_bytes)
    text, ocr_ok = ocr_service.run_ocr(preprocessed)
    assert ocr_ok is True
    assert "Dolo" in text or "Paracetamol" in text


def test_empty_ocr_output_handled_gracefully():
    blank = Image.new("RGB", (200, 100), color="white")
    buf = io.BytesIO()
    blank.save(buf, format="PNG")
    buf.seek(0)

    res = client.post(
        "/api/prescription/ocr",
        files={"file": ("blank.png", buf, "image/png")},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["ocr_available"] is True
    assert "active_ingredients" in data["uncertain_fields"]


def test_ocr_failure_handling():
    img_bytes = _render_text_image(["Dolo 650"])
    preprocessed = ocr_service.preprocess_image_for_ocr(img_bytes)
    with patch("pytesseract.image_to_string", side_effect=pytesseract.TesseractNotFoundError()):
        text, ocr_ok = ocr_service.run_ocr(preprocessed)
        assert text == ""
        assert ocr_ok is False


def test_prescription_and_package_ocr_endpoints_with_real_text_image():
    rx_bytes = _render_text_image(["Dolo 650", "Paracetamol 650 mg", "Tablet"])
    res_rx = client.post(
        "/api/prescription/ocr",
        files={"file": ("rx.png", io.BytesIO(rx_bytes), "image/png")},
    )
    assert res_rx.status_code == 200
    assert res_rx.json()["ocr_available"] is True

    pkg_bytes = _render_text_image(["Dolo 650", "Paracetamol 650 mg", "Tablet"])
    res_pkg = client.post(
        "/api/prescription/package-ocr",
        files={"file": ("pkg.png", io.BytesIO(pkg_bytes), "image/png")},
    )
    assert res_pkg.status_code == 200
    assert res_pkg.json()["ocr_available"] is True


def test_region_based_ocr_crops():
    img_bytes = _render_text_image(["Calpol 500", "Paracetamol 500 mg", "B.No: CP123"])
    preprocessed = ocr_service.preprocess_image_for_ocr(img_bytes)
    crops = ocr_service._extract_text_regions(preprocessed)
    assert len(crops) >= 1
    text, ok = ocr_service.run_ocr_multi_psm(img_bytes)
    assert ok is True
    assert "Calpol" in text or "Paracetamol" in text


def test_all_seven_fields_including_mfg_date_rendered_image():
    img_bytes = _render_text_image([
        "Dolo 650",
        "Paracetamol 650 mg",
        "Mfd. by: Micro Labs Ltd",
        "B.No: DL1234",
        "Mfg Date: 06/2026",
        "Exp: 12/2028",
    ])
    res = client.post(
        "/api/detection/analyze",
        files={"file": ("seven_fields.png", io.BytesIO(img_bytes), "image/png")},
    )
    assert res.status_code == 200
    ef = res.json()["extracted_fields"]
    assert ef["brand_name"] == "Dolo 650"
    assert ef["generic_name"] == "Paracetamol"
    assert ef["strength"] == "650 mg"
    assert ef["manufacturer"] == "Micro Labs Ltd"
    assert ef["batch_number"] == "DL1234"
    assert ef["mfg_date"] == "06/2026"
    assert ef["exp_date"] == "12/2028"
    assert ef["field_evidence"]["mfg_date"]["status"] == "EXTRACTED"
    assert ef["field_evidence"]["exp_date"]["status"] == "EXTRACTED"
