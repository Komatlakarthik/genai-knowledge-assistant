from __future__ import annotations

from io import BytesIO

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError

from app.core.config import get_settings
from app.schemas.image import ImageAnalyzeResponse
from app.services.gemini_service import GeminiClientWrapper, get_gemini_client
from app.services.storage_service import sanitize_filename

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}
FORMAT_TO_MIME = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
}


async def analyze_uploaded_image(
    upload_file: UploadFile,
    prompt: str,
    gemini: GeminiClientWrapper | None = None,
) -> ImageAnalyzeResponse:
    """Validate an uploaded JPG/JPEG/PNG image and analyze it with Gemini."""
    settings = get_settings()
    safe_name = sanitize_filename(upload_file.filename or "image.png")
    lower_name = safe_name.lower()

    if not any(lower_name.endswith(ext) for ext in ALLOWED_IMAGE_EXTENSIONS):
        raise ValueError("Unsupported image format. Allowed formats: JPG, JPEG, PNG.")

    image_bytes = await upload_file.read()
    if not image_bytes:
        raise ValueError("The uploaded image file is empty.")

    if len(image_bytes) > settings.max_upload_bytes:
        raise ValueError(
            f"Image exceeds the maximum allowed size of {settings.max_upload_size_mb} MB."
        )

    try:
        with Image.open(BytesIO(image_bytes)) as img:
            img.verify()
        with Image.open(BytesIO(image_bytes)) as img_meta:
            fmt = (img_meta.format or "").upper()
            width, height = img_meta.size
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Invalid or corrupted image file. Please upload a valid JPG or PNG.") from exc

    canonical_mime = FORMAT_TO_MIME.get(fmt)
    if not canonical_mime:
        raise ValueError(f"Unsupported decoded image format '{fmt}'. Only JPEG and PNG are supported.")

    clean_prompt = (prompt or "").strip() or "Describe this image and its key elements."
    client = gemini or get_gemini_client()
    analysis = client.analyze_image(image_bytes=image_bytes, mime_type=canonical_mime, prompt=clean_prompt)

    return ImageAnalyzeResponse(
        filename=safe_name,
        mime_type=canonical_mime,
        width=width,
        height=height,
        prompt=clean_prompt,
        analysis=analysis,
    )
