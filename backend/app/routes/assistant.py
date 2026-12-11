from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.database import get_db
from app.services import assistant_service

router = APIRouter(prefix="/api/assistant", tags=["Assistant"])


class AssistantChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    language: str = Field("en", pattern="^(en|hi|kn|te)$")


@router.get("/languages")
def get_supported_languages():
    return {"languages": assistant_service.SUPPORTED_LANGUAGES}


@router.post("/chat")
def chat_with_assistant(payload: AssistantChatRequest, db: Session = Depends(get_db)):
    return assistant_service.generate_assistant_reply(
        db=db, message=payload.message, language=payload.language
    )
