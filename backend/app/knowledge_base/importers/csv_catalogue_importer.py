import csv
from pathlib import Path
from typing import Dict, Any
from sqlalchemy.orm import Session
from app.models.catalogue import IndianMedicineCatalogue


def import_catalogue_csv_batch(
    db: Session,
    csv_path: Path,
    batch_size: int = 1000,
    start_row: int = 0,
    max_rows: int = 0,
) -> Dict[str, Any]:
    """Resumable batched importer for indian_medicine_data.csv."""
    processed = 0
    created = 0
    skipped = 0
    errors = 0

    with open(csv_path, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        batch = []
        for idx, row in enumerate(reader):
            if idx < start_row:
                continue
            if max_rows > 0 and processed >= max_rows:
                break

            processed += 1
            dataset_id = (row.get("id") or "").strip()
            name = (row.get("name") or "").strip()
            if not dataset_id or not name:
                errors += 1
                continue

            exists = (
                db.query(IndianMedicineCatalogue.id)
                .filter(IndianMedicineCatalogue.dataset_id == dataset_id)
                .first()
            )
            if exists:
                skipped += 1
                continue

            is_disc = str(row.get("Is_discontinued") or "").strip().lower() in {"true", "1", "yes"}
            batch.append(
                IndianMedicineCatalogue(
                    dataset_id=dataset_id,
                    name=name,
                    price_inr=(row.get("price(₹)") or "").strip() or None,
                    is_discontinued=is_disc,
                    manufacturer_name=(row.get("manufacturer_name") or "").strip() or None,
                    product_type=(row.get("type") or "").strip() or None,
                    pack_size_label=(row.get("pack_size_label") or "").strip() or None,
                    short_composition1=(row.get("short_composition1") or "").strip() or None,
                    short_composition2=(row.get("short_composition2") or "").strip() or None,
                )
            )
            if len(batch) >= batch_size:
                db.bulk_save_objects(batch)
                db.commit()
                created += len(batch)
                batch.clear()

        if batch:
            db.bulk_save_objects(batch)
            db.commit()
            created += len(batch)

    return {
        "processed": processed,
        "created": created,
        "skipped": skipped,
        "errors": errors,
    }
