"""Görüntü ölçümleri: parlaklık, netlik (Laplacian varyansı), hareket, durgunluk,
kadraj güvenliği ve özne konumu.

Kareler FFmpeg'den RGB akıtılır; hesaplamalar numpy ile yapılır. Yüz tespiti
için OpenCV varsa kullanılır, yoksa özne konumu gradyan merkezinden (saliency)
tahmin edilir.
"""

from __future__ import annotations

import logging
import math
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np

from ..config import Settings
from ..schemas import FrameMetric, SilenceSegment, VideoMeta, VisualMetrics
from .media import MediaToolError, SampledFrame, effective_sample_fps, iter_sampled_frames

logger = logging.getLogger(__name__)

SAMPLE_FPS = 4.0
TARGET_WIDTH = 360
MAX_FRAMES = 360

BLUR_THRESHOLD = 40.0
DARK_THRESHOLD = 0.12
OVEREXPOSED_THRESHOLD = 0.88
STATIC_MOTION_THRESHOLD = 0.004
STATIC_MIN_SECONDS = 1.2

_face_lock = threading.Lock()
_face_detector: Any = None
_face_checked = False


def _get_face_detector() -> Any:
    """OpenCV Haar yüz dedektörü; cv2 yoksa None döner."""
    global _face_detector, _face_checked
    if _face_checked:
        return _face_detector
    with _face_lock:
        if _face_checked:
            return _face_detector
        try:
            import cv2  # type: ignore

            cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            detector = cv2.CascadeClassifier(cascade_path)
            _face_detector = detector if not detector.empty() else None
        except Exception:
            _face_detector = None
        _face_checked = True
    return _face_detector


def _grayscale(rgb: np.ndarray) -> np.ndarray:
    arr = rgb.astype(np.float32) / 255.0
    return 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]


def sharpness_of(gray: np.ndarray) -> float:
    """Laplacian yanıtının varyansı (yüksek = net kenarlar)."""
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        return 0.0
    lap = (
        4.0 * gray[1:-1, 1:-1]
        - gray[:-2, 1:-1]
        - gray[2:, 1:-1]
        - gray[1:-1, :-2]
        - gray[1:-1, 2:]
    )
    # OpenCV uint8 Laplacian ölçeğine yakın değer (0..birkaç bin).
    return float(lap.var() * (255.0 ** 2))


def motion_of(prev: Optional[np.ndarray], current: np.ndarray) -> float:
    if prev is None:
        return 0.0
    # Çok küçük kare farklarını gürültü saymak için 2x küçült.
    a = prev[::2, ::2]
    b = current[::2, ::2]
    h = min(a.shape[0], b.shape[0])
    w = min(a.shape[1], b.shape[1])
    if h == 0 or w == 0:
        return 0.0
    return float(np.mean(np.abs(a[:h, :w] - b[:h, :w])))


def saliency_centroid(gray: np.ndarray) -> tuple[Optional[float], Optional[float]]:
    """Gradyan enerjisi merkezinden özne konumunu tahmin eder (0..1)."""
    if gray.shape[0] < 4 or gray.shape[1] < 4:
        return None, None
    small = gray[::2, ::2]
    gx = np.zeros_like(small)
    gy = np.zeros_like(small)
    gx[:, 1:-1] = (small[:, 2:] - small[:, :-2]) * 0.5
    gy[1:-1, :] = (small[2:, :] - small[:-2, :]) * 0.5
    energy = np.sqrt(gx * gx + gy * gy)
    # Kenarlardan gelen çerçeve etkisini azaltmak için hafif merkez ağırlığı.
    h, w = energy.shape
    ys, xs = np.mgrid[0:h, 0:w]
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    prior = 1.0 - 0.35 * (((xs - cx) / max(cx, 1)) ** 2 + ((ys - cy) / max(cy, 1)) ** 2) / 2.0
    weights = energy * prior
    total = float(weights.sum())
    if total < 1e-6:
        return 0.5, 0.5
    x = float((weights * xs).sum() / total) / max(w - 1, 1)
    y = float((weights * ys).sum() / total) / max(h - 1, 1)
    return round(x, 3), round(y, 3)


