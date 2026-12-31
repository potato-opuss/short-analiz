"""Test yardımcıları: küçük, elle kurulmuş analiz sonuçları ve geçici ayarlar."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.config import Settings
from app.schemas import (
    AnalysisResult,
    AudioMetrics,
    ContentMetrics,
    EndingMetrics,
    HookMetrics,
    OcrLine,
    OcrResult,
    SceneMetrics,
    Transcript,
    VideoMeta,
    VisualMetrics,
    WordTimestamp,
)

VALID_AI_JSON = {
    "summary": "Kanca güçlü ancak orta bölümde tempo düşüyor. Ses dengesi iyileştirilmeli.",
    "strengths": ["İlk saniyede konuşma başlıyor", "Kısa ve net cümleler"],
    "caveats": ["Altyazı gecikmesi ölçülemedi", "İlgi puanı tahmindir"],
    "issues": [
        {
            "title": "Çözüm geç geliyor",
            "start": 4,
            "end": 6.5,
            "severity": "high",
            "what": "İzleyici sonucu 6. saniyeden sonra görüyor.",
            "why": "Merak ilk 3 saniyede karşılık bulmazsa kaydırma artar.",
            "how_to_fix": "Sonucu 4. saniyeye öne al ve ilk karede ipucu göster.",
        }
    ],
    "priority_fixes": [
        {
            "title": "Orta bölümü sıkıştır",
            "detail": "4-6. saniyeler arasındaki tekrarı çıkar.",
            "issue_ids": ["ai-1"],
            "start": 4,
            "end": 6.5,
        },
        {
            "title": "Ses seviyesini yükselt",
            "detail": "Konuşma kanalını -14 LUFS'a normalize et.",
            "issue_ids": ["audio-1"],
            "start": 0,
            "end": 12,
        },
    ],
}


def ai_json(payload: dict | None = None) -> str:
    return json.dumps(payload if payload is not None else VALID_AI_JSON, ensure_ascii=False)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data", job_ttl_seconds=3600)


def make_video(duration: float = 12.0) -> VideoMeta:
    return VideoMeta(
        duration=duration,
        width=1080,
        height=1920,
        fps=30.0,
        aspect_ratio=0.5625,
        is_vertical=True,
        has_audio=True,
        video_codec="h264",
        audio_codec="aac",
        size_bytes=2_500_000,
        bitrate_kbps=1200.0,
    )


def make_transcript(text: str = "Bugün sizin için çok hızlı bir tarif hazırladım ve sonunda kaydetmeyi unutmayın") -> Transcript:
    tokens = text.split()
    step = 12.0 / max(1, len(tokens))
    words = [
        WordTimestamp(text=token, start=round(i * step, 3), end=round(i * step + 0.35, 3))
        for i, token in enumerate(tokens)
    ]
    return Transcript(
        status="ok",
        language="tr",
        language_probability=0.98,
        text=text,
        words=words,
        segments=[],
    )


def make_ocr_line(
    line_id: str = "ocr-1",
    kind: str = "caption",
    text: str = "Bugün çok hızlı bir tarif hazırladım",
    start: float = 0.0,
    end: float = 2.0,
    flags: list[str] | None = None,
    cps: float | None = None,
) -> OcrLine:
    chars = len(text)
    duration = max(0.01, end - start)
    computed_cps = cps if cps is not None else round(chars / duration, 2)
    return OcrLine(
        id=line_id,
        kind=kind,  # type: ignore[arg-type]
        text=text,
        start=start,
        end=end,
        duration=round(duration, 2),
        chars=chars,
        cps=computed_cps,
        confidence=0.92,
        box=None,
        flags=list(flags or []),
    )


def make_result(
    *,
    duration: float = 12.0,
    transcript: Transcript | None = None,
    ocr: OcrResult | None = None,
    audio: AudioMetrics | None = None,
    scenes: SceneMetrics | None = None,
    visual: VisualMetrics | None = None,
    hook: HookMetrics | None = None,
    content: ContentMetrics | None = None,
) -> AnalysisResult:
    return AnalysisResult(
        id="test-job",
        demo=False,
        created_at="2026-01-01T00:00:00+00:00",
        duration=duration,
        threshold=42,
        video=make_video(duration),
        transcript=transcript or make_transcript(),
        ocr=ocr or OcrResult(status="unavailable", sample_fps=2.0, detail="OCR yok"),
        audio=audio
        or AudioMetrics(
            status="ok",
            integrated_lufs=-14.5,
            true_peak_db=-1.8,
            loudness_range_lu=5.0,
            mean_volume_db=-18.0,
            max_volume_db=-2.0,
            speech_rate_wpm=150.0,
            pace_including_pauses_wpm=140.0,
            word_count=12,
            active_speech_seconds=10.0,
            total_speech_span_seconds=11.0,
            silence_segments=[],
            silence_total_seconds=0.0,
            longest_silence_seconds=0.0,
            fillers=[],
            filler_count=0,
            filler_ratio=0.0,
        ),
        scenes=scenes
        or SceneMetrics(
            status="ok",
            cuts=[3.0, 6.0, 9.0],
            cut_count=3,
            cuts_per_second=0.25,
            avg_scene_duration=3.0,
            longest_scene_seconds=3.0,
            static_segments=[],
            longest_static_seconds=0.0,
        ),
        visual=visual
        or VisualMetrics(
            status="ok",
            sampled_frames=48,
            brightness_avg=0.45,
            sharpness_avg=800.0,
            blur_threshold=40.0,
            dark_threshold=0.12,
            overexposed_threshold=0.88,
        ),
        hook=hook
        or HookMetrics(
            status="ok",
            score=70,
            speech_onset=0.0,
            first_words="Bugün sizin için çok",
            word_count=8,
            has_question=True,
            has_number=True,
            cuts_in_first_3s=1,
            mean_motion=0.05,
            factors=[],
        ),
        content=content
        or ContentMetrics(
            status="ok",
            word_count=12,
            repeated_phrases=[],
            ending=EndingMetrics(
                status="ok",
                cta_detected=True,
                cta_phrases=["kaydet"],
                last_words="sonunda kaydetmeyi unutmayın",
                trailing_silence_seconds=0.0,
            ),
        ),
    )
