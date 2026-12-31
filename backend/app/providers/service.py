"""Tek bir analiz sonucu için sağlayıcı çağrısını yürüten yardımcı katman."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import httpx

from ..config import Settings
from ..schemas import AiCommentary, AnalysisResult
from . import get_provider
from .commentary import apply_commentary
from .evidence import (
    ParsedCommentary,
    build_generation_prompt,
    extract_ai_frames,
    parse_commentary,
)
from .base import GenerationInput, ProviderError

_VIDEO_MIME_BY_SUFFIX = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
    ".mkv": "video/x-matroska",
}


def video_mime_for(path: Path) -> str:
    return _VIDEO_MIME_BY_SUFFIX.get(path.suffix.lower(), "video/mp4")


def generate_commentary(
    result: AnalysisResult,
    video_path: Path,
    *,
    provider_id: str,
    model: str,
    api_key: str,
    settings: Settings,
    client: Optional[httpx.Client] = None,
) -> AiCommentary:
    """Sağlayıcıya kanıt + kareler (+ Google'da uygunsa video) gönderir ve sonuca işler.

    Hata durumunda `ProviderError` fırlatır; sonuç değiştirilmez (hata işleme çağırana aittir).
    """
    frames = extract_ai_frames(video_path, result, settings)
    video_payload: Optional[tuple[bytes, str]] = None
    video_note: Optional[str] = None
    if provider_id == "google":
        try:
            size = video_path.stat().st_size
        except OSError:
            size = result.video.size_bytes
        limit = settings.google_video_max_bytes
        if 0 < size <= limit:
            try:
                video_payload = (video_path.read_bytes(), video_mime_for(video_path))
            except OSError:
                video_payload = None
        else:
            video_note = (
                f"Video boyutu ({size / (1024 * 1024):.1f} MB) Google satır içi video sınırını "
                f"({limit / (1024 * 1024):.0f} MB) aştığı için video yerine kareler + metin gönderildi."
            )
    system, prompt = build_generation_prompt(result, frames)
    payload = GenerationInput(
        system=system,
        prompt=prompt,
        frames=frames,
        video=video_payload,
        video_note=video_note,
    )
    provider = get_provider(provider_id, settings, client=client)
    response = provider.generate(api_key, model, payload)
    parsed: ParsedCommentary = parse_commentary(response.text, result.duration)
    return apply_commentary(
        result,
        provider=provider_id,
        model=response.model or model,
        parsed=parsed,
        input_mode=response.input_mode,
        latency_ms=response.latency_ms,
        fallback_note=response.fallback_note,
    ).ai