def detect_faces(rgb: np.ndarray) -> Optional[tuple[int, float, float]]:
    """Yüz sayısı ve ortalama merkez (0..1). OpenCV yoksa None."""
    detector = _get_face_detector()
    if detector is None:
        return None
    try:
        import cv2  # type: ignore

        h, w = rgb.shape[:2]
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        min_side = max(24, int(min(w, h) * 0.07))
        faces = detector.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(min_side, min_side)
        )
        if len(faces) == 0:
            return 0, 0.0, 0.0
        centers_x = [fx + fw / 2.0 for (fx, fy, fw, fh) in faces]
        centers_y = [fy + fh / 2.0 for (fx, fy, fw, fh) in faces]
        return len(faces), float(np.mean(centers_x)) / w, float(np.mean(centers_y)) / h
    except Exception:
        return None


def framing_safe(x: Optional[float], y: Optional[float]) -> Optional[bool]:
    if x is None or y is None:
        return None
    return bool(0.18 <= x <= 0.82 and 0.10 <= y <= 0.82)


@dataclass
class _FrameRecord:
    time: float
    brightness: float
    sharpness: float
    motion: Optional[float]
    subject_x: Optional[float]
    subject_y: Optional[float]
    subject_method: Optional[str]
    faces: Optional[int]
    framing_ok: Optional[bool]
    dark: bool
    overexposed: bool
    blurry: bool


@dataclass
class _SecondBucket:
    brightness: list[float] = field(default_factory=list)
    sharpness: list[float] = field(default_factory=list)
    motion: list[float] = field(default_factory=list)
    subject_x: list[float] = field(default_factory=list)
    subject_y: list[float] = field(default_factory=list)
    faces: list[int] = field(default_factory=list)
    framing: list[bool] = field(default_factory=list)
    methods: list[str] = field(default_factory=list)


def _mean(values: list[float]) -> Optional[float]:
    return float(sum(values) / len(values)) if values else None


