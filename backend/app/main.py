"""FastAPI uygulaması: sağlayıcı listeleri, video analizi ve AI yorumu uç noktaları."""

from __future__ import annotations

import importlib.util
import logging
import os
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, Header, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import Settings, get_settings
from .errors import ShortAnalizError, api_error, get_error
from .jobs import JobStore
from .pipeline.orchestrator import run_commentary
from .providers import (
    PROVIDER_INFOS,
    ProviderError,
    get_provider,
    is_valid_provider,
)
from .schemas import (
    AnalysisJob,
    CommentaryRequest,
    HealthResponse,
    ModelsResponse,
)

logger = logging.getLogger(__name__)

ALLOWED_VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
UPLOAD_OVERHEAD_BYTES = 2 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def _has_binary(settings: Settings, name: str) -> bool:
    if os.sep in name:
        return Path(name).exists()
    return shutil.which(name) is not None


def detect_pipeline_features(settings: Settings) -> dict[str, bool]:
    return {
        "ffmpeg": _has_binary(settings, settings.ffmpeg_bin),
        "ffprobe": _has_binary(settings, settings.ffprobe_bin),
        "numpy": _has_module("numpy"),
        "faster_whisper": _has_module("faster_whisper"),
        "paddleocr": _has_module("paddleocr"),
        "scenedetect": _has_module("scenedetect"),
        "opencv": _has_module("cv2"),
    }


def _error_response(error, status_code: int) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": error.dict()})


