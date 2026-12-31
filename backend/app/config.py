"""Ortam değişkenlerinden okunan çalışma ayarları."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def _env_list(name: str, default: list[str]) -> list[str]:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    version: str = "1.0.0"
    data_dir: Path = field(default_factory=lambda: BACKEND_ROOT / "data")
    max_upload_bytes: int = 250 * 1024 * 1024
    job_ttl_seconds: int = 3600
    max_workers: int = 2
    default_threshold: int = 42

    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"
    ffmpeg_timeout_seconds: int = 180

    whisper_model: str = "small"
    whisper_device: str = "auto"
    whisper_compute_type: str = "int8"
    whisper_cache_dir: Path | None = None
    whisper_language: str | None = None

    ocr_lang: str = "latin"
    ocr_sample_fps: float = 2.0
    ocr_max_frames: int = 180

    ai_timeout_seconds: float = 120.0
    ai_max_frames: int = 12
    ai_frame_max_edge: int = 768
    ai_frame_jpeg_quality: int = 80
    google_video_max_bytes: int = 13 * 1024 * 1024

    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"])

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    data_dir = Path(os.environ.get("DATA_DIR", "").strip() or (BACKEND_ROOT / "data"))
    whisper_cache = os.environ.get("WHISPER_CACHE_DIR", "").strip()
    origin_raw = os.environ.get("CORS_ORIGINS", "").strip()
    try:
        origins = _env_list("CORS_ORIGINS", ["http://localhost:3000", "http://127.0.0.1:3000"])
    except Exception:  # pragma: no cover - savunmalı
        origins = [origin_raw] if origin_raw else []
    return Settings(
        data_dir=data_dir,
        max_upload_bytes=_env_int("MAX_UPLOAD_MB", 250) * 1024 * 1024,
        job_ttl_seconds=_env_int("JOB_TTL_SECONDS", 3600),
        max_workers=max(1, _env_int("MAX_WORKERS", 2)),
        ffmpeg_bin=os.environ.get("FFMPEG_BIN", "ffmpeg"),
        ffprobe_bin=os.environ.get("FFPROBE_BIN", "ffprobe"),
        ffmpeg_timeout_seconds=_env_int("FFMPEG_TIMEOUT_SECONDS", 180),
        whisper_model=os.environ.get("WHISPER_MODEL", "small") or "small",
        whisper_device=os.environ.get("WHISPER_DEVICE", "auto") or "auto",
        whisper_compute_type=os.environ.get("WHISPER_COMPUTE_TYPE", "int8") or "int8",
        whisper_cache_dir=Path(whisper_cache) if whisper_cache else None,
        whisper_language=os.environ.get("WHISPER_LANGUAGE", "").strip() or None,
        ocr_lang=os.environ.get("OCR_LANG", "latin") or "latin",
        ocr_sample_fps=max(0.5, _env_float("OCR_SAMPLE_FPS", 2.0)),
        ocr_max_frames=max(10, _env_int("OCR_MAX_FRAMES", 180)),
        ai_timeout_seconds=_env_float("AI_TIMEOUT_SECONDS", 120.0),
        ai_max_frames=max(2, _env_int("AI_MAX_FRAMES", 12)),
        ai_frame_max_edge=max(256, _env_int("AI_FRAME_MAX_EDGE", 768)),
        ai_frame_jpeg_quality=min(95, max(40, _env_int("AI_FRAME_JPEG_QUALITY", 80))),
        google_video_max_bytes=_env_int("GOOGLE_VIDEO_MAX_MB", 13) * 1024 * 1024,
        cors_origins=origins,
    )
