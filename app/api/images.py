from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.schemas.image import ImageAnalyzeResponse
from app.services.gemini_service import GeminiClientWrapper, GeminiServiceError, get_gemini_client
from app.services.image_service import analyze_uploaded_image

router = APIRouter(prefix="/api/images", tags=["Image Analysis"])


@router.post("/analyze", response_model=ImageAnalyzeResponse)
async def analyze_image(
    file: UploadFile = File(...),
    prompt: str = Form(default="Describe this image and its key elements."),
    gemini: GeminiClientWrapper = Depends(get_gemini_client),
):
    try:
        return await analyze_uploaded_image(file, prompt=prompt, gemini=gemini)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except GeminiServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
