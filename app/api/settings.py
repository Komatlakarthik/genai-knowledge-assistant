from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.conversation import Conversation
from app.models.document import Document
from app.schemas.common import SettingsResponse

router = APIRouter(prefix="/api/settings", tags=["Settings"])


@router.get("", response_model=SettingsResponse)
def get_application_settings(db: Session = Depends(get_db)):
    settings = get_settings()
    doc_count = db.query(Document).count()
    convo_count = db.query(Conversation).count()

    return SettingsResponse(
        app_name=settings.app_name,
        app_env=settings.app_env,
        gemini_model=settings.gemini_model,
        api_configured=settings.is_gemini_configured,
        masked_api_key=settings.masked_api_key,
        storage_backend=settings.storage_backend,
        max_upload_size_mb=settings.max_upload_size_mb,
        document_count=doc_count,
        conversation_count=convo_count,
    )
