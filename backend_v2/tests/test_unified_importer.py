import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.importers.unified_importer import UnifiedImporter  # noqa: E402
from app.matching.composition_parser import parse_composition_components  # noqa: E402


def test_multi_ingredient_and_slash_parsing():
    comps = parse_composition_components("Amoxycillin (500mg)", "Clavulanic Acid (125mg)")
    assert len(comps) == 2
    assert comps[0]["ingredient_name"] == "Amoxicillin"
    assert comps[0]["strength_text"] == "500 mg"
    assert comps[1]["ingredient_name"] == "Clavulanic acid"
    assert comps[1]["strength_text"] == "125 mg"

    combo = parse_composition_components("Co-amoxiclav 500/125mg")
    assert len(combo) == 2
    assert [c["strength_text"] for c in combo] == ["500 mg", "125 mg"]


def test_idempotent_import_conflicts_and_rollback(tmp_path):
    db_path = tmp_path / "importer_test.db"
    imp = UnifiedImporter(db_path)

    sample_batch = [
        {
            "brand_name": "Dolo 650",
            "generic_name": "Paracetamol",
            "active_ingredients": "Paracetamol 650 mg",
            "strength_summary": "650 mg",
            "dosage_form": "Tablet",
            "manufacturer_name": "Micro Labs Ltd",
        },
        {
            "brand_name": "",  # invalid empty brand -> rejected
            "generic_name": "Paracetamol",
        },
        {
            "brand_name": "Augmentin 625 Duo",
            "manufacturer_name": "GSK",
            "comp1": "Amoxycillin (500mg)",
            "comp2": "Clavulanic Acid (125mg)",
            "dosage_form": "Tablet",
        },
    ]

    r1 = imp.import_records(
        source_code="test_src_1",
        source_name="Test Source 1",
        source_type="csv",
        source_path="batch1.csv",
        source_url="",
        records=sample_batch,
    )
    assert r1["created"] == 2
    assert r1["rejected"] == 1
    assert r1["duplicates"] == 0

    # Re-importing exact same batch must be idempotent (0 created, 2 duplicates)
    r2 = imp.import_records(
        source_code="test_src_1",
        source_name="Test Source 1",
        source_type="csv",
        source_path="batch1.csv",
        source_url="",
        records=sample_batch,
    )
    assert r2["created"] == 0
    assert r2["duplicates"] == 2

    # Different strength of same brand is preserved as distinct product
    r3 = imp.import_records(
        source_code="test_src_2",
        source_name="Test Source 2",
        source_type="csv",
        source_path="batch2.csv",
        source_url="",
        records=[
            {
                "brand_name": "Dolo 650",
                "active_ingredients": "Acetaminophen 500 mg",
                "strength_summary": "650 mg",
                "dosage_form": "Tablet",
                "manufacturer_name": "Micro Labs Ltd",
            }
        ],
    )
    assert r3["conflicts"] == 1

    # Admin CSV import + rollback
    csv_data = (
        "brand_name,generic_name,active_ingredients,strength,dosage_form,manufacturer\n"
        "CsvRollMed,Cetirizine,Cetirizine 10 mg,10 mg,Tablet,TestMfg\n"
    ).encode("utf-8")
    csv_res = imp.import_csv_bytes(csv_data, "upload.csv", actor="testadmin")
    assert csv_res["created"] == 1
    removed = imp.rollback_import(csv_res["import_id"])
    assert removed == 1
