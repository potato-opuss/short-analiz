"""Analiz hattı: yüklemeden rapora tüm aşamaları sırayla yürütür.

İsteğe bağlı ölçümler (faster-whisper, PaddleOCR, PySceneDetect) kurulu
değilse veya hata verirse analiz çökmez; ilgili alanlar 'tespit edilemedi'
durumuna düşer ve rapor notlarına açıklama eklenir.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any, Optional

from ..config import Settings
from ..errors import ERRORS, ShortAnalizError, get_error
from ..providers.base import ProviderError
from ..providers.commentary import apply_commentary_error, mark_commentary_skipped
from ..providers.service import generate_commentary
from ..schemas import (
    AnalysisResult,
    AudioMetrics,
    OcrResult,
    SceneMetrics,
    SubtitleMetrics,
    Transcript,
    VisualMetrics,
)
from .audio import measure_audio
from .content import build_content_metrics, build_hook_metrics
from .media import MediaToolError, extract_audio_wav, probe_video
from .ocr import run_ocr
from .scenes import build_scene_metrics, measure_scenes
from .subtitles import build_subtitle_metrics
from .synthesize import synthesize
from .transcribe import transcribe_audio
from .visual import measure_visual

logger = logging.getLogger(__name__)


def _safe_remove(path: Path) -> None:
    try:
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        elif path.exists():
            path.unlink(missing_ok=True)
    except OSError:
        pass


def _failure_from_media(exc: MediaToolError) -> ShortAnalizError:
    error = get_error("media_tool_error")
    return ShortAnalizError(
        error.error.copy(
            update={
                "message": f"Medya araçları çalıştırılamadı: {str(exc)[:240]}",
            }
        ),
        error.status_code,
    )


def _degraded_visual(detail: str) -> VisualMetrics:
    from . import visual as visual_module

    return VisualMetrics(
        status="error",
        blur_threshold=visual_module.BLUR_THRESHOLD,
        dark_threshold=visual_module.DARK_THRESHOLD,
        overexposed_threshold=visual_module.OVEREXPOSED_THRESHOLD,
        detail=detail,
    )


def _finish_finalize(record: Any, result: AnalysisResult, detail: str = "Rapor hazır") -> None:
    record.set_stage("finalize", "done", detail=detail)


def run_pipeline(record: Any, api_key: Optional[str], settings: Settings) -> None:
    """Kaydın video dosyasını işler ve sonucu kayda yazar. Hataları kayda işler."""
    src: Path = record.video_path
    workdir: Path = record.workdir
    wav_path: Optional[Path] = None

    # 1) Probe
    record.set_stage("probe", "running")
    try:
        video = probe_video(src, settings)
    except ShortAnalizError as exc:
        record.set_stage("probe", "error", detail=exc.error.message)
        record.fail(exc.error)
        return
    except MediaToolError as exc:
        err = _failure_from_media(exc)
        record.set_stage("probe", "error", detail=err.error.message)
        record.fail(err.error)
        return
    fps_text = f"{video.fps:g} fps" if video.fps else "fps bilinmiyor"
    record.set_stage(
        "probe",
        "done",
        detail=f"{video.width}×{video.height} · {video.duration:.1f} sn · {fps_text}",
    )

    result = AnalysisResult(
        id=record.id,
        demo=False,
        created_at=record.created_at,
        duration=video.duration,
        threshold=record.threshold,
        video=video,
        notes=[],
    )

    # 2) Ses parçası ayırma
    if video.has_audio:
        record.set_stage("audio_extract", "running")
        candidate = workdir / "audio.wav"
        try:
            extract_audio_wav(src, candidate, settings)
            wav_path = candidate
            record.set_stage("audio_extract", "done", detail="16 kHz mono WAV hazırlandı")
        except MediaToolError as exc:
            logger.warning("Ses parçası ayrılamadı: %s", type(exc).__name__)
            record.set_stage(
                "audio_extract",
                "warning",
                detail="Ses parçası ayrılamadı; konuşma tanıma ve ses ölçümleri kısıtlı.",
            )
    else:
        record.set_stage("audio_extract", "skipped", detail="Videoda ses akışı yok")

    # 3) Konuşma tanıma (yerel faster-whisper)
    transcript: Transcript
    if wav_path is not None:
        record.set_stage("transcribe", "running")
        try:
            transcript = transcribe_audio(wav_path, settings)
        except Exception as exc:  # pragma: no cover - savunmalı
            logger.warning("Transkripsiyon beklenmeyen hata: %s", type(exc).__name__)
            transcript = Transcript(
                status="error",
                detail="Konuşma yazıya dökülemedi; transkript tespit edilemedi.",
            )
        if transcript.status == "ok":
            if transcript.words:
                detail = (
                    f"{transcript.language or 'dil belirsiz'} · {len(transcript.words)} kelime"
                )
            else:
                detail = "Konuşma tespit edilmedi"
            record.set_stage("transcribe", "done", detail=detail)
        else:
            record.set_stage(
                "transcribe",
                "warning",
                detail=transcript.detail or "Konuşma metni çıkarılamadı; tespit edilemedi.",
            )
    else:
        transcript = Transcript(
            status="unavailable",
            detail="Ses akışı olmadığı için konuşma metni ve kelime zamanlamaları tespit edilemedi.",
        )
        record.set_stage("transcribe", "skipped", detail="Ses akışı yok")
    result.transcript = transcript

    # 4) Ekran yazıları / altyazılar (PaddleOCR)
    record.set_stage("ocr", "running")
    transcript_words = (
        [word.text for word in transcript.words] if transcript.status == "ok" and transcript.words else []
    )
    try:
        ocr = run_ocr(
            src,
            video,
            workdir,
            settings,
            transcript_words=transcript_words or None,
        )
    except Exception as exc:  # pragma: no cover - savunmalı
        logger.warning("OCR beklenmeyen hata: %s", type(exc).__name__)
        ocr = OcrResult(
            status="error",
            sample_fps=settings.ocr_sample_fps,
            detail="Ekran yazıları okunamadı; altyazı ölçümleri tespit edilemedi.",
        )
    result.ocr = ocr
    if ocr.status == "ok":
        ocr_detail = f"{ocr.frames_analyzed} kare okundu · {len(ocr.lines)} metin satırı"
        if ocr.detail and "okunamadı" in ocr.detail:
            ocr_detail += f" · {ocr.detail}"
        record.set_stage("ocr", "done", detail=ocr_detail[:220])
    elif ocr.status == "unavailable":
        record.set_stage(
            "ocr",
            "warning",
            detail="PaddleOCR kurulu değil; ekran yazıları ve altyazı ölçümleri tespit edilemedi.",
        )
    else:
        record.set_stage(
            "ocr",
            "warning",
            detail=(ocr.detail or "Ekran yazıları okunamadı.")[:160],
        )

    # 5) Ses ölçümleri
    audio: AudioMetrics
    if not video.has_audio:
        audio = AudioMetrics(
            status="unavailable",
            detail="Videoda ses akışı yok; ses yüksekliği, sessizlik ve konuşma hızı tespit edilemedi.",
        )
        record.set_stage("audio_metrics", "skipped", detail="Ses akışı yok")
    else:
        record.set_stage("audio_metrics", "running")
        try:
            audio = measure_audio(
                src,
                has_audio=video.has_audio,
                duration=video.duration,
                transcript=transcript,
                settings=settings,
            )
        except Exception as exc:  # pragma: no cover - savunmalı
            logger.warning("Ses ölçümü beklenmeyen hata: %s", type(exc).__name__)
            audio = AudioMetrics(
                status="error",
                detail="Ses ölçümleri hesaplanamadı; tespit edilemedi.",
            )
        if audio.status == "ok":
            bits: list[str] = []
            if audio.integrated_lufs is not None:
                bits.append(f"{audio.integrated_lufs:.1f} LUFS")
            if audio.speech_rate_wpm is not None:
                bits.append(f"{audio.speech_rate_wpm:.0f} kelime/dk")
            if audio.silence_total_seconds is not None:
                bits.append(f"{audio.silence_total_seconds:.1f} sn sessizlik")
            record.set_stage("audio_metrics", "done", detail=" · ".join(bits) or "Ses ölçüldü")
        else:
            record.set_stage(
                "audio_metrics",
                "warning",
                detail=(audio.detail or "Ses ölçümleri tespit edilemedi.")[:160],
            )
    result.audio = audio

    # 6) Altyazı ölçümleri
    record.set_stage("subtitle_metrics", "running")
    try:
        subtitles = build_subtitle_metrics(ocr, transcript)
    except Exception as exc:  # pragma: no cover - savunmalı
        logger.warning("Altyazı ölçümü beklenmeyen hata: %s", type(exc).__name__)
        subtitles = SubtitleMetrics(
            status="error",
            detail="Altyazı ölçümleri hesaplanamadı; tespit edilemedi.",
        )
    result.subtitles = subtitles
    if subtitles.status == "ok":
        if subtitles.caption_count > 0:
            detail = (
                f"{subtitles.caption_count} altyazı satırı · en yüksek "
                f"{subtitles.max_cps:.1f} karakter/sn"
            )
        else:
            detail = "Altyazı satırı bulunamadı"
        record.set_stage("subtitle_metrics", "done", detail=detail)
    else:
        record.set_stage(
            "subtitle_metrics",
            "warning",
            detail=(subtitles.detail or "Altyazı ölçümleri tespit edilemedi.")[:160],
        )

    # 7) Görüntü + sahne kesmeleri
    record.set_stage("scene", "running", detail="Görüntü kareleri ve sahne kesmeleri ölçülüyor")
    visual: VisualMetrics
    static_segments: list[Any] = []
    motion_series: list[tuple[float, float]] = []
    try:
        visual, static_segments, motion_series = measure_visual(src, video, settings)
    except Exception as exc:  # pragma: no cover - savunmalı
        logger.warning("Görüntü ölçümü beklenmeyen hata: %s", type(exc).__name__)
        visual = _degraded_visual("Görüntü kareleri çözülemedi; görüntü ölçümleri tespit edilemedi.")
    scenes: SceneMetrics
    try:
        scenes = measure_scenes(src, video, static_segments, motion_series, settings)
    except Exception as exc:  # pragma: no cover - savunmalı
        logger.warning("Sahne ölçümü beklenmeyen hata: %s", type(exc).__name__)
        scenes = build_scene_metrics(
            [],
            video.duration,
            static_segments,
            status="unavailable",
            detail="Sahne kesmeleri hesaplanamadı; tespit edilemedi.",
        )
    result.visual = visual
    result.scenes = scenes
    if visual.status == "ok" or scenes.status == "ok":
        parts = []
        if visual.status == "ok":
            parts.append(f"{visual.sampled_frames} kare ölçüldü")
        if scenes.status == "ok":
            parts.append(f"{scenes.cut_count} sahne kesmesi")
        record.set_stage("scene", "done", detail=" · ".join(parts))
    else:
        record.set_stage(
            "scene",
            "warning",
            detail=(scenes.detail or visual.detail or "Görüntü ve sahne ölçümleri tespit edilemedi.")[:160],
        )

    # 8) Kanca, içerik, ilgi eğrisi, sorunlar, puan
    record.set_stage("synthesize", "running")
    try:
        result.hook = build_hook_metrics(
            transcript, ocr, scenes, visual, audio, duration=video.duration
        )
        result.content = build_content_metrics(transcript, ocr, audio, duration=video.duration)
        synthesize(result, record.threshold)
        score_text = (
            f"puan {result.score.value}/100" if result.score.value is not None else "puan ölçülemedi"
        )
        record.set_stage(
            "synthesize",
            "done",
            detail=f"{len(result.issues)} sorun · {score_text}",
        )
    except Exception as exc:  # pragma: no cover - savunmalı
        logger.warning("Sentez beklenmeyen hata: %s", type(exc).__name__)
        record.set_stage(
            "synthesize",
            "warning",
            detail="İlgi eğrisi ve sorun listesi hesaplanamadı.",
        )

    # 9) Yapay zekâ yorumu (isteğe bağlı)
    provider_id = record.provider
    model = record.model
    if api_key and provider_id and model:
        record.set_stage("ai", "running")
        try:
            commentary = generate_commentary(
                result,
                src,
                provider_id=provider_id,
                model=model,
                api_key=api_key,
                settings=settings,
            )
            record.set_stage(
                "ai",
                "done",
                detail=f"{provider_id} · {model} · {commentary.input_mode or 'metin'}",
            )
        except ProviderError as exc:
            error = ERRORS.get(exc.code, ERRORS["ai_provider_error"])[1]
            apply_commentary_error(
                result,
                provider=provider_id,
                model=model,
                error_code=exc.code,
                detail=error.message,
            )
            record.set_stage("ai", "warning", detail=error.title)
        except Exception as exc:  # pragma: no cover - savunmalı
            logger.warning("AI yorumu beklenmeyen hata: %s", type(exc).__name__)
            error = ERRORS["ai_provider_error"][1]
            apply_commentary_error(
                result,
                provider=provider_id,
                model=model,
                error_code="ai_provider_error",
                detail=error.message,
            )
            record.set_stage("ai", "warning", detail="Yapay zekâ yorumu oluşturulamadı.")
    else:
        if not api_key:
            detail = "Yapay zekâ anahtarı verilmedi; yalnızca ölçüm tabanlı rapor hazırlandı."
        else:
            detail = "Sağlayıcı veya model seçilmedi; yalnızca ölçüm tabanlı rapor hazırlandı."
        mark_commentary_skipped(result, provider=provider_id, model=model, detail=detail)
        record.set_stage("ai", "skipped", detail=detail)

    # 10) Temizlik ve sonuç
    record.set_stage("finalize", "running")
    _safe_remove(workdir / "ocr_frames")
    _safe_remove(workdir / "ai_frames")
    if wav_path is not None:
        _safe_remove(wav_path)
    _finish_finalize(record, result, detail="Rapor hazır")
    record.finish(result)


def run_commentary(
    record: Any,
    *,
    provider_id: str,
    model: str,
    api_key: str,
    settings: Settings,
) -> None:
    """Tamamlanmış bir analize AI yorumunu ekler veya yeniler.

    `record.result` üzerinde çalışan kopya güncellenir; başarı/başarısızlık
    sonucu kilit altında kayda yazılır. Sağlayıcı hatası `ProviderError`
    olarak fırlatılır (çağıran HTTP hatasına çevirir).
    """
    base = record.result
    if base is None:
        raise get_error("job_not_ready")
    working = base.copy(deep=True)
    src: Path = record.video_path
    try:
        generate_commentary(
            working,
            src,
            provider_id=provider_id,
            model=model,
            api_key=api_key,
            settings=settings,
        )
    except ProviderError as exc:
        error = ERRORS.get(exc.code, ERRORS["ai_provider_error"])[1]
        apply_commentary_error(
            working,
            provider=provider_id,
            model=model,
            error_code=exc.code,
            detail=error.message,
        )
        record.set_result(working)
        raise
    except Exception as exc:  # pragma: no cover - savunmalı
        logger.warning("AI yorumu beklenmeyen hata: %s", type(exc).__name__)
        error = ERRORS["ai_provider_error"][1]
        apply_commentary_error(
            working,
            provider=provider_id,
            model=model,
            error_code="ai_provider_error",
            detail=error.message,
        )
        record.set_result(working)
        raise ProviderError("ai_provider_error") from exc
    finally:
        _safe_remove(record.workdir / "ai_frames")
    record.set_result(working)
    record.update_ai_stage(
        "done", f"{provider_id} · {model} · {working.ai.input_mode or 'metin'}"
    )
