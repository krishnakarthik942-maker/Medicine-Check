"""Assistant informational chat route."""

from typing import Any, Dict
from fastapi import APIRouter

from app.schemas.public import AssistantChatRequest

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


@router.post("/chat")
def assistant_chat(req: AssistantChatRequest) -> Dict[str, Any]:
    msg = req.message.strip()
    return {
        "reply": (
            f"I received your question: '{msg}'. "
            "Please use Medicine Search, Package Detection, or Prescription Match to check medicines safely. "
            "Always consult a licensed pharmacist or physician before changing medications."
        ),
        "language": req.language,
    }
