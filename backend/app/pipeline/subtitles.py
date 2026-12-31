"""Altyazı ölçümleri: satır uzunluğu, ekran süresi, okuma hızı, kelime bazlı
gecikme (ms) ve yazım denetimi. Girdi OCR ile bulunan ekran yazıları ve
faster-whisper kelime zaman damgalarıdır.
"""

from __future__ import annotations

import statistics
from typing import Optional

from ..schemas import (
    LatencyMetrics,
    LatencySample,
    OcrLine,
    OcrResult,
    SpellingIssue,
    SpellingMetrics,
    SubtitleFlags,
    SubtitleMetrics,
    Transcript,
)
from .spelling import check_text, normalize_tr, tokenize_words

# Konuşma ile altyazının "geç" sayılması için eşik.
LATE_THRESHOLD_MS = 250.0


def _transcript_tokens(transcript: Transcript) -> list[str]:
    if transcript.status != "ok":
        return []
    tokens: list[str] = []
    for word in transcript.words:
        tokens.extend(tokenize_words(word.text))
    return tokens


def compute_latency(
    captions: list[OcrLine],
    transcript: Transcript,
    sample_fps: float,
) -> LatencyMetrics:
    """Her altyazı kelimesini konuşmadaki karşılığıyla eşleştirip gecikmeyi ms cinsinden hesaplar."""
    total_words = len(transcript.words) if transcript.status == "ok" else 0
    resolution_ms = int(round(1000.0 / sample_fps)) if sample_fps > 0 else 0
    if transcript.status != "ok":
        return LatencyMetrics(
            status="unavailable",
            resolution_ms=resolution_ms,
            total_words=total_words,
            detail="Konuşma metni olmadan altyazı gecikmesi tespit edilemedi.",
        )
    if not transcript.words:
        return LatencyMetrics(
            status="unavailable",
            resolution_ms=resolution_ms,
            total_words=0,
            detail="Videoda konuşma bulunamadığı için altyazı gecikmesi tespit edilemedi.",
        )
    if not captions:
        return LatencyMetrics(
            status="unavailable",
            resolution_ms=resolution_ms,
            total_words=total_words,
            detail="Altyazı satırı bulunamadığı için gecikme ölçülemedi.",
        )

    words = sorted(transcript.words, key=lambda w: (w.start, w.end))
    samples: list[LatencySample] = []
    used: set[int] = set()
    cursor = 0
    for line in sorted(captions, key=lambda item: item.start):
        tokens = [normalize_tr(token) for token in tokenize_words(line.text)]
        for token in tokens:
            match_idx: Optional[int] = None
            for idx in range(cursor, len(words)):
                word = words[idx]
                if word.start > line.end + 0.6:
                    break
                if idx in used:
                    continue
                if normalize_tr("".join(tokenize_words(word.text))) != token:
                    continue
                if word.start < line.start - 4.0:
                    continue
                match_idx = idx
                break
            if match_idx is None:
                continue
            word = words[match_idx]
            used.add(match_idx)
            cursor = max(cursor, match_idx + 1)
            lag_ms = int(round((line.start - word.start) * 1000.0))
            samples.append(
                LatencySample(
                    word=" ".join(word.text.split()),
                    spoken_at=round(word.start, 3),
                    shown_at=round(line.start, 3),
                    lag_ms=lag_ms,
                    line_id=line.id,
                )
            )
    if not samples:
        return LatencyMetrics(
            status="unavailable",
            resolution_ms=resolution_ms,
            total_words=total_words,
            detail=(
                "Altyazı kelimeleri transkript kelimeleriyle eşleştirilemedi; gecikme tespit edilemedi "
                "(altyazılar konuşmayı birebir yansıtmıyor olabilir)."
            ),
        )
    lags = [sample.lag_ms for sample in samples]
    late_count = sum(1 for lag in lags if lag > LATE_THRESHOLD_MS)
    return LatencyMetrics(
        status="ok",
        mean_ms=round(float(statistics.fmean(lags)), 1),
        median_ms=round(float(statistics.median(lags)), 1),
        mean_abs_ms=round(float(statistics.fmean(abs(lag) for lag in lags)), 1),
        late_ratio=round(late_count / len(lags), 3),
        resolution_ms=resolution_ms,
        matched_words=len(samples),
        total_words=total_words,
        samples=samples,
        detail=(
            f"{len(samples)}/{total_words} kelime eşleşti; örnekleme çözünürlüğü {resolution_ms} ms. "
            "Pozitif değer altyazının kelimeden sonra göründüğünü gösterir."
        ),
    )