def analyze_frames(
    records: list[_FrameRecord],
    *,
    duration: float,
    sample_fps: float,
) -> tuple[VisualMetrics, list[SilenceSegment], list[int]]:
    """Kare kayıtlarını saniyelik metriklere ve durgun segmentlere dönüştürür."""
    n_seconds = max(1, int(math.ceil(duration - 1e-6)))
    buckets: dict[int, _SecondBucket] = {}
    for rec in records:
        second = max(0, min(n_seconds - 1, int(rec.time + 1e-6)))
        bucket = buckets.setdefault(second, _SecondBucket())
        bucket.brightness.append(rec.brightness)
        bucket.sharpness.append(rec.sharpness)
        if rec.motion is not None:
            bucket.motion.append(rec.motion)
        if rec.subject_x is not None and rec.subject_y is not None:
            bucket.subject_x.append(rec.subject_x)
            bucket.subject_y.append(rec.subject_y)
        if rec.faces is not None:
            bucket.faces.append(rec.faces)
        if rec.framing_ok is not None:
            bucket.framing.append(rec.framing_ok)
        if rec.subject_method:
            bucket.methods.append(rec.subject_method)

    # Durgun segmentler: ardışık düşük hareketli örnekler.
    static_segments: list[SilenceSegment] = []
    step = 1.0 / sample_fps if sample_fps > 0 else 0.25
    run_start: Optional[int] = None
    for idx, rec in enumerate(records):
        low = rec.motion is not None and rec.motion < STATIC_MOTION_THRESHOLD
        if low and run_start is None:
            run_start = idx
        if (not low or idx == len(records) - 1) and run_start is not None:
            run_end = idx if not low else idx
            start_t = max(0.0, records[run_start].time - step)
            end_t = records[run_end].time
            if run_end == len(records) - 1:
                end_t = max(end_t, duration)
            if end_t - start_t >= STATIC_MIN_SECONDS:
                static_segments.append(
                    SilenceSegment(
                        start=round(start_t, 2),
                        end=round(min(duration, end_t), 2),
                        duration=round(min(duration, end_t) - start_t, 2),
                    )
                )
            run_start = None
    # Tek örneklik kopuklukları birleştir.
    merged: list[SilenceSegment] = []
    for seg in static_segments:
        if merged and seg.start - merged[-1].end <= step * 1.1:
            prev = merged[-1]
            new_end = max(prev.end, seg.end)
            merged[-1] = SilenceSegment(
                start=prev.start, end=new_end, duration=round(new_end - prev.start, 2)
            )
        else:
            merged.append(seg)
    static_segments = [seg for seg in merged if seg.duration >= STATIC_MIN_SECONDS]

    def is_static_second(second: int) -> bool:
        for seg in static_segments:
            overlap = min(seg.end, second + 1.0) - max(seg.start, float(second))
            if overlap >= 0.55:
                return True
        return False

    frames: list[FrameMetric] = []
    blurry_seconds: list[int] = []
    dark_seconds: list[int] = []
    overexposed_seconds: list[int] = []
    framing_unsafe_seconds: list[int] = []
    for second in range(n_seconds):
        bucket = buckets.get(second)
        if bucket is None or not bucket.brightness:
            frames.append(FrameMetric(second=second, static=is_static_second(second)))
            continue
        brightness = _mean(bucket.brightness)
        sharpness = _mean(bucket.sharpness)
        motion = _mean(bucket.motion) if bucket.motion else None
        subject_x = _mean(bucket.subject_x)
        subject_y = _mean(bucket.subject_y)
        faces = max(bucket.faces) if bucket.faces else None
        framing_ok: Optional[bool] = None
        if bucket.framing:
            framing_ok = sum(1 for ok in bucket.framing if ok) / len(bucket.framing) >= 0.6
        method: Optional[str] = None
        if bucket.methods:
            method = "face" if bucket.methods.count("face") >= bucket.methods.count("saliency") else "saliency"
        dark = bool(brightness is not None and brightness < DARK_THRESHOLD)
        overexposed = bool(brightness is not None and brightness > OVEREXPOSED_THRESHOLD)
        blurry = bool(sharpness is not None and sharpness < BLUR_THRESHOLD)
        static = is_static_second(second)
        if blurry:
            blurry_seconds.append(second)
        if dark:
            dark_seconds.append(second)
        if overexposed:
            overexposed_seconds.append(second)
        if framing_ok is False:
            framing_unsafe_seconds.append(second)
        frames.append(
            FrameMetric(
                second=second,
                brightness=round(brightness, 3) if brightness is not None else None,
                sharpness=round(sharpness, 1) if sharpness is not None else None,
                motion=round(motion, 4) if motion is not None else None,
                subject_x=round(subject_x, 3) if subject_x is not None else None,
                subject_y=round(subject_y, 3) if subject_y is not None else None,
                subject_method=method,  # type: ignore[arg-type]
                faces=faces,
                framing_ok=framing_ok,
                dark=dark,
                overexposed=overexposed,
                blurry=blurry,
                static=static,
            )
        )

    brightness_avg = round(float(np.mean([r.brightness for r in records])), 3) if records else None
    sharpness_avg = round(float(np.mean([r.sharpness for r in records])), 1) if records else None
    metrics = VisualMetrics(
        status="ok" if records else "error",
        sampled_frames=len(records),
        brightness_avg=brightness_avg,
        sharpness_avg=sharpness_avg,
        blurry_seconds=blurry_seconds,
        dark_seconds=dark_seconds,
        overexposed_seconds=overexposed_seconds,
        framing_unsafe_seconds=framing_unsafe_seconds,
        blur_threshold=BLUR_THRESHOLD,
        dark_threshold=DARK_THRESHOLD,
        overexposed_threshold=OVEREXPOSED_THRESHOLD,
        frames=frames,
        detail=(
            f"{len(records)} kare {sample_fps:g} fps ile örneklendi. Netlik eşiği Laplacian varyansı "
            f"{BLUR_THRESHOLD:g}, karanlık eşiği ortalama parlaklık {DARK_THRESHOLD:g}, "
            f"aşırı pozlama eşiği {OVEREXPOSED_THRESHOLD:g}."
            if records
            else "Görüntü kareleri çözülemedi; görüntü ölçümleri tespit edilemedi."
        ),
    )
    return metrics, static_segments, [r.time for r in records]


