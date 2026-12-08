from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session
from app.config import get_settings
from app.database import get_db
from app.schemas.detection import DetectionResultResponse
from app.services import ocr_service, detection_service

router = APIRouter(prefix="/api/detection", tags=["Detection"])
settings = get_settings()


@router.post("/analyze", response_model=DetectionResultResponse)
async def analyze_medicine_package(
    file: UploadFile = File(...),
    manual_text: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    content = await file.read()
    is_valid, msg = ocr_service.validate_image_bytes(
        content, file.filename or "upload.jpg", max_size_mb=settings.MAX_UPLOAD_SIZE_MB
    )
    if not is_valid:
        raise HTTPException(status_code=400, detail=msg)

    return detection_service.analyze_package(
        db=db,
        image_bytes=content,
        filename=file.filename,
        manual_text=manual_text,
    )


@router.get("/{detection_id}/result", response_model=DetectionResultResponse)
def get_result(detection_id: str):
    result = detection_service.get_detection_result(detection_id)
    if not result:
        raise HTTPException(status_code=404, detail="Detection result not found")
    return result


@router.post("/analyze-package", response_model=DetectionResultResponse)
async def analyze_multi_view_package(
    front_file: UploadFile = File(...),
    back_file: Optional[UploadFile] = File(None),
    side_file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
):
    views = {}
    for view_name, uf in [("front", front_file), ("back", back_file), ("side", side_file)]:
        if uf is None:
            continue
        content = await uf.read()
        is_valid, msg = ocr_service.validate_image_bytes(
            content, uf.filename or f"{view_name}.jpg", max_size_mb=settings.MAX_UPLOAD_SIZE_MB
        )
        if not is_valid:
            raise HTTPException(status_code=400, detail=f"{view_name} image error: {msg}")
        views[view_name] = content

    return detection_service.analyze_package_views(db=db, views=views)
