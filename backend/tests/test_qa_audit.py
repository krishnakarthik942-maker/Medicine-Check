import io
import cv2
import numpy as np
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app, _seed_initial_data
from app.database import Base, engine, SessionLocal
from app.services import ocr_service, matching_service
from app.schemas.detection import ExtractedFields
from app.security.auth import get_password_hash, verify_password, create_access_token

Base.metadata.create_all(bind=engine)
_seed_initial_data()
client = TestClient(app)


def _make_png_bytes(width=300, height=150, color=(255, 255, 255)) -> bytes:
    img = Image.new("RGB", (width, height), color=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_blurry_and_dark_image_preprocessing():
    # Dark / poor-lighting image
    dark_bytes = _make_png_bytes(color=(15, 15, 15))
    preprocessed = ocr_service.preprocess_image_for_ocr(dark_bytes)
    assert preprocessed is not None
    assert preprocessed.shape[0] >= 800 or preprocessed.shape[1] >= 800

    # Blurry image
    img_np = np.full((200, 400, 3), 200, dtype=np.uint8)
    blurred = cv2.GaussianBlur(img_np, (15, 15), 0)
    _, encoded = cv2.imencode(".png", blurred)
    res = client.post(
        "/api/detection/analyze",
        files={"file": ("blurry.png", encoded.tobytes(), "image/png")},
    )
    assert res.status_code == 200
    assert res.json()["category_code"] == "C"  # Insufficient information


def test_detection_edge_cases():
    db = SessionLocal()
    try:
        # 1. Unknown medicine packaging
        unknown = ExtractedFields(
            brand_name="UnknownBrandXYZ",
            generic_name="UnknownIngredient",
            strength="999 mg",
            manufacturer="Unknown Pharma",
        )
        matched = matching_service.find_best_medicine_match(db, unknown)
        assert matched is None

        # 2. Missing batch number
        dolo_no_batch = ExtractedFields(
            brand_name="Dolo 650",
            generic_name="Paracetamol",
            strength="650 mg",
            manufacturer="Micro Labs Ltd",
            exp_date="12/2028",
        )
        dolo_med = matching_service.find_best_medicine_match(db, dolo_no_batch)
        assert dolo_med is not None
        res_no_batch = matching_service.analyze_indicators(dolo_no_batch, dolo_med)
        assert "Batch Number" in res_no_batch["missing_fields"]

        # 3. Mismatched manufacturer -> Category B
        bad_mfg = ExtractedFields(
            brand_name="Dolo 650",
            generic_name="Paracetamol",
            strength="650 mg",
            manufacturer="Fake Pharma Co",
            batch_number="B123",
            exp_date="12/2028",
        )
        res_bad_mfg = matching_service.analyze_indicators(bad_mfg, dolo_med)
        assert res_bad_mfg["category_code"] == "B"
        assert "Manufacturer" in res_bad_mfg["mismatched_fields"]

        # 4. Incorrect strength -> Category B
        bad_str = ExtractedFields(
            brand_name="Dolo 650",
            generic_name="Paracetamol",
            strength="500 mg",
            manufacturer="Micro Labs Ltd",
            batch_number="B123",
            exp_date="12/2028",
        )
        res_bad_str = matching_service.analyze_indicators(bad_str, dolo_med)
        assert res_bad_str["category_code"] == "B"
        assert "Strength" in res_bad_str["mismatched_fields"]
    finally:
        db.close()


def test_security_audit_checks():
    # Password hashing
    hashed = get_password_hash("StrongPass!123")
    assert verify_password("StrongPass!123", hashed) is True
    assert verify_password("WrongPass", hashed) is False

    # Tampered JWT
    token = create_access_token("admin", role="admin")
    tampered = token[:-4] + "xxxx"
    res = client.get("/api/admin/db-status", headers={"Authorization": f"Bearer {tampered}"})
    assert res.status_code == 401

    # Corrupted image upload
    res_corrupt = client.post(
        "/api/detection/analyze",
        files={"file": ("corrupt.jpg", b"\xff\xd8\xff\xe0corrupt", "image/jpeg")},
    )
    assert res_corrupt.status_code == 400

    # Empty file upload
    res_empty = client.post(
        "/api/detection/analyze",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert res_empty.status_code == 400

    # SQL Injection attempt in search
    sqli = client.get("/api/medicines/search?q=' OR 1=1 --")
    assert sqli.status_code == 200
    assert sqli.json()["total"] == 0


def test_noisy_ocr_text_returns_insufficient_info():
    extracted = ocr_service.extract_fields_from_text("ANOED Uiahy BAT THAT HSH TEH GAH Waly")
    assert extracted.brand_name is None
    extracted2 = ocr_service.extract_fields_from_text("q fees COO\nParacetamol")
    assert extracted2.brand_name is None
    assert extracted2.generic_name == "Paracetamol"
    extracted3 = ocr_service.extract_fields_from_text("NgRRTTS Rael — Scere} PRN cote\n8g:")
    assert extracted3.brand_name is None
    assert extracted3.strength is None
    extracted4 = ocr_service.extract_fields_from_text("4 fae) OO\nParacetamol")
    assert extracted4.brand_name is None
    assert extracted4.generic_name == "Paracetamol"
    extracted5 = ocr_service.extract_fields_from_text("Sia i\nParacetamol")
    assert extracted5.brand_name is None
    assert extracted5.generic_name == "Paracetamol"
    extracted6 = ocr_service.extract_fields_from_text("avy Pose\nParacetamol")
    assert extracted6.brand_name is None
    assert extracted6.generic_name == "Paracetamol"
    res4 = matching_service.analyze_indicators(extracted4, None)
    assert res4["category_code"] == "C"
    res = matching_service.analyze_indicators(extracted, None)
    assert res["category_code"] == "C"


def test_brand_evidence_validation_cases():
    # 1. Evidence map exists and contains candidate with high confidence
    ev_ok = [{"text": "Dolo 650", "confidence": 94.0, "bbox": [10, 10, 100, 20]}]
    r1 = ocr_service.extract_fields_from_text("Dolo 650\nParacetamol 650 mg", line_evidence=ev_ok)
    assert r1.brand_name == "Dolo 650"
    assert r1.field_evidence["brand_name"].status == "EXTRACTED"
    assert r1.field_evidence["brand_name"].confidence == 94.0
    assert r1.field_evidence["brand_name"].bbox == [10, 10, 100, 20]

    # 2. Evidence map exists but has no entry for fallback candidate -> rejected, generic preserved
    r2 = ocr_service.extract_fields_from_text("FallbackBrand\nParacetamol", line_evidence=[])
    assert r2.brand_name is None
    assert r2.field_evidence["brand_name"].status == "NOT_DETECTED"
    assert r2.generic_name == "Paracetamol"

    # 3. Evidence map is None (text-only mode) -> accepted
    r3 = ocr_service.extract_fields_from_text("Dolo 650\nParacetamol", line_evidence=None)
    assert r3.brand_name == "Dolo 650"

    # 4. Low-confidence candidate (< 50.0) -> rejected
    ev_low = [{"text": "NoisyBrand", "confidence": 32.0, "bbox": [0, 0, 50, 10]}]
    r4 = ocr_service.extract_fields_from_text("NoisyBrand\nParacetamol", line_evidence=ev_low)
    assert r4.brand_name is None
    assert r4.field_evidence["brand_name"].status == "NOT_DETECTED"
    assert r4.generic_name == "Paracetamol"


def test_stronger_rapidocr_evidence_wins_over_weak_tesseract_duplicate():
    mixed_evidence = [
        {"text": "4 « Paracetamol? :::3", "confidence": 24.5, "bbox": [36, 643, 921, 84]},
        {"text": "Paracetamol", "confidence": 99.55, "bbox": [135, 280, 262, 47]},
        {"text": "Dolo-650", "confidence": 95.83, "bbox": [132, 390, 178, 41]},
    ]
    res = ocr_service.extract_fields_from_text(
        "4 « Paracetamol? :::3\nParacetamol\nDolo-650",
        line_evidence=mixed_evidence,
    )
    assert res.brand_name == "Dolo-650"
    assert res.generic_name == "Paracetamol"
    assert res.field_evidence["generic_name"].confidence == 99.55
    assert res.field_evidence["generic_name"].status == "EXTRACTED"
    assert res.field_evidence["strength"].status == "NOT_DETECTED"


def test_genuine_last_upload_jpg_extraction():
    from pathlib import Path
    img_path = Path(__file__).resolve().parent.parent / "uploads" / "debug" / "last_upload.jpg"
    if not img_path.exists():
        return
    raw_text, line_evidence, ok = ocr_service.run_ocr_multi_psm_with_evidence(img_path.read_bytes())
    assert ok is True
    res = ocr_service.extract_fields_from_text(raw_text, line_evidence=line_evidence)
    assert res.brand_name == "Dolo-650"
    assert res.generic_name == "Paracetamol"
    for missing_field in ["strength", "manufacturer", "batch_number", "mfg_date", "exp_date"]:
        assert res.field_evidence[missing_field].status == "NOT_DETECTED"


def test_detection_returns_debug_diagnostics_when_debug_true():
    png_bytes = _make_png_bytes()
    res = client.post(
        "/api/detection/analyze",
        files={"file": ("diag.png", png_bytes, "image/png")},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["debug_diagnostics"] is not None
    assert "ocr_available" in data["debug_diagnostics"]
    assert "processing_ms" in data["debug_diagnostics"]
    assert "raw_ocr_text" in data["debug_diagnostics"]


def test_pabacetamol_fast_release_noisy_ocr_sample():
    sample = "I § PABACETAMOL FAST RELEASE TABLETS @ fd § x8 ! li! TABLETS. Sf Ess A) ja CUECORS Like iy. 6000000 ee Sf ny Xa ae earaaa eG"
    extracted = ocr_service.extract_fields_from_text(sample)
    assert extracted.generic_name == "Paracetamol"
    assert extracted.brand_name is None
    res = matching_service.analyze_indicators(extracted, None)
    assert res["category_code"] == "C"


def test_brand_evidence_validation_cases():
    # 1. Evidence map exists and contains candidate with high confidence
    ev_ok = [{"text": "Dolo 650", "confidence": 94.0, "bbox": [10, 10, 100, 20]}]
    r1 = ocr_service.extract_fields_from_text("Dolo 650\nParacetamol 650 mg", line_evidence=ev_ok)
    assert r1.brand_name == "Dolo 650"
    assert r1.field_evidence["brand_name"].status == "EXTRACTED"
    assert r1.field_evidence["brand_name"].confidence == 94.0
    assert r1.field_evidence["brand_name"].bbox == [10, 10, 100, 20]

    # 2. Evidence map exists but has no entry for fallback candidate -> rejected, generic preserved
    r2 = ocr_service.extract_fields_from_text("FallbackBrand\nParacetamol", line_evidence=[])
    assert r2.brand_name is None
    assert r2.field_evidence["brand_name"].status == "NOT_DETECTED"
    assert r2.generic_name == "Paracetamol"

    # 3. Evidence map is None (text-only mode) -> accepted
    r3 = ocr_service.extract_fields_from_text("Dolo 650\nParacetamol", line_evidence=None)
    assert r3.brand_name == "Dolo 650"

    # 4. Low-confidence candidate (< 50.0) -> rejected
    ev_low = [{"text": "NoisyBrand", "confidence": 32.0, "bbox": [0, 0, 50, 10]}]
    r4 = ocr_service.extract_fields_from_text("NoisyBrand\nParacetamol", line_evidence=ev_low)
    assert r4.brand_name is None
    assert r4.field_evidence["brand_name"].status == "NOT_DETECTED"
    assert r4.generic_name == "Paracetamol"


def test_stronger_rapidocr_evidence_wins_over_weak_tesseract_duplicate():
    mixed_evidence = [
        {"text": "4 « Paracetamol? :::3", "confidence": 24.5, "bbox": [36, 643, 921, 84]},
        {"text": "Paracetamol", "confidence": 99.55, "bbox": [135, 280, 262, 47]},
        {"text": "Dolo-650", "confidence": 95.83, "bbox": [132, 390, 178, 41]},
    ]
    res = ocr_service.extract_fields_from_text(
        "4 « Paracetamol? :::3\nParacetamol\nDolo-650",
        line_evidence=mixed_evidence,
    )
    assert res.brand_name == "Dolo-650"
    assert res.generic_name == "Paracetamol"
    assert res.field_evidence["generic_name"].confidence == 99.55
    assert res.field_evidence["generic_name"].status == "EXTRACTED"
    assert res.field_evidence["strength"].status == "NOT_DETECTED"


def test_genuine_last_upload_jpg_extraction():
    from pathlib import Path
    img_path = Path(__file__).resolve().parent.parent / "uploads" / "debug" / "last_upload.jpg"
    if not img_path.exists():
        return
    raw_text, line_evidence, ok = ocr_service.run_ocr_multi_psm_with_evidence(img_path.read_bytes())
    assert ok is True
    res = ocr_service.extract_fields_from_text(raw_text, line_evidence=line_evidence)
    assert res.brand_name == "Dolo-650"
    assert res.generic_name == "Paracetamol"
    for missing_field in ["strength", "manufacturer", "batch_number", "mfg_date", "exp_date"]:
        assert res.field_evidence[missing_field].status == "NOT_DETECTED"
