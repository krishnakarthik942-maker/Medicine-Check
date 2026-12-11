from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.medicine import VerificationStatus
from app.schemas.medicine import (
    MedicineResponse,
    MedicineSearchResponse,
    MedicineSourceResponse,
)
from app.services import medicine_service

router = APIRouter(prefix="/api/medicines", tags=["Medicines"])


@router.get("", response_model=MedicineSearchResponse)
def list_medicines(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    verification_status: Optional[VerificationStatus] = None,
    db: Session = Depends(get_db),
):
    total, items = medicine_service.list_medicines(
        db, skip=skip, limit=limit, verification_status=verification_status
    )
    return {"total": total, "items": items}


@router.get("/search", response_model=MedicineSearchResponse)
def search_medicines(
    q: str = Query(..., min_length=1, description="Search by brand, generic, ingredient, manufacturer, strength, or form"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    total, items = medicine_service.search_medicines(db, q=q, skip=skip, limit=limit)
    return {"total": total, "items": items}


@router.get("/{medicine_id}", response_model=MedicineResponse)
def get_medicine(medicine_id: int, db: Session = Depends(get_db)):
    medicine = medicine_service.get_medicine_by_id(db, medicine_id)
    if not medicine:
        raise HTTPException(status_code=404, detail="Medicine not found")
    return medicine


@router.get("/{medicine_id}/sources", response_model=MedicineSourceResponse)
def get_medicine_sources(medicine_id: int, db: Session = Depends(get_db)):
    medicine = medicine_service.get_medicine_by_id(db, medicine_id)
    if not medicine:
        raise HTTPException(status_code=404, detail="Medicine not found")
    return {
        "id": medicine.id,
        "brand_name": medicine.brand_name,
        "source_name": medicine.source_name,
        "source_url": medicine.source_url,
        "verification_status": medicine.verification_status,
        "last_verified_at": medicine.last_verified_at,
    }
