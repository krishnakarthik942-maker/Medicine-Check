from typing import Optional, Tuple, List
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.models.medicine import Medicine, VerificationStatus
from app.schemas.medicine import MedicineCreate, MedicineUpdate


def get_medicine_by_id(db: Session, medicine_id: int) -> Optional[Medicine]:
    return db.query(Medicine).filter(Medicine.id == medicine_id).first()


def list_medicines(
    db: Session,
    skip: int = 0,
    limit: int = 20,
    verification_status: Optional[VerificationStatus] = None,
) -> Tuple[int, List[Medicine]]:
    query = db.query(Medicine)
    if verification_status is not None:
        query = query.filter(Medicine.verification_status == verification_status)
    total = query.count()
    items = query.order_by(Medicine.brand_name.asc()).offset(skip).limit(limit).all()
    return total, items


def search_medicines(
    db: Session,
    q: str,
    skip: int = 0,
    limit: int = 20,
) -> Tuple[int, List[Medicine]]:
    term = f"%{q.strip()}%"
    query = db.query(Medicine).filter(
        or_(
            Medicine.brand_name.ilike(term),
            Medicine.generic_name.ilike(term),
            Medicine.active_ingredients.ilike(term),
            Medicine.manufacturer.ilike(term),
            Medicine.strength.ilike(term),
            Medicine.dosage_form.ilike(term),
        )
    )
    total = query.count()
    items = query.order_by(Medicine.brand_name.asc()).offset(skip).limit(limit).all()
    return total, items


def find_duplicate(db: Session, data: MedicineCreate) -> Optional[Medicine]:
    return (
        db.query(Medicine)
        .filter(
            Medicine.brand_name.ilike(data.brand_name.strip()),
            Medicine.generic_name.ilike(data.generic_name.strip()),
            Medicine.strength.ilike(data.strength.strip()),
            Medicine.manufacturer.ilike(data.manufacturer.strip()),
        )
        .first()
    )


def create_medicine(db: Session, data: MedicineCreate) -> Medicine:
    medicine = Medicine(**data.model_dump())
    db.add(medicine)
    db.commit()
    db.refresh(medicine)
    return medicine


def update_medicine(
    db: Session, medicine: Medicine, data: MedicineUpdate
) -> Medicine:
    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(medicine, field, value)
    db.commit()
    db.refresh(medicine)
    return medicine
