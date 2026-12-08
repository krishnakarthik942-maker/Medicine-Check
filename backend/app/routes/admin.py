from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.config import get_settings
from app.database import get_db
from app.models.medicine import Medicine, VerificationStatus
from app.models.audit import ImportHistory, AuditLog
from app.schemas.medicine import MedicineUpdate, MedicineResponse, MedicineSearchResponse
from app.services import medicine_service
from app.knowledge_base.importers.json_importer import import_medicines_from_records
from app.security.auth import create_access_token, get_current_admin

router = APIRouter(prefix="/api/admin", tags=["Admin"])
settings = get_settings()


class AdminLoginRequest(BaseModel):
    username: str
    password: str


class AdminImportRequest(BaseModel):
    source_name: str
    records: List[Dict[str, Any]]
    rollback_on_error: bool = False


@router.post("/login")
def admin_login(payload: AdminLoginRequest):
    if (
        payload.username != settings.ADMIN_DEFAULT_USERNAME
        or payload.password != settings.ADMIN_DEFAULT_PASSWORD
    ):
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = create_access_token(subject=payload.username, role="admin")
    return {"access_token": token, "token_type": "bearer", "username": payload.username}


@router.get("/db-status")
def get_db_status(
    db: Session = Depends(get_db),
    admin: dict = Depends(get_current_admin),
):
    total = db.query(Medicine).count()
    verified = db.query(Medicine).filter(Medicine.verification_status == VerificationStatus.VERIFIED).count()
    provisional = db.query(Medicine).filter(Medicine.verification_status == VerificationStatus.PROVISIONAL).count()
    unverified = db.query(Medicine).filter(Medicine.verification_status == VerificationStatus.UNVERIFIED).count()
    recent_imports = (
        db.query(ImportHistory).order_by(ImportHistory.created_at.desc()).limit(10).all()
    )
    return {
        "total_records": total,
        "verified_records": verified,
        "provisional_records": provisional,
        "unverified_records": unverified,
        "recent_imports": [
            {
                "id": imp.id,
                "source_name": imp.source_name,
                "records_total": imp.records_total,
                "records_created": imp.records_created,
                "records_skipped": imp.records_skipped,
                "records_failed": imp.records_failed,
                "status": imp.status,
                "created_by": imp.created_by,
                "created_at": imp.created_at,
            }
            for imp in recent_imports
        ],
    }


@router.get("/medicines", response_model=MedicineSearchResponse)
def admin_list_medicines(
    q: Optional[str] = Query(None),
    verification_status: Optional[VerificationStatus] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    admin: dict = Depends(get_current_admin),
):
    if q and q.strip():
        total, items = medicine_service.search_medicines(db, q=q, skip=skip, limit=limit)
    else:
        total, items = medicine_service.list_medicines(
            db, skip=skip, limit=limit, verification_status=verification_status
        )
    return {"total": total, "items": items}


@router.post("/import")
def admin_import_medicines(
    payload: AdminImportRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(get_current_admin),
):
    history = import_medicines_from_records(
        db=db,
        records=payload.records,
        source_name=payload.source_name,
        created_by=admin["username"],
        rollback_on_error=payload.rollback_on_error,
    )
    audit = AuditLog(
        actor=admin["username"],
        action="IMPORT_MEDICINES",
        target_type="ImportHistory",
        target_id=str(history.id),
        details=f"Source: {payload.source_name}, Status: {history.status}, Created: {history.records_created}",
    )
    db.add(audit)
    db.commit()
    return {
        "import_id": history.id,
        "status": history.status,
        "records_total": history.records_total,
        "records_created": history.records_created,
        "records_skipped": history.records_skipped,
        "records_failed": history.records_failed,
        "error_log": history.error_log,
    }


@router.put("/medicines/{medicine_id}", response_model=MedicineResponse)
def admin_update_medicine(
    medicine_id: int,
    payload: MedicineUpdate,
    db: Session = Depends(get_db),
    admin: dict = Depends(get_current_admin),
):
    medicine = medicine_service.get_medicine_by_id(db, medicine_id)
    if not medicine:
        raise HTTPException(status_code=404, detail="Medicine not found")

    old_status = medicine.verification_status.value
    updated = medicine_service.update_medicine(db, medicine, payload)
    if payload.verification_status == VerificationStatus.VERIFIED:
        updated.last_verified_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(updated)

    audit = AuditLog(
        actor=admin["username"],
        action="UPDATE_MEDICINE",
        target_type="Medicine",
        target_id=str(medicine_id),
        details=f"Updated {updated.brand_name}. Verification: {old_status} -> {updated.verification_status.value}",
    )
    db.add(audit)
    db.commit()
    return updated


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    admin: dict = Depends(get_current_admin),
):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return {
        "items": [
            {
                "id": log.id,
                "actor": log.actor,
                "action": log.action,
                "target_type": log.target_type,
                "target_id": log.target_id,
                "details": log.details,
                "created_at": log.created_at,
            }
            for log in logs
        ]
    }
