import io
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app, _seed_initial_data
from app.database import Base, engine, SessionLocal
from app.services import ocr_service, matching_service
from app.schemas.detection import ExtractedFields

Base.metadata.create_all(bind=engine)
_seed_initial_data()
client = TestClient(app)


def _get_admin_token() -> str:
    res = client.post(
        "/api/admin/login",
        json={"username": "admin", "password": "ChangeMeInProduction123!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


def test_medicine_search_exact_and_partial():
    res = client.get("/api/medicines/search?q=Dolo")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] >= 1
    assert any("Dolo 650" in item["brand_name"] for item in data["items"])

    res_partial = client.get("/api/medicines/search?q=Paracetamol")
    assert res_partial.status_code == 200
    assert res_partial.json()["total"] >= 2


def test_medicine_detail_and_sources():
    res = client.get("/api/medicines?limit=1")
    assert res.status_code == 200
    med_id = res.json()["items"][0]["id"]

    detail = client.get(f"/api/medicines/{med_id}")
    assert detail.status_code == 200
    assert "brand_name" in detail.json()

    sources = client.get(f"/api/medicines/{med_id}/sources")
    assert sources.status_code == 200
    assert "source_name" in sources.json()
    assert "verification_status" in sources.json()


def test_ocr_extraction_and_matching_categories():
    text = "Dolo 650\nParacetamol 650 mg\nMfd. by: Micro Labs Ltd\nB.No: DL1234\nExp: 12/2028"
    extracted = ocr_service.extract_fields_from_text(text)
    assert extracted.brand_name == "Dolo 650"
    assert extracted.strength == "650 mg"
    assert extracted.batch_number == "DL1234"
    assert extracted.exp_date == "12/2028"

    db = SessionLocal()
    try:
        matched = matching_service.find_best_medicine_match(db, extracted)
        assert matched is not None
        assert matched.brand_name == "Dolo 650"
        analysis = matching_service.analyze_indicators(extracted, matched)
        assert analysis["category_code"] == "A"

        # Expired test (Category D)
        expired_fields = ExtractedFields(
            brand_name="Dolo 650",
            generic_name="Paracetamol",
            strength="650 mg",
            exp_date="01/2020",
        )
        expired_analysis = matching_service.analyze_indicators(expired_fields, matched)
        assert expired_analysis["category_code"] == "D"
    finally:
        db.close()


def test_detection_endpoint_with_image():
    img = Image.new("RGB", (200, 100), color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    res = client.post(
        "/api/detection/analyze",
        files={"file": ("test.png", buf, "image/png")},
        data={"manual_text": "Dolo 650\nParacetamol 650 mg\nExp: 12/2028"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["category_code"] in {"A", "B", "C", "D"}
    assert "detection_id" in data

    # Fetch stored result
    res_get = client.get(f"/api/detection/{data['detection_id']}/result")
    assert res_get.status_code == 200


def test_detection_rejects_invalid_file():
    res = client.post(
        "/api/detection/analyze",
        files={"file": ("bad.txt", b"not an image", "text/plain")},
    )
    assert res.status_code == 400


def test_multi_view_package_analysis():
    from PIL import ImageDraw, ImageFont

    def _mk(lines):
        im = Image.new("RGB", (600, 160), color="white")
        dr = ImageDraw.Draw(im)
        font = ImageFont.load_default(size=24)
        y = 20
        for ln in lines:
            dr.text((20, y), ln, fill="black", font=font)
            y += 45
        b = io.BytesIO()
        im.save(b, format="PNG")
        b.seek(0)
        return b

    res = client.post(
        "/api/detection/analyze-package",
        files={
            "front_file": ("front.png", _mk(["Dolo 650", "Paracetamol 650 mg"]), "image/png"),
            "back_file": ("back.png", _mk(["Mfd. by: Micro Labs Ltd", "B.No: DL1234"]), "image/png"),
            "side_file": ("side.png", _mk(["Mfg Date: 06/2026", "Exp: 12/2028"]), "image/png"),
        },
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
    assert ef["field_evidence"]["brand_name"]["source_view"] == "front"
    assert ef["field_evidence"]["batch_number"]["source_view"] == "back"

    # Cross-view conflict: different strength on front vs back -> UNCERTAIN
    res_conflict = client.post(
        "/api/detection/analyze-package",
        files={
            "front_file": ("front.png", _mk(["Dolo 650", "Paracetamol 650 mg"]), "image/png"),
            "back_file": ("back.png", _mk(["Paracetamol 500 mg"]), "image/png"),
        },
    )
    assert res_conflict.status_code == 200
    ev_str = res_conflict.json()["extracted_fields"]["field_evidence"]["strength"]
    assert ev_str["status"] == "UNCERTAIN"
    assert "Conflicting values" in (ev_str["reason"] or "")


def test_catalogue_staged_matching():
    from app.database import SessionLocal
    from app.models.catalogue import IndianMedicineCatalogue
    from app.services import catalogue_matching_service
    from app.schemas.detection import ExtractedFields

    db = SessionLocal()
    try:
        if not db.query(IndianMedicineCatalogue).filter_by(dataset_id="TEST-CAT-1").first():
            db.add(
                IndianMedicineCatalogue(
                    dataset_id="TEST-CAT-1",
                    name="Dolo-650",
                    manufacturer_name="Micro Labs Ltd",
                    product_type="allopathy",
                    short_composition1="Paracetamol (650mg)",
                )
            )
            db.commit()
        res = catalogue_matching_service.match_catalogue(
            db, ExtractedFields(brand_name="Dolo-650", generic_name="Paracetamol")
        )
        assert res["status"] in {"MATCHED", "AMBIGUOUS"}
        assert res["best_candidate"] is not None
    finally:
        db.query(IndianMedicineCatalogue).filter_by(dataset_id="TEST-CAT-1").delete()
        db.commit()
        db.close()


def test_assistant_chat_and_emergency():
    res = client.post(
        "/api/assistant/chat",
        json={"message": "Tell me about Dolo 650", "language": "en"},
    )
    assert res.status_code == 200
    assert "Dolo 650" in res.json()["reply"]
    assert res.json()["is_emergency"] is False

    em_res = client.post(
        "/api/assistant/chat",
        json={"message": "I have severe chest pain", "language": "hi"},
    )
    assert em_res.status_code == 200
    assert em_res.json()["is_emergency"] is True
    assert "108" in em_res.json()["reply"]


def test_admin_unauthorized_and_authorized_flow():
    unauth = client.get("/api/admin/db-status")
    assert unauth.status_code == 401

    token = _get_admin_token()
    headers = {"Authorization": f"Bearer {token}"}

    status_res = client.get("/api/admin/db-status", headers=headers)
    assert status_res.status_code == 200
    assert status_res.json()["total_records"] >= 5

    # Test duplicate detection & rollback on error
    imp_res = client.post(
        "/api/admin/import",
        headers=headers,
        json={
            "source_name": "Test Rollback Import",
            "rollback_on_error": True,
            "records": [{"brand_name": ""}],  # invalid
        },
    )
    assert imp_res.status_code == 200
    assert imp_res.json()["status"] == "ROLLED_BACK"
