import json
from pathlib import Path
from typing import List, Dict, Any
from sqlalchemy.orm import Session
from pydantic import ValidationError
from app.models.medicine import Medicine
from app.models.audit import ImportHistory
from app.schemas.medicine import MedicineCreate
from app.services.medicine_service import find_duplicate


def import_medicines_from_records(
    db: Session,
    records: List[Dict[str, Any]],
    source_name: str,
    created_by: str = "system",
    rollback_on_error: bool = False,
) -> ImportHistory:
    created = 0
    skipped = 0
    failed = 0
    errors: List[str] = []

    try:
        for idx, raw in enumerate(records):
            try:
                item = MedicineCreate(**raw)
                existing = find_duplicate(db, item)
                if existing:
                    skipped += 1
                    continue
                med = Medicine(**item.model_dump())
                db.add(med)
                db.flush()
                created += 1
            except (ValidationError, Exception) as exc:
                failed += 1
                errors.append(f"Row {idx}: {str(exc)}")
                if rollback_on_error:
                    raise

        status = "SUCCESS" if failed == 0 else "PARTIAL"
        db.commit()
    except Exception as exc:
        db.rollback()
        status = "ROLLED_BACK"
        created = 0
        errors.append(f"Transaction rolled back: {str(exc)}")

    history = ImportHistory(
        source_name=source_name,
        records_total=len(records),
        records_created=created,
        records_skipped=skipped,
        records_failed=failed,
        status=status,
        error_log="\n".join(errors) if errors else None,
        created_by=created_by,
    )
    db.add(history)
    db.commit()
    db.refresh(history)
    return history


def import_from_json_file(
    db: Session,
    file_path: Path,
    source_name: str,
    created_by: str = "system",
) -> ImportHistory:
    with open(file_path, "r", encoding="utf-8") as f:
        records = json.load(f)
    return import_medicines_from_records(
        db=db,
        records=records,
        source_name=source_name,
        created_by=created_by,
    )
