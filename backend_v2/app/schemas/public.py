"""Pydantic schemas for public Medicine-Check endpoints (frontend-compatible contracts)."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    database: str
    medicines_count: int
    api_version: str = "v2"


class CatalogueSearchResponse(BaseModel):
    items: List[Dict[str, Any]]
    total: int
    limit: int
    offset: int = 0
    spelling_suggestion: Optional[str] = None


class AssistantChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    language: str = "en"


class CompareAllRequest(BaseModel):
    prescribed_medicines: List[Dict[str, Any]] = []
    packages: List[Dict[str, Any]] = []
    prescription_text: str = ""
    prescription_confidence: float = 0.0
