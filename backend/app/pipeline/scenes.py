"""Sahne kesme ölçümleri (PySceneDetect) ve durgun görüntü aralıkları.

PySceneDetect kurulu değilse görüntü modülünden gelen kare farkı serisiyle
kesmeler tahmin edilir; bu durum raporda açıkça belirtilir.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from ..config import Settings
from ..schemas import SceneMetrics, SilenceSegment, VideoMeta

logger = logging.getLogger(__name__)

CONTENT_THRESHOLD = 27.0
MIN_SCENE_FRAMES = 8  # 30 fps'te ~0,27 sn
FALLBACK_CUT_MOTION = 0.085  # kare farkı sıçraması (0,25 sn arayla)


class SceneDetectorUnavailable(RuntimeError):
    """PySceneDetect bu ortamda kurulu değil."""


class SceneDetectorFailed(RuntimeError):
    """PySceneDetect kurulu ama video analiz edilemedi."""


def detect_cuts_scenedetect(src: Path) -> tuple[list[float], str]:
    """PySceneDetect ile kesme zamanlarını döndürür; yoksa/başarısızsa açık hata fırlatır."""
    try:
        from scenedetect import SceneManager, open_video  # type: ignore
        from scenedetect.detectors import ContentDetector  # type: ignore
    except Exception as exc:
        raise SceneDetectorUnavailable("PySceneDetect kurulu değil") from exc
    try:
        video = open_video(str(src))
        manager = SceneManager()
        manager.add_detector(ContentDetector(threshold=CONTENT_THRESHOLD, min_scene_len=MIN_SCENE_FRAMES))
        manager.detect_scenes(video=video, show_progress=False)
        scene_list = manager.get_scene_list()
    except Exception as exc:  # pragma: no cover - kütüphane içi hata
        logger.warning("PySceneDetect başarısız: %s", type(exc).__name__)
        raise SceneDetectorFailed("PySceneDetect çalıştırılamadı") from exc
    cuts: list[float] = []
    for start, _end in scene_list[1:]:
        t = float(start.get_seconds())
        if t > 0.05 and (not cuts or t - cuts[-1] > 0.2):
            cuts.append(round(t, 2))
    return cuts, f"PySceneDetect ContentDetector (eşik {CONTENT_THRESHOLD:g}) ile {len(cuts)} kesme bulundu."


def detect_cuts_from_motion(motion_series: list[tuple[float, float]]) -> list[float]:
    """Kare farkı sıçramalarından kesme zamanlarını tahmin eder (yedek yöntem)."""
    if len(motion_series) < 2:
        return []
    values = [motion for _, motion in motion_series]
    cuts: list[float] = []
    for idx in range(1, len(motion_series) - 1):
        time, motion = motion_series[idx]
        prev_value = values[idx - 1]
        next_value = values[idx + 1]
        local_peak = motion >= prev_value and motion >= next_value
        # Kesme, iki komşusuna göre belirgin bir sıçramadır.
        if local_peak and motion >= FALLBACK_CUT_MOTION and motion > prev_value * 1.8:
            if not cuts or time - cuts[-1] > 0.35:
                cuts.append(round(time, 2))
    return cuts


def build_scene_metrics(
    cuts: list[float],
    duration: float,
    static_segments: list[SilenceSegment],
    *,
    status: str,
    detail: Optional[str],
) -> SceneMetrics:
    cuts = sorted(c for c in cuts if 0.05 < c < duration - 0.05)
    cut_count = len(cuts)
    boundaries = [0.0] + cuts + [duration]
    durations = [boundaries[i + 1] - boundaries[i] for i in range(len(boundaries) - 1)]
    avg = round(sum(durations) / len(durations), 2) if durations else None
    longest = round(max(durations), 2) if durations else None
    longest_static = round(max((seg.duration for seg in static_segments), default=0.0), 2) if static_segments else 0.0
    return SceneMetrics(
        status=status,  # type: ignore[arg-type]
        cuts=cuts,
        cut_count=cut_count,
        cuts_per_second=round(cut_count / duration, 3) if duration > 0 and status == "ok" else None,
        avg_scene_duration=avg,
        longest_scene_seconds=longest,
        static_segments=static_segments,
        longest_static_seconds=longest_static,
        detail=detail,
    )


def measure_scenes(
    src: Path,
    video: VideoMeta,
    static_segments: list[SilenceSegment],
    motion_series: list[tuple[float, float]],
    settings: Settings,
) -> SceneMetrics:
    reason: Optional[str] = None
    try:
        cuts, detail = detect_cuts_scenedetect(src)
        return build_scene_metrics(cuts, video.duration, static_segments, status="ok", detail=detail)
    except SceneDetectorUnavailable as exc:
        reason = str(exc)
    except SceneDetectorFailed as exc:
        reason = str(exc)
    if motion_series:
        cuts = detect_cuts_from_motion(motion_series)
        detail = (
            f"{reason}; sahne kesmeleri kare farkı sıçramalarından "
            f"tahmin edildi ({len(cuts)} kesme). Durgun görüntü aralıkları görüntü ölçümünden gelir."
        )
        return build_scene_metrics(cuts, video.duration, static_segments, status="ok", detail=detail)
    return build_scene_metrics(
        [],
        video.duration,
        static_segments,
        status="unavailable",
        detail=f"{reason} ve kare farkı verisi yok; sahne kesmeleri tespit edilemedi.",
    )
