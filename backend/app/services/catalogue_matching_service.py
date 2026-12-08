import re
from typing import Dict, Any, List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.models.catalogue import IndianMedicineCatalogue
from app.schemas.detection import ExtractedFields


def _row_to_dict(row: IndianMedicineCatalogue) -> Dict[str, Any]:
    return {
        "dataset_id": row.dataset_id,
        "name": row.name,
        "manufacturer_name": row.manufacturer_name,
        "product_type": row.product_type,
        "pack_size_label": row.pack_size_label,
        "short_composition1": row.short_composition1,
        "short_composition2": row.short_composition2,
        "is_discontinued": row.is_discontinued,
    }


def match_catalogue(db: Session, extracted: ExtractedFields) -> Dict[str, Any]:
    """Staged matching against IndianMedicineCatalogue without inventing clinical data."""
    if db.query(IndianMedicineCatalogue.id).first() is None:
        return {
            "status": "NOT_MATCHED",
            "best_candidate": None,
            "alternatives": [],
            "match_score": 0.0,
            "reasons": ["Indian medicine catalogue is not populated in the database."],
        }

    candidates: List[IndianMedicineCatalogue] = []
    reasons: List[str] = []

    # Stage 1 & 2: Exact / normalized brand match
    if extracted.brand_name:
        brand_clean = re.sub(r"[-_]+", " ", extracted.brand_name).strip()
        exact = (
            db.query(IndianMedicineCatalogue)
            .filter(IndianMedicineCatalogue.name.ilike(brand_clean))
            .limit(5)
            .all()
        )
        if exact:
            candidates = exact
            reasons.append(f"Exact brand match for '{brand_clean}'")
        else:
            starts_with = (
                db.query(IndianMedicineCatalogue)
                .filter(IndianMedicineCatalogue.name.ilike(f"{brand_clean}%"))
                .limit(5)
                .all()
            )
            if starts_with:
                candidates = starts_with
                reasons.append(f"Exact prefix brand match for '{brand_clean}'")
            else:
                partial = (
                    db.query(IndianMedicineCatalogue)
                    .filter(IndianMedicineCatalogue.name.ilike(f"%{brand_clean}%"))
                    .limit(5)
                    .all()
                )
                if partial:
                    candidates = partial
                    reasons.append(f"Normalized brand match for '{brand_clean}'")

    # Stage 3: Generic ingredient & strength match
    if not candidates and extracted.generic_name:
        gen = extracted.generic_name.strip()
        q = db.query(IndianMedicineCatalogue).filter(
            or_(
                IndianMedicineCatalogue.short_composition1.ilike(f"%{gen}%"),
                IndianMedicineCatalogue.short_composition2.ilike(f"%{gen}%"),
            )
        )
        if extracted.strength:
            str_clean = extracted.strength.strip().replace(" ", "")
            q = q.filter(
                or_(
                    IndianMedicineCatalogue.short_composition1.ilike(f"%{str_clean}%"),
                    IndianMedicineCatalogue.short_composition1.ilike(f"%{extracted.strength.strip()}%"),
                )
            )
        candidates = q.limit(5).all()
        if candidates:
            reasons.append(f"Composition match for '{gen}'")

    if not candidates:
        return {
            "status": "NOT_MATCHED",
            "best_candidate": None,
            "alternatives": [],
            "match_score": 0.0,
            "reasons": ["No matching entry found in Indian medicine catalogue."],
        }

    if len(candidates) == 1:
        status = "MATCHED" if extracted.brand_name else "POSSIBLE_MATCH"
        score = 0.9 if status == "MATCHED" else 0.7
    else:
        status = "AMBIGUOUS"
        score = 0.6

    return {
        "status": status,
        "best_candidate": _row_to_dict(candidates[0]),
        "alternatives": [_row_to_dict(c) for c in candidates[1:]],
        "match_score": score,
        "reasons": reasons,
    }
