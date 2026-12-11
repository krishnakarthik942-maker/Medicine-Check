import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.importers.unified_importer import UnifiedImporter  # noqa: E402
from app.repositories.medicine_repo import MedicineRepository  # noqa: E402
from app.safety.alternative_service import (  # noqa: E402
    EXACT_EQUIVALENT,
    NOT_EQUIVALENT,
    find_alternatives,
)


def _seed_test_db(db_path: Path) -> None:
    imp = UnifiedImporter(db_path)
    imp.seed_curated_aliases()
    imp.import_records(
        source_code="test_seed",
        source_name="Test Seed",
        source_type="json",
        source_path="seed.json",
        source_url="",
        records=[
            {
                "brand_name": "Dolo-650",
                "generic_name": "Paracetamol",
                "active_ingredients": "Paracetamol 650 mg",
                "strength_summary": "650 mg",
                "dosage_form": "Tablet",
                "manufacturer_name": "Micro Labs",
                "verified": 1,
            },
            {
                "brand_name": "Pacimol 650",
                "generic_name": "Acetaminophen",
                "active_ingredients": "Paracetamol 650 mg",
                "strength_summary": "650 mg",
                "dosage_form": "Tablet",
                "manufacturer_name": "Ipca",
                "verified": 1,
            },
            {
                "brand_name": "Calpol 500",
                "generic_name": "Paracetamol",
                "active_ingredients": "Paracetamol 500 mg",
                "strength_summary": "500 mg",
                "dosage_form": "Tablet",
                "manufacturer_name": "GSK",
                "verified": 1,
            },
            {
                "brand_name": "Combiflam",
                "generic_name": "Ibuprofen + Paracetamol",
                "active_ingredients": "Ibuprofen 400 mg + Paracetamol 325 mg",
                "dosage_form": "Tablet",
                "manufacturer_name": "Sanofi",
                "verified": 1,
            },
        ],
    )


def test_search_normalization_aliases_and_spelling_suggestions(tmp_path):
    db_path = tmp_path / "search_test.db"
    _seed_test_db(db_path)
    repo = MedicineRepository(db_path)

    # Hyphen-normalized brand search
    items, total, _ = repo.search_medicines(q="dolo 650")
    assert total >= 1
    assert items[0]["brand_name"] == "Dolo-650"

    # Generic synonym search (Acetaminophen finds Paracetamol products too)
    items_syn, total_syn, _ = repo.search_medicines(q="Acetaminophen")
    assert total_syn >= 3

    # Misspelled query gives conservative suggestion without falsely claiming match
    items_typo, total_typo, suggestion = repo.search_medicines(q="Paracetomol")
    assert total_typo == 0
    assert suggestion == "Paracetamol"


def test_alternative_classification_and_safety_warnings(tmp_path):
    db_path = tmp_path / "alt_test.db"
    _seed_test_db(db_path)

    res = find_alternatives(db_path, query="Dolo-650", symptom="Fever", age=70)
    assert res["original_medicine"]["brand_name"] == "Dolo-650"
    assert res["symptom_info"] is not None
    assert len(res["age_warnings"]) >= 1

    cls_by_name = {a["brand_name"]: a["classification"] for a in res["alternatives"]}
    assert cls_by_name["Pacimol 650"] == EXACT_EQUIVALENT
    # Different strength (500 mg vs 650 mg) and combo product must be NOT_EQUIVALENT
    assert cls_by_name["Calpol 500"] == NOT_EQUIVALENT
    assert cls_by_name["Combiflam"] == NOT_EQUIVALENT
