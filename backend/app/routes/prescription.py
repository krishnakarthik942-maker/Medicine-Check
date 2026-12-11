from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session
from app.config import get_settings
from app.database import get_db
from app.models.audit import AuditLog
from app.schemas.prescription import (
    PrescriptionExtracted,
    PrescriptionConfirmRequest,
    PackageExtracted,
    PrescriptionCompareRequest,
    PrescriptionCompareResponse,
    AutoVerifyResponse,
)
from app.services import ocr_service, prescription_service

router = APIRouter(prefix="/api/prescription", tags=["Prescription Match"])
settings = get_settings()


@router.post("/ocr", response_model=PrescriptionExtracted)
async def extract_prescription_ocr(
    file: UploadFile = File(...),
    manual_text: Optional[str] = Form(None),
):
    content = await file.read()
    is_valid, msg = prescription_service.validate_prescription_file(
        content, file.filename or "prescription.jpg", max_size_mb=settings.MAX_UPLOAD_SIZE_MB
    )
    if not is_valid:
        raise HTTPException(status_code=400, detail=msg)

    raw_text = ""
    ocr_available = True
    filename = (file.filename or "").lower()
    if filename.endswith(".pdf"):
        try:
            raw_text, _, ocr_available = prescription_service.extract_text_from_pdf(content)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    else:
        preprocessed = ocr_service.preprocess_image_for_ocr(content)
        raw_text, ocr_available = ocr_service.run_ocr(preprocessed)

    if manual_text and manual_text.strip():
        raw_text = f"{raw_text}\n{manual_text.strip()}".strip()

    return prescription_service.extract_prescription_from_text(raw_text, ocr_available=ocr_available)


@router.post("/confirm", response_model=PrescriptionConfirmRequest)
def confirm_prescription(payload: PrescriptionConfirmRequest):
    if not payload.confirmed:
        raise HTTPException(status_code=400, detail="Prescription must be confirmed before comparison.")
    return payload


@router.post("/package-ocr", response_model=PackageExtracted)
async def extract_package_ocr(
    file: UploadFile = File(...),
    manual_text: Optional[str] = Form(None),
):
    content = await file.read()
    is_valid, msg = ocr_service.validate_image_bytes(
        content, file.filename or "package.jpg", max_size_mb=settings.MAX_UPLOAD_SIZE_MB
    )
    if not is_valid:
        raise HTTPException(status_code=400, detail=msg)

    preprocessed = ocr_service.preprocess_image_for_ocr(content)
    raw_text, ocr_available = ocr_service.run_ocr(preprocessed)

    if manual_text and manual_text.strip():
        raw_text = f"{raw_text}\n{manual_text.strip()}".strip()

    return prescription_service.extract_package_from_text(raw_text, ocr_available=ocr_available)


@router.post("/compare", response_model=PrescriptionCompareResponse)
def compare_prescription_package(
    payload: PrescriptionCompareRequest,
    db: Session = Depends(get_db),
):
    result = prescription_service.compare_prescription_and_package(
        prescription=payload.prescription,
        package=payload.package,
        patient_profile=payload.patient_profile,
    )
    # Log comparison outcome without patient PII or raw prescription text
    audit = AuditLog(
        actor="user",
        action="PRESCRIPTION_COMPARE",
        target_type="PrescriptionComparison",
        target_id=None,
        details=f"Result: {result.result}, Matched: {len(result.matched_fields)}, Mismatched: {len(result.mismatched_fields)}, Unknown: {len(result.unknown_fields)}",
    )
    db.add(audit)
    db.commit()
    return result


@router.post("/verify-photos", response_model=AutoVerifyResponse)
async def verify_medicine_photos(
    prescription_file: UploadFile = File(...),
    package_front_file: UploadFile = File(...),
    package_back_file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    rx_bytes = await prescription_file.read()
    ok_rx, msg_rx = prescription_service.validate_prescription_file(
        rx_bytes, prescription_file.filename or "rx.jpg", max_size_mb=settings.MAX_UPLOAD_SIZE_MB
    )
    if not ok_rx:
        raise HTTPException(status_code=400, detail=f"Prescription file error: {msg_rx}")

    front_bytes = await package_front_file.read()
    ok_f, msg_f = ocr_service.validate_image_bytes(
        front_bytes, package_front_file.filename or "front.jpg", max_size_mb=settings.MAX_UPLOAD_SIZE_MB
    )
    if not ok_f:
        raise HTTPException(status_code=400, detail=f"Package front error: {msg_f}")

    back_bytes = await package_back_file.read()
    ok_b, msg_b = ocr_service.validate_image_bytes(
        back_bytes, package_back_file.filename or "back.jpg", max_size_mb=settings.MAX_UPLOAD_SIZE_MB
    )
    if not ok_b:
        raise HTTPException(status_code=400, detail=f"Package back error: {msg_b}")

    rx_text = ""
    rx_ocr_ok = True
    if (prescription_file.filename or "").lower().endswith(".pdf"):
        try:
            rx_text, _, rx_ocr_ok = prescription_service.extract_text_from_pdf(rx_bytes)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Prescription PDF error: {exc}")
    else:
        rx_text, rx_ocr_ok = ocr_service.run_ocr(ocr_service.preprocess_image_for_ocr(rx_bytes))

    front_text, front_ok = ocr_service.run_ocr_multi_psm(front_bytes)
    back_text, back_ok = ocr_service.run_ocr_multi_psm(back_bytes)

    result = prescription_service.verify_prescription_and_package_photos(
        rx_raw_text=rx_text,
        pkg_front_text=front_text,
        pkg_back_text=back_text,
        rx_ocr_available=rx_ocr_ok,
        pkg_ocr_available=(front_ok or back_ok),
    )
    if settings.DEBUG:
        result.debug_diagnostics = {
            "rx_raw_text": rx_text,
            "pkg_front_text": front_text,
            "pkg_back_text": back_text,
        }

    audit = AuditLog(
        actor="user",
        action="PRESCRIPTION_VERIFY_PHOTOS",
        target_type="PrescriptionVerification",
        target_id=None,
        details=f"Outcome: {result.outcome}",
    )
    db.add(audit)
    db.commit()
    return result
