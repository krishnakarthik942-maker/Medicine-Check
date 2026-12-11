"""Intelligent public medicine catalogue search routes."""

from typing import Any, Dict, Optional
from fastapi import APIRouter, HTTPException, Query

from app.config import get_db_path
from app.repositories.medicine_repo import MedicineRepository
from app.schemas.public import CatalogueSearchResponse

router = APIRouter(prefix="/api/medicines", tags=["medicines"])


@router.get("/catalogue/search", response_model=CatalogueSearchResponse)
@router.get("/search", response_model=CatalogueSearchResponse)
def search_medicines(
    q: str = Query("", description="Brand, generic, active ingredient, or manufacturer query"),
    ingredient: str = Query(""),
    strength: str = Query(""),
    dosage_form: str = Query(""),
    manufacturer: str = Query(""),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> CatalogueSearchResponse:
    repo = MedicineRepository(get_db_path())
    items, total, suggestion = repo.search_medicines(
        q=q,
        ingredient=ingredient,
        strength=strength,
        dosage_form=dosage_form,
        manufacturer=manufacturer,
        limit=limit,
        offset=offset,
    )
    return CatalogueSearchResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        spelling_suggestion=suggestion,
    )


@router.get("/{med_id}")
def get_medicine_detail(med_id: int) -> Dict[str, Any]:
    item = MedicineRepository(get_db_path()).get_by_id(med_id)
    if not item:
        raise HTTPException(status_code=404, detail="Medicine not found")
    return item