def create_app(settings: Optional[Settings] = None, store: Optional[JobStore] = None) -> FastAPI:
    cfg = settings or get_settings()
    owns_store = store is None
    job_store = store or JobStore(cfg)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        if owns_store:
            job_store.shutdown()

    app = FastAPI(
        title="Short Analiz API",
        description="Kısa dikey video ölçüm ve yapay zekâ yorumlama servisi.",
        version=cfg.version,
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.store = job_store

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins or [],
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["content-type", "accept", "x-provider-key"],
    )

    # ---------- hata işleyicileri ----------

    @app.exception_handler(ShortAnalizError)
    async def short_analiz_handler(_request: Request, exc: ShortAnalizError):
        return _error_response(exc.error, exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_request: Request, _exc: RequestValidationError):
        err = get_error("validation_error")
        return _error_response(err.error, err.status_code)

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(_request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404:
            error = api_error(
                "not_found",
                "Bulunamadı",
                "İstenen adres veya kayıt bulunamadı.",
                "Adresi kontrol et.",
            )
            return _error_response(error, 404)
        if exc.status_code == 405:
            error = api_error(
                "method_not_allowed",
                "Yöntem desteklenmiyor",
                "Bu adres bu HTTP yöntemini kabul etmiyor.",
                None,
            )
            return _error_response(error, 405)
        error = api_error(
            f"http_{exc.status_code}",
            "İstek tamamlanamadı",
            "İstek işlenemedi.",
            None,
        )
        return _error_response(error, exc.status_code)

    @app.exception_handler(Exception)
    async def unhandled_handler(_request: Request, exc: Exception):
        # Hata mesajı loglanmaz; sağlayıcı istek gövdesi/anahtar sızmasın diye yalnızca tür yazılır.
        logger.error("Beklenmeyen sunucu hatası: %s", type(exc).__name__)
        err = get_error("internal_error")
        return _error_response(err.error, err.status_code)

    # ---------- yükleme boyutu koruması ----------

    @app.middleware("http")
    async def limit_content_length(request: Request, call_next):
        path = request.url.path.rstrip("/") or "/"
        if request.method == "POST" and path == "/api/analyses":
            raw = request.headers.get("content-length")
            if raw:
                try:
                    declared = int(raw)
                except ValueError:
                    declared = 0
                if declared > cfg.max_upload_bytes + UPLOAD_OVERHEAD_BYTES:
                    err = get_error("file_too_large")
                    return _error_response(err.error, err.status_code)
        return await call_next(request)

    # ---------- sağlık ve sağlayıcılar ----------

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            version=cfg.version,
            pipeline_features=detect_pipeline_features(cfg),
        )

    @app.get("/api/providers")
    def providers():
        return {"providers": [info.dict() for info in PROVIDER_INFOS]}

    @app.get("/api/providers/{provider}/models", response_model=ModelsResponse)
    def provider_models(
        provider: str,
        x_provider_key: Optional[str] = Header(default=None, alias="X-Provider-Key"),
    ) -> ModelsResponse:
        if not is_valid_provider(provider):
            raise get_error("provider_unknown")
        key = (x_provider_key or "").strip()
        if not key:
            raise get_error("provider_key_missing")
        client = get_provider(provider, cfg)
        try:
            models = client.list_models(key)
        except ProviderError as exc:
            raise get_error(exc.code) from exc
        except Exception as exc:
            logger.warning("Model listesi alınamadı (%s): %s", provider, type(exc).__name__)
            raise get_error("ai_provider_error") from exc
        return ModelsResponse(provider=provider, models=models)  # type: ignore[arg-type]

    # ---------- analiz oluşturma / sorgulama ----------

    @app.post("/api/analyses", response_model=AnalysisJob, status_code=202)
    async def create_analysis(
        video: Optional[UploadFile] = File(default=None),
        provider: Optional[str] = Form(default=None),
        model: Optional[str] = Form(default=None),
        threshold: Optional[int] = Form(default=None),
        x_provider_key: Optional[str] = Header(default=None, alias="X-Provider-Key"),
    ) -> AnalysisJob:
        if video is None:
            raise get_error("file_missing")
        filename = video.filename or ""
        suffix = Path(filename).suffix.lower()
        if suffix not in ALLOWED_VIDEO_SUFFIXES:
            await video.close()
            raise get_error("file_type_unsupported")

        provider_value = (provider or "").strip() or None
        if provider_value is not None and not is_valid_provider(provider_value):
            await video.close()
            raise get_error("provider_unknown")
        model_value = (model or "").strip() or None
        api_key = (x_provider_key or "").strip() or None
        if threshold is None:
            threshold_value = cfg.default_threshold
        else:
            threshold_value = max(30, min(60, int(threshold)))

        job_id, workdir = job_store.new_job_dir()
        dst = workdir / f"video{suffix}"
        total = 0
        try:
            with dst.open("wb") as handle:
                while True:
                    chunk = await video.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > cfg.max_upload_bytes:
                        raise get_error("file_too_large")
                    handle.write(chunk)
        except ShortAnalizError:
            shutil.rmtree(workdir, ignore_errors=True)
            raise
        except OSError as exc:
            shutil.rmtree(workdir, ignore_errors=True)
            logger.warning("Yükleme dosyası yazılamadı: %s", type(exc).__name__)
            raise get_error("internal_error") from exc
        finally:
            try:
                await video.close()
            except Exception:
                pass
        if total == 0:
            shutil.rmtree(workdir, ignore_errors=True)
            raise get_error("file_empty")

        record = job_store.register(
            job_id=job_id,
            workdir=workdir,
            video_path=dst,
            provider=provider_value,
            model=model_value,
            threshold=threshold_value,
        )
        # Anahtar yalnızca işçi işlevine argüman olarak geçirilir; kayıtta saklanmaz.
        job_store.submit(record, api_key)
        return record.snapshot()

    @app.get("/api/analyses/{job_id}", response_model=AnalysisJob)
    def get_analysis(job_id: str) -> AnalysisJob:
        try:
            return job_store.snapshot(job_id)
        except ShortAnalizError:
            raise

    @app.post("/api/analyses/{job_id}/commentary", response_model=AnalysisJob)
    def add_commentary(
        job_id: str,
        request: CommentaryRequest,
        x_provider_key: Optional[str] = Header(default=None, alias="X-Provider-Key"),
    ) -> AnalysisJob:
        key = (x_provider_key or "").strip()
        if not key:
            raise get_error("provider_key_missing")
        model_name = (request.model or "").strip()
        if not model_name:
            raise get_error("model_required")
        record = job_store.get(job_id)
        with record.ai_lock:
            snap = record.snapshot()
            if snap.status != "done" or snap.result is None or record.result is None:
                raise get_error("job_not_ready")
            try:
                run_commentary(
                    record,
                    provider_id=request.provider,
                    model=model_name,
                    api_key=key,
                    settings=cfg,
                )
            except ProviderError as exc:
                raise get_error(exc.code) from exc
                # Not: run_commentary hata sonucunu zaten kayda yazdı.
            return record.snapshot()

    return app


app = create_app()
