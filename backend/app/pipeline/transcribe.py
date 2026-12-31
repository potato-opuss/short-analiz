"""Yerel konuşma tanıma (faster-whisper) sarmalayıcısı.

Model yalnızca ilk ihtiyaçta yüklenir ve süreç içinde önbelleğe alınır.
faster-whisper kurulu değilse veya model indirilemezse analiz çökmez;
transkript "tespit edilemedi" durumuna düşer.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any, Optional

from ..config import Settings
from ..schemas import Transcript, TranscriptSegment, WordTimestamp

logger = logging.getLogger(__name__)

_model_lock = threading.Lock()
_model_cache: dict[tuple[str, str, str, Optional[str]], Any] = {}


class TranscriptionError(RuntimeError):
    pass


def _load_model(settings: Settings) -> Any:
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except Exception as exc:  # pragma: no cover - ortama bağlı
        raise ImportError(
            "faster-whisper bu ortamda kurulu değil"
        ) from exc

    key = (
        settings.whisper_model,
        settings.whisper_device,
        settings.whisper_compute_type,
        str(settings.whisper_cache_dir) if settings.whisper_cache_dir else None,
    )
    with _model_lock:
        cached = _model_cache.get(key)
        if cached is not None:
            return cached
        model = WhisperModel(
            settings.whisper_model,
            device=settings.whisper_device,
            compute_type=settings.whisper_compute_type,
            download_root=key[3],
        )
        _model_cache[key] = model
        return model


def _clean(text: str) -> str:
    return " ".join((text or "").split())


def transcribe_audio(audio_path: Path, settings: Settings) -> Transcript:
    """Ses dosyasını kelime zaman damgalarıyla birlikte yazıya döker."""
    try:
        model = _load_model(settings)
    except ImportError as exc:
        return Transcript(
            status="unavailable",
            detail=(
                "faster-whisper bu ortamda kurulu değil; konuşma metni ve kelime "
                "zamanlamaları tespit edilemedi."
            ),
        )
    except Exception as exc:  # pragma: no cover - model indirme hatası
        logger.warning("Whisper modeli yüklenemedi: %s", type(exc).__name__)
        return Transcript(
            status="error",
            detail="Konuşma tanıma modeli yüklenemedi; transkript tespit edilemedi.",
        )

    try:
        segments_iter, info = model.transcribe(
            str(audio_path),
            language=settings.whisper_language,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 300},
            beam_size=5,
        )
        words: list[WordTimestamp] = []
        segments: list[TranscriptSegment] = []
        for segment in segments_iter:
            seg_text = _clean(getattr(segment, "text", "") or "")
            seg_start = float(getattr(segment, "start", 0.0) or 0.0)
            seg_end = float(getattr(segment, "end", 0.0) or 0.0)
            if seg_text:
                segments.append(
                    TranscriptSegment(start=round(seg_start, 3), end=round(seg_end, 3), text=seg_text)
                )
            for word in getattr(segment, "words", None) or []:
                text = _clean(getattr(word, "word", "") or "")
                if not text:
                    continue
                start = float(getattr(word, "start", seg_start) or 0.0)
                end = float(getattr(word, "end", start) or 0.0)
                if end < start:
                    start, end = end, start
                probability = getattr(word, "probability", None)
                words.append(
                    WordTimestamp(
                        text=text,
                        start=round(max(0.0, start), 3),
                        end=round(max(0.0, end), 3),
                        probability=round(float(probability), 4)
                        if probability is not None
                        else None,
                    )
                )
        words.sort(key=lambda item: (item.start, item.end))
        text = " ".join(word.text for word in words).strip()
        if not text and segments:
            text = " ".join(segment.text for segment in segments).strip()
        language = getattr(info, "language", None)
        language_probability = getattr(info, "language_probability", None)
        detail = None
        if not words:
            detail = "Konuşma tespit edilmedi; videoda anlaşılır bir seslendirme bulunamadı."
        return Transcript(
            status="ok",
            language=str(language) if language else None,
            language_probability=round(float(language_probability), 4)
            if language_probability is not None
            else None,
            text=text,
            words=words,
            segments=segments,
            detail=detail,
        )
    except Exception as exc:  # pragma: no cover - çalışma zamanı hatası
        logger.warning("Whisper transkripsiyonu başarısız: %s", type(exc).__name__)
        return Transcript(
            status="error",
            detail="Konuşma yazıya dökülemedi; transkript ve konuşma hızı tespit edilemedi.",
        )
