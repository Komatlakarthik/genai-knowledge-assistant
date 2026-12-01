from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import chat, documents, history, images, settings as settings_api, summarize
from app.core.config import BASE_DIR, get_settings
from app.core.database import get_db, init_db
from app.schemas.common import HealthResponse

FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    get_settings().resolved_upload_dir
    yield


def create_app() -> FastAPI:
    cfg = get_settings()

    application = FastAPI(
        title=cfg.app_name,
        version="1.0.0",
        description="Document-grounded RAG, summarization, and multimodal image analysis powered by FastAPI and Gemini.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @application.exception_handler(Exception)
    async def safe_unhandled_exception(_request: Request, _exc: Exception):
        return JSONResponse(
            status_code=500,
            content={"detail": "An internal server error occurred. Please check server logs."},
        )

    # Serve only static frontend assets; uploaded files remain private in data/uploads
    if FRONTEND_DIR.is_dir():
        application.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    application.include_router(documents.router)
    application.include_router(chat.router)
    application.include_router(summarize.router)
    application.include_router(images.router)
    application.include_router(history.router)
    application.include_router(settings_api.router)

    @application.get("/", include_in_schema=False)
    def serve_frontend():
        index_path = FRONTEND_DIR / "index.html"
        if not index_path.is_file():
            return JSONResponse(
                status_code=404,
                content={"detail": "Frontend entry file not found."},
            )
        return FileResponse(str(index_path))

    @application.get("/health", response_model=HealthResponse, tags=["Health"])
    def health_check(db: Session = Depends(get_db)):
        current_cfg = get_settings()
        db_status = "ok"
        try:
            db.execute(text("SELECT 1"))
        except Exception:
            db_status = "error"

        return HealthResponse(
            status="ok" if db_status == "ok" else "degraded",
            database=db_status,
            gemini_configured=current_cfg.is_gemini_configured,
            model=current_cfg.gemini_model,
            app_name=current_cfg.app_name,
        )

    return application


app = create_app()
