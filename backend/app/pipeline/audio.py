"""Ses ölçümleri: EBU R128 ses yüksekliği, tepe, sessizlikler, konuşma hızı,
dolgu kelimeler ve müzik dengesi (sezgisel tahmin).
"""

from __future__ import annotations

import logging
import math
import re
from pathlib import Path
from typing import Optional

import numpy as np

from ..config import Settings
from ..schemas import (
    AudioMetrics,
    FillerCount,
    MusicBalance,
    SilenceSegment,
    Transcript,
)
from .media import MediaToolError, decode_audio_pcm, run_command
from .spelling import normalize_tr, tokenize_words

logger = logging.getLogger(__name__)

SILENCE_NOISE_DB = -38.0
SILENCE_MIN_SECONDS = 0.35

_WORD_NUMBER = r"-?\d+(?:[.,]\d+)?"
_FILLER_WORDS = {"yani", "işte", "şey", "hmm", "ıı", "ııı", "ee", "eee", "falan", "filan", "hani"}
_FILLER_PATTERNS = (
    re.compile(r"^e{2,}$"),
    re.compile(r"^ı{2,}$"),
    re.compile(r"^h+m+$"),
    re.compile(r"^ı+h+$"),
    re.compile(r"^a+a+n?$"),  # uzatılmış "aa", "aan" gibi tereddüt sesleri
)


def _db(amplitude: float) -> float:
    return 20.0 * math.log10(max(amplitude, 1e-9))


def parse_ebur128(stderr: str) -> tuple[Optional[float], Optional[float], Optional[float]]:
    """ebur128 filtresinin özetinden (integrated LUFS, LRA, true peak dBFS) çıkarır."""
    section = stderr.rsplit("Summary:", 1)[-1] if "Summary:" in stderr else stderr
    integrated = re.search(rf"I:\s*({_WORD_NUMBER})\s*LUFS", section)
    lra = re.search(rf"LRA:\s*({_WORD_NUMBER})\s*LU", section)
    peak = re.search(rf"Peak:\s*({_WORD_NUMBER})\s*dBFS", section)
    return (
        float(integrated.group(1)) if integrated else None,
        float(lra.group(1)) if lra else None,
        float(peak.group(1)) if peak else None,
    )


def parse_volumedetect(stderr: str) -> tuple[Optional[float], Optional[float]]:
    mean_match = re.search(rf"mean_volume:\s*({_WORD_NUMBER})\s*dB", stderr)
    max_match = re.search(rf"max_volume:\s*({_WORD_NUMBER})\s*dB", stderr)
    return (
        float(mean_match.group(1)) if mean_match else None,
        float(max_match.group(1)) if max_match else None,
    )


def parse_silencedetect(stderr: str, duration: float) -> list[SilenceSegment]:
    """silencedetect çıktısını SilenceSegment listesine çevirir."""
    segments: list[SilenceSegment] = []
    pending_start: Optional[float] = None
    for line in stderr.splitlines():
        start_match = re.search(rf"silence_start:\s*({_WORD_NUMBER})", line)
        if start_match:
            pending_start = float(start_match.group(1))
            continue
        end_match = re.search(rf"silence_end:\s*({_WORD_NUMBER})", line)
        if end_match and pending_start is not None:
            end = float(end_match.group(1))
            start = max(0.0, pending_start)
            end = min(duration, end)
            if end - start >= SILENCE_MIN_SECONDS - 1e-3:
                segments.append(
                    SilenceSegment(start=round(start, 3), end=round(end, 3), duration=round(end - start, 3))
                )
            pending_start = None
    if pending_start is not None:
        start = max(0.0, pending_start)
        end = duration
        if end - start >= SILENCE_MIN_SECONDS - 1e-3:
            segments.append(
                SilenceSegment(start=round(start, 3), end=round(end, 3), duration=round(end - start, 3))
            )
    return segments


def filler_kind(word: str) -> Optional[str]:
    """Kelime bir dolgu ifadesiyse normalize edilmiş anahtarını döndürür."""
    token = normalize_tr("".join(tokenize_words(word)))
    if not token:
        return None
    if token in _FILLER_WORDS:
        return token
    for pattern in _FILLER_PATTERNS:
        if pattern.match(token):
            return token
    return None


