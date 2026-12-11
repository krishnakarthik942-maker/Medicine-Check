"""VerifyMed-style clinically conservative alternative medicine route."""

from typing import Any, Dict, Optional
from fastapi import APIRouter, Query

from app.config import get_db_path
from app.safety.alternative_service import find_alternatives

router = APIRouter(prefix="/api/medicines", tags=["alternatives"])


@router.get("/alternatives")
def get_alternatives(
    q: str = Query(..., min_length=1),
    symptom: Optional[str] = Query(None),
    age: Optional[int] = Query(None, ge=0, le=120),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
) -> Dict[str, Any]:
    return find_alternatives(
        db_path=get_db_path(),
        query=q,
        symptom=symptom,
        age=age,
        skip=skip,
        limit=limit,
    )