def collect_spelling(captions: list[OcrLine], transcript: Transcript) -> SpellingMetrics:
    if not captions:
        return SpellingMetrics(status="unavailable", issues=[])
    known_words = _transcript_tokens(transcript)
    issues: list[SpellingIssue] = []
    for line in captions:
        hits = line.spelling or check_text(line.text, known_words)
        if hits and not line.spelling:
            line.spelling = hits
            if "spelling" not in line.flags:
                line.flags.append("spelling")
        for hit in hits:
            issues.append(
                SpellingIssue(line_id=line.id, text=line.text, wrong=hit.wrong, suggestion=hit.suggestion)
            )
    return SpellingMetrics(status="checked", issues=issues)


def build_subtitle_metrics(
    ocr: OcrResult,
    transcript: Transcript,
    *,
    sample_fps: Optional[float] = None,
    status: Optional[str] = None,
    detail: Optional[str] = None,
) -> SubtitleMetrics:
    fps = sample_fps if sample_fps and sample_fps > 0 else ocr.sample_fps
    if ocr.status != "ok":
        resolved_status = status or ocr.status
        return SubtitleMetrics(
            status=resolved_status,  # type: ignore[arg-type]
            latency=LatencyMetrics(status="unavailable", detail="OCR sonucu olmadığı için gecikme tespit edilemedi."),
            spelling=SpellingMetrics(status="unavailable", issues=[]),
            detail=(
                detail
                or ocr.detail
                or "Ekran yazıları okunamadığı için altyazı ölçümleri tespit edilemedi."
            ),
        )

    captions = [line for line in ocr.lines if line.kind == "caption"]
    latency = compute_latency(captions, transcript, fps)
    spelling = collect_spelling(captions, transcript)
    flagged = SubtitleFlags(
        too_long=sum(1 for line in captions if "too_long" in line.flags),
        too_fast=sum(1 for line in captions if "too_fast" in line.flags),
        too_short=sum(1 for line in captions if "too_short" in line.flags),
        edge_overflow=sum(1 for line in captions if "edge_overflow" in line.flags),
        under_ui=sum(1 for line in captions if "under_ui" in line.flags),
        low_confidence=sum(1 for line in captions if "low_confidence" in line.flags),
    )
    if not captions:
        return SubtitleMetrics(
            status="ok",
            line_count=len(ocr.lines),
            caption_count=0,
            latency=latency,
            spelling=spelling,
            flagged=flagged,
            detail=(
                "Alt bölgede altyazı olarak konumlanan yazı bulunamadı; yalnızca ekran üstü yazılar "
                "tespit edildi. Altyazıya özgü ölçümler (okuma hızı, taşma, gecikme) bu görüntü için geçerli değil."
            ),
        )
    max_chars = max(line.chars for line in captions)
    avg_cps = round(sum(line.cps for line in captions) / len(captions), 2)
    max_cps = round(max(line.cps for line in captions), 2)
    avg_duration = round(sum(line.duration for line in captions) / len(captions), 2)
    min_duration = round(min(line.duration for line in captions), 2)
    return SubtitleMetrics(
        status="ok",
        line_count=len(ocr.lines),
        caption_count=len(captions),
        max_chars=max_chars,
        avg_cps=avg_cps,
        max_cps=max_cps,
        avg_duration=avg_duration,
        min_duration=min_duration,
        latency=latency,
        spelling=spelling,
        flagged=flagged,
        detail=detail,
    )