def count_fillers(transcript: Transcript) -> tuple[list[FillerCount], int, Optional[float]]:
    if transcript.status != "ok":
        return [], 0, None
    buckets: dict[str, list[float]] = {}
    for word in transcript.words:
        key = filler_kind(word.text)
        if key:
            buckets.setdefault(key, []).append(round(word.start, 2))
    fillers = [
        FillerCount(word=key, count=len(seconds), seconds=seconds)
        for key, seconds in sorted(buckets.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]
    total = sum(item.count for item in fillers)
    word_count = len(transcript.words)
    ratio = (total / word_count) if word_count > 0 else None
    return fillers, total, ratio


def overlap_with_silence(start: float, end: float, silences: list[SilenceSegment]) -> float:
    total = 0.0
    for seg in silences:
        overlap = min(end, seg.end) - max(start, seg.start)
        if overlap > 0:
            total += overlap
    return total


def estimate_music_balance(
    pcm: np.ndarray,
    sample_rate: int,
    transcript: Transcript,
) -> MusicBalance:
    """Konuşma dışı pencerelerde kalan ses enerjisini müzik yatağı olarak tahmin eder.

    Kaynak ayrıştırma değildir; yalnızca sezgisel bir dengedir.
    """
    if transcript.status != "ok" or not transcript.words:
        return MusicBalance(
            status="unavailable",
            detail="Konuşma metni olmadan müzik dengesi tespit edilemedi.",
        )
    if pcm.size == 0:
        return MusicBalance(status="unavailable", detail="Ses verisi çözülemedi.")
    win = int(sample_rate * 0.05)
    if pcm.size < win * 4:
        return MusicBalance(status="unavailable", detail="Ses süresi ölçüm için çok kısa.")
    window_count = pcm.size // win
    frames = pcm[: window_count * win].reshape(window_count, win)
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1) + 1e-18)
    rms_db = 20.0 * np.log10(rms + 1e-9)
    times = (np.arange(window_count) + 0.5) * 0.05
    speech_mask = np.zeros(window_count, dtype=bool)
    for word in transcript.words:
        # 60 ms toleransla kelime aralıklarını işaretle.
        lo = int(max(0, math.floor((word.start - 0.06) / 0.05)))
        hi = int(min(window_count, math.ceil((word.end + 0.06) / 0.05)))
        if hi > lo:
            speech_mask[lo:hi] = True
    if int(speech_mask.sum()) < 3:
        return MusicBalance(
            status="unavailable",
            detail="Konuşma pencereleri çok kısa; müzik dengesi tespit edilemedi.",
        )
    speech_windows = rms[speech_mask & (rms_db > -60.0)]
    active_nonspeech = rms_db > -58.0
    nonspeech_windows = rms[(~speech_mask) & active_nonspeech]
    if speech_windows.size < 3:
        return MusicBalance(
            status="unavailable",
            detail="Seslendirme enerjisi ölçülemedi; müzik dengesi tespit edilemedi.",
        )
    speech_rms_db = float(20.0 * math.log10(float(np.sqrt(np.mean(speech_windows ** 2))) + 1e-9))
    if nonspeech_windows.size < 4:
        return MusicBalance(
            status="not_detected",
            speech_rms_db=round(speech_rms_db, 1),
            music_rms_db=None,
            music_ratio_db=None,
            verdict="unknown",
            detail="Konuşma aralarında belirgin bir müzik veya fon sesi bulunamadı.",
        )
    music_rms_db = float(20.0 * math.log10(float(np.sqrt(np.mean(nonspeech_windows ** 2))) + 1e-9))
    ratio = music_rms_db - speech_rms_db
    if ratio >= -8.0:
        verdict = "too_loud"
    elif ratio <= -32.0:
        verdict = "too_quiet"
    else:
        verdict = "balanced"
    return MusicBalance(
        status="estimated",
        music_ratio_db=round(ratio, 1),
        music_rms_db=round(music_rms_db, 1),
        speech_rms_db=round(speech_rms_db, 1),
        verdict=verdict,  # type: ignore[arg-type]
        detail=(
            "Konuşma dışı pencerelerdeki ses enerjisi fon/müzik yatağı olarak tahmin edildi. "
            "Bu bir sezgisel tahmindir; kaynak ayrıştırma değildir."
        ),
    )