def frames_to_records(frames: list[SampledFrame]) -> list[_FrameRecord]:
    records: list[_FrameRecord] = []
    prev_gray: Optional[np.ndarray] = None
    prev_time: Optional[float] = None
    for frame in frames:
        gray = _grayscale(frame.rgb)
        brightness = float(gray.mean())
        sharpness = sharpness_of(gray)
        motion = None
        if prev_gray is not None and prev_time is not None:
            # Zaman farkına göre normalize et (örnek hızı sabit olduğundan yeterli).
            motion = motion_of(prev_gray, gray)
        face_result = detect_faces(frame.rgb)
        if face_result is not None and face_result[0] > 0:
            faces, fx, fy = face_result
            subject_x, subject_y, method = fx, fy, "face"
        else:
            faces = face_result[0] if face_result is not None else None
            subject_x, subject_y = saliency_centroid(gray)
            method = "saliency"
        records.append(
            _FrameRecord(
                time=frame.time,
                brightness=round(brightness, 4),
                sharpness=round(sharpness, 2),
                motion=round(motion, 5) if motion is not None else None,
                subject_x=subject_x,
                subject_y=subject_y,
                subject_method=method,
                faces=faces,
                framing_ok=framing_safe(subject_x, subject_y),
                dark=brightness < DARK_THRESHOLD,
                overexposed=brightness > OVEREXPOSED_THRESHOLD,
                blurry=sharpness < BLUR_THRESHOLD,
            )
        )
        prev_gray = gray
        prev_time = frame.time
    return records


def measure_visual(
    src: Path, video: VideoMeta, settings: Settings
) -> tuple[VisualMetrics, list[SilenceSegment], list[tuple[float, float]]]:
    """FFmpeg'den kareleri akıtıp görüntü ölçümlerini çıkarır."""
    fps = effective_sample_fps(SAMPLE_FPS, video.duration, MAX_FRAMES)
    try:
        frames = list(
            iter_sampled_frames(
                src,
                video,
                fps=fps,
                max_frames=MAX_FRAMES,
                target_width=TARGET_WIDTH,
                settings=settings,
            )
        )
    except MediaToolError as exc:
        return (
            VisualMetrics(
                status="error",
                blur_threshold=BLUR_THRESHOLD,
                dark_threshold=DARK_THRESHOLD,
                overexposed_threshold=OVEREXPOSED_THRESHOLD,
                detail=f"Görüntü kareleri çözülemedi: {exc}",
            ),
            [],
            [],
        )
    if not frames:
        return (
            VisualMetrics(
                status="error",
                blur_threshold=BLUR_THRESHOLD,
                dark_threshold=DARK_THRESHOLD,
                overexposed_threshold=OVEREXPOSED_THRESHOLD,
                detail="FFmpeg hiç kare döndürmedi; görüntü ölçümleri tespit edilemedi.",
            ),
            [],
            [],
        )
    records = frames_to_records(frames)
    metrics, static_segments, _times = analyze_frames(records, duration=video.duration, sample_fps=fps)
    motion_series = [(rec.time, rec.motion) for rec in records if rec.motion is not None]
    return metrics, static_segments, motion_series
