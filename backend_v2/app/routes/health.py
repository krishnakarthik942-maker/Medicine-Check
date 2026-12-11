"""Health check route."""

from fastapi import APIRouter

from app.config import get_db_path
from app.repositories.medicine_repo import MedicineRepository
from app.schemas.public import HealthResponse

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    count = MedicineRepository(get_db_path()).count_all()
    return HealthResponse(status="ok", database="connected", medicines_count=count, api_version="v2")