def measure_audio(
    src: Path,
    *,
    has_audio: bool,
    duration: float,
    transcript: Transcript,
    settings: Settings,
) -> AudioMetrics:
    """Tüm ses ölçümlerini toplar. Tek bir filtre hatası diğerlerini düşürmez."""
    if not has_audio:
        return AudioMetrics(
            status="unavailable",
            detail="Videoda ses akışı yok; ses, sessizlik ve konuşma hızı ölçümleri tespit edilemedi.",
        )

    errors: list[str] = []
    integrated: Optional[float] = None
    lra: Optional[float] = None
    true_peak: Optional[float] = None
    mean_volume: Optional[float] = None
    max_volume: Optional[float] = None
    silences: list[SilenceSegment] = []
    silences_ok = False
    timeout = settings.ffmpeg_timeout_seconds

    try:
        result = run_command(
            [
                settings.ffmpeg_bin, "-hide_banner", "-nostats", "-i", str(src),
                "-vn", "-af", "ebur128=peak=true", "-f", "null", "-",
            ],
            timeout=timeout,
        )
        if result.returncode == 0:
            integrated, lra, true_peak = parse_ebur128(result.stderr)
        else:
            errors.append("EBU R128 ses yüksekliği ölçülemedi.")
    except MediaToolError as exc:
        errors.append(str(exc))

    try:
        result = run_command(
            [
                settings.ffmpeg_bin, "-hide_banner", "-nostats", "-i", str(src),
                "-vn", "-af", "volumedetect", "-f", "null", "-",
            ],
            timeout=timeout,
        )
        if result.returncode == 0:
            mean_volume, max_volume = parse_volumedetect(result.stderr)
        else:
            errors.append("Ortalama ve tepe ses seviyesi ölçülemedi.")
    except MediaToolError as exc:
        errors.append(str(exc))

    try:
        result = run_command(
            [
                settings.ffmpeg_bin, "-hide_banner", "-nostats", "-i", str(src),
                "-vn", "-af", f"silencedetect=noise={SILENCE_NOISE_DB:g}dB:d={SILENCE_MIN_SECONDS:g}",
                "-f", "null", "-",
            ],
            timeout=timeout,
        )
        if result.returncode == 0:
            silences = parse_silencedetect(result.stderr, duration)
            silences_ok = True
        else:
            errors.append("Sessizlik aralıkları çıkarılamadı.")
    except MediaToolError as exc:
        errors.append(str(exc))

    fillers, filler_count, filler_ratio = count_fillers(transcript)

    word_count = len(transcript.words) if transcript.status == "ok" else 0
    speech_rate_wpm: Optional[float] = None
    pace_including_pauses: Optional[float] = None
    active_speech_seconds: Optional[float] = None
    span_seconds: Optional[float] = None
    if transcript.status == "ok" and transcript.words:
        first = min(word.start for word in transcript.words)
        last = max(word.end for word in transcript.words)
        span = max(0.0, last - first)
        span_seconds = round(span, 2)
        if span > 0.2:
            pace_including_pauses = round(word_count / span * 60.0, 1)
        # Duraksız konuşma hızı için sessizlik ölçümü şart; sessizlik filtresi başarısızsa uydurma.
        if silences_ok:
            pause = overlap_with_silence(first, last, silences)
            active = max(0.05, span - pause)
            active_speech_seconds = round(active, 2)
            speech_rate_wpm = round(word_count / active * 60.0, 1)

    silence_total = round(sum(seg.duration for seg in silences), 2) if silences_ok else None
    longest_silence = (
        round(max((seg.duration for seg in silences), default=0.0), 2) if silences_ok else None
    )

    if transcript.status != "ok":
        music = MusicBalance(
            status="unavailable",
            detail="Konuşma metni olmadığı için müzik dengesi tespit edilemedi.",
        )
    elif transcript.words:
        try:
            pcm = decode_audio_pcm(src, settings, sample_rate=16000)
            music = estimate_music_balance(pcm, 16000, transcript)
        except MediaToolError as exc:
            music = MusicBalance(status="unavailable", detail=f"Müzik dengesi tespit edilemedi: {exc}")
    else:
        music = MusicBalance(status="unavailable", detail="Konuşma bulunamadığı için müzik dengesi değerlendirilemedi.")

    measured_any = any(
        value is not None for value in (integrated, true_peak, mean_volume, max_volume)
    ) or silences_ok
    status = "ok" if measured_any else "error"
    detail: Optional[str] = None
    if errors:
        detail = " ".join(sorted(set(errors)))
    if not measured_any and not detail:
        detail = "Ses ölçümleri alınamadı; ses metrikleri tespit edilemedi."

    return AudioMetrics(
        status=status,  # type: ignore[arg-type]
        integrated_lufs=round(integrated, 2) if integrated is not None else None,
        true_peak_db=round(true_peak, 2) if true_peak is not None else None,
        loudness_range_lu=round(lra, 2) if lra is not None else None,
        mean_volume_db=round(mean_volume, 2) if mean_volume is not None else None,
        max_volume_db=round(max_volume, 2) if max_volume is not None else None,
        speech_rate_wpm=speech_rate_wpm,
        pace_including_pauses_wpm=pace_including_pauses,
        word_count=word_count,
        active_speech_seconds=active_speech_seconds,
        total_speech_span_seconds=span_seconds,
        silence_segments=silences,
        silence_total_seconds=silence_total,
        longest_silence_seconds=longest_silence,
        fillers=fillers,
        filler_count=filler_count,
        filler_ratio=round(filler_ratio, 4) if filler_ratio is not None else None,
        music_balance=music,
        detail=detail,
    )
