"""PaddleOCR sarmalayıcısı ve ekran yazısı takibi.

PaddleOCR 2.x ve 3.x API'lerinin ikisini de destekler; kütüphane yoksa veya
model yüklenemezse OCR "tespit edilemedi" durumuna düşer ve analiz devam eder.
Kareler arasında aynı konumda kalan yazılar tek bir `OcrLine` olarak izlenir.
"""

from __future__ import annotations

import difflib
import inspect
import json
import logging
import re
import threading
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from ..config import Settings
from ..schemas import Box, OcrLine, OcrResult, SpellingHit
from .media import OcrFrameFile, extract_ocr_frames
from .spelling import check_text, normalize_tr, tokenize_words

logger = logging.getLogger(__name__)

_engine_lock = threading.Lock()
_engine_cache: dict[str, Any] = {}

# Shorts arayüz güvenli alanları (kare oranına göre).
CAPTION_ZONE_TOP = 0.55  # bunun altındaki yazılar altyazı sayılır
CAPTION_UI_BOTTOM = 0.87  # altyazının alt kenarı bunu aşarsa alt butonların altında
EDGE_MARGIN = 0.015
RIGHT_UI_LEFT = 0.86
RIGHT_UI_TOP = 0.40
TOP_UI_BOTTOM = 0.065

_LETTER_RE = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşü]")


@dataclass
class DetectedText:
    text: str
    confidence: Optional[float]
    box: Box  # normalize edilmiş 0..1


@dataclass
class _ActiveLine:
    det: DetectedText
    start: float
    last_seen_time: float
    last_seen_index: int
    box_sum: list[float] = field(default_factory=list)
    conf_sum: float = 0.0
    conf_count: int = 0
    matches: int = 0
    text_votes: Counter = field(default_factory=Counter)
    end_time: Optional[float] = None

    def __post_init__(self) -> None:
        self.box_sum = [self.det.box.x, self.det.box.y, self.det.box.w, self.det.box.h]
        self.matches = 1
        self.text_votes[self.det.text] += 1
        if self.det.confidence is not None:
            self.conf_sum = self.det.confidence
            self.conf_count = 1

    @property
    def box_avg(self) -> Box:
        n = max(1, self.matches)
        return Box(
            x=round(self.box_sum[0] / n, 4),
            y=round(self.box_sum[1] / n, 4),
            w=round(self.box_sum[2] / n, 4),
            h=round(self.box_sum[3] / n, 4),
        )

    def add(self, det: DetectedText, time: float, index: int) -> None:
        self.box_sum[0] += det.box.x
        self.box_sum[1] += det.box.y
        self.box_sum[2] += det.box.w
        self.box_sum[3] += det.box.h
        self.matches += 1
        self.det = det
        self.last_seen_time = time
        self.last_seen_index = index
        if det.confidence is not None:
            self.conf_sum += det.confidence
            self.conf_count += 1
        self.text_votes[det.text] += 1

    @property
    def chosen_text(self) -> str:
        # En sık görülen metin; eşitlikte daha uzun olan tercih edilir (OCR kırpılmalarına karşı).
        return max(self.text_votes.items(), key=lambda kv: (kv[1], len(kv[0])))[0]

    @property
    def mean_confidence(self) -> Optional[float]:
        if self.conf_count == 0:
            return None
        return self.conf_sum / self.conf_count


# --------------------------- PaddleOCR bağdaştırıcısı ---------------------------


def _create_engine(lang: str) -> Any:
    try:
        from paddleocr import PaddleOCR  # type: ignore
    except Exception as exc:  # pragma: no cover - ortama bağlı
        raise ImportError("PaddleOCR bu ortamda kurulu değil") from exc

    with _engine_lock:
        cached = _engine_cache.get(lang)
        if cached is not None:
            return cached
        try:
            # PaddleOCR 3.x yeni anahtar kelimeleri açıkça tanımlar; 2.x ise **kwargs kullanır.
            params = inspect.signature(PaddleOCR.__init__).parameters
            if "use_doc_orientation_classify" in params:
                engine = PaddleOCR(
                    lang=lang,
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=False,
                )
            else:
                engine = PaddleOCR(use_angle_cls=False, lang=lang, show_log=False)
        except Exception as exc:
            raise RuntimeError("PaddleOCR başlatılamadı") from exc
        _engine_cache[lang] = engine
        return engine


def _is_polygon(value: Any) -> bool:
    try:
        arr = list(value)
        if len(arr) != 4:
            return False
        return all(hasattr(point, "__len__") and len(point) == 2 for point in arr)
    except TypeError:
        return False


def _polygon_to_box(poly: Any, width: int, height: int) -> Optional[Box]:
    try:
        xs = [float(point[0]) for point in poly]
        ys = [float(point[1]) for point in poly]
    except (TypeError, ValueError, IndexError):
        return None
    x0, x1 = max(0.0, min(xs) / width), min(1.0, max(xs) / width)
    y0, y1 = max(0.0, min(ys) / height), min(1.0, max(ys) / height)
    if x1 <= x0 or y1 <= y0:
        return None
    return Box(x=round(x0, 4), y=round(y0, 4), w=round(x1 - x0, 4), h=round(y1 - y0, 4))


def _parse_ocr_output(raw: Any, width: int, height: int) -> list[DetectedText]:
    """PaddleOCR 2.x ve 3.x çıktı biçimlerini ortak `DetectedText` listesine çevirir."""
    found: list[DetectedText] = []

    def add(text: Any, conf: Any, poly: Any) -> None:
        cleaned = " ".join(str(text or "").split())
        if not cleaned or poly is None:
            return
        box = _polygon_to_box(poly, width, height)
        if box is None:
            return
        try:
            confidence = float(conf) if conf is not None else None
        except (TypeError, ValueError):
            confidence = None
        found.append(DetectedText(text=cleaned, confidence=confidence, box=box))

    def parse_v3_item(item: Any) -> bool:
        payload: Any = item
        # PaddleOCR 3.x Result nesnesi: .json içinde {'res': {...}} olabilir.
        if hasattr(item, "json"):
            try:
                payload = item.json
            except Exception:
                payload = item
        if callable(payload):
            try:
                payload = payload()
            except Exception:
                return False
        if isinstance(payload, dict) and "res" in payload and isinstance(payload["res"], dict):
            payload = payload["res"]
        if isinstance(payload, dict) and ("rec_texts" in payload or "rec_polys" in payload):
            texts = payload.get("rec_texts") or []
            scores = payload.get("rec_scores") or []
            polys = payload.get("rec_polys")
            if polys is None:
                polys = payload.get("dt_polys") or payload.get("polys") or []
            used = False
            for idx, text in enumerate(texts):
                score = scores[idx] if idx < len(scores) else None
                poly = polys[idx] if idx < len(polys) else None
                add(text, score, poly)
                used = True
            return used
        return False

    def walk(node: Any, depth: int = 0) -> None:
        if node is None or depth > 4:
            return
        if isinstance(node, (str, bytes)):
            text = node.decode("utf-8", "ignore") if isinstance(node, bytes) else node
            stripped = text.strip()
            if stripped[:1] in "[{":
                try:
                    parsed_json = json.loads(stripped)
                except Exception:
                    return
                walk(parsed_json, depth + 1)
            return
        if isinstance(node, (int, float)):
            return
        if parse_v3_item(node):
            return
        if isinstance(node, dict):
            for value in node.values():
                walk(value, depth + 1)
            return
        # 2.x satırı: [poly, (metin, güven)]
        if isinstance(node, (list, tuple)) and len(node) == 2 and _is_polygon(node[0]):
            second = node[1]
            if isinstance(second, (list, tuple)) and len(second) >= 1:
                add(second[0], second[1] if len(second) > 1 else None, node[0])
            return
        if isinstance(node, (list, tuple)):
            for child in node:
                walk(child, depth + 1)
            return
        # numpy dizisi benzeri
        try:
            items = list(node)
        except TypeError:
            return
        for child in items:
            walk(child, depth + 1)

    walk(raw)
    return found


def _run_engine(engine: Any, image_path: Path, width: int, height: int) -> list[DetectedText]:
    """Bir kareyi okur. Çalışan bir API boş sonuç döndürürse bos liste; tüm yollar hata verirse fırlatır."""
    errors: list[Exception] = []
    # 2.x yolu
    if hasattr(engine, "ocr"):
        try:
            raw = engine.ocr(str(image_path), cls=False)
            return _parse_ocr_output(raw, width, height)
        except Exception as exc:  # 3.x'te cls parametresi kalkmış olabilir
            errors.append(exc)
    # 3.x yolu: predict
    if hasattr(engine, "predict"):
        try:
            raw = engine.predict(str(image_path))
            return _parse_ocr_output(raw, width, height)
        except Exception as exc:
            errors.append(exc)
    if hasattr(engine, "ocr"):
        try:
            raw = engine.ocr(str(image_path))
            return _parse_ocr_output(raw, width, height)
        except Exception as exc:
            errors.append(exc)
    if errors:
        raise RuntimeError(f"OCR motoru kareyi okuyamadı ({type(errors[-1]).__name__})") from errors[-1]
    return []


def normalize_ocr_output(raw: Any, width: int, height: int) -> list[DetectedText]:
    """Testler için dışa açık Normalize edici."""
    return _parse_ocr_output(raw, width, height)


# ------------------------------ Satır takibi ------------------------------


def _iou(a: Box, b: Box) -> float:
    x0 = max(a.x, b.x)
    y0 = max(a.y, b.y)
    x1 = min(a.x + a.w, b.x + b.w)
    y1 = min(a.y + a.h, b.y + b.h)
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    if inter <= 0:
        return 0.0
    union = a.w * a.h + b.w * b.h - inter
    return inter / union if union > 0 else 0.0


def _text_similarity(a: str, b: str) -> float:
    na, nb = normalize_tr(a), normalize_tr(b)
    if na == nb:
        return 1.0
    if not na or not nb:
        return 0.0
    return difflib.SequenceMatcher(None, na, nb).ratio()


def classify_line_kind(box: Box) -> str:
    center_y = box.y + box.h / 2
    return "caption" if center_y >= CAPTION_ZONE_TOP else "text"


def flags_for_box(kind: str, box: Box, chars: int, duration: float, cps: float, confidence: Optional[float]) -> list[str]:
    flags: list[str] = []
    right = box.x + box.w
    bottom = box.y + box.h
    if kind == "caption":
        if bottom > CAPTION_UI_BOTTOM:
            flags.append("under_ui")
        if chars > 42:
            flags.append("too_long")
        if cps > 21.0:
            flags.append("too_fast")
        if duration < 0.8 and chars >= 6:
            flags.append("too_short")
    else:
        if right > RIGHT_UI_LEFT and bottom > RIGHT_UI_TOP and box.y < 0.9:
            flags.append("under_ui")
        elif box.y < TOP_UI_BOTTOM:
            flags.append("under_ui")
        elif bottom > 0.9:
            flags.append("under_ui")
        if chars > 60:
            flags.append("too_long")
        if cps > 30.0:
            flags.append("too_fast")
        if duration < 0.5 and chars >= 6:
            flags.append("too_short")
    if box.x < EDGE_MARGIN or right > 1.0 - EDGE_MARGIN or box.y < EDGE_MARGIN or bottom > 1.0 - EDGE_MARGIN:
        flags.append("edge_overflow")
    if confidence is not None and confidence < 0.6:
        flags.append("low_confidence")
    return flags


def track_lines(
    frames: list[tuple[float, list[DetectedText]]],
    *,
    duration: float,
    fps: float,
) -> list[OcrLine]:
    """Kare kare OCR sonuçlarını zaman aralıklı satırlara dönüştürür."""
    active: list[_ActiveLine] = []
    closed: list[_ActiveLine] = []
    step = 1.0 / fps if fps > 0 else 0.5

    for index, (time, detections) in enumerate(frames):
        # Aynı kutuya oturan ve benzer metinli en iyi eşleşmeleri açgözlü seç.
        pairs: list[tuple[float, int, int]] = []
        for line_idx, line in enumerate(active):
            ref_box = line.det.box
            for det_idx, det in enumerate(detections):
                iou = _iou(ref_box, det.box)
                if iou < 0.45:
                    continue
                similarity = _text_similarity(line.chosen_text, det.text)
                if iou < 0.62 and similarity < 0.55:
                    continue
                if similarity < 0.5 and iou < 0.8:
                    continue
                score = iou * 0.6 + similarity * 0.4
                pairs.append((score, line_idx, det_idx))
        pairs.sort(reverse=True)
        used_lines: set[int] = set()
        used_dets: set[int] = set()
        for _score, line_idx, det_idx in pairs:
            if line_idx in used_lines or det_idx in used_dets:
                continue
            used_lines.add(line_idx)
            used_dets.add(det_idx)
            active[line_idx].add(detections[det_idx], time, index)
        # Eşleşmeyen aktif satırları kapat.
        still_active: list[_ActiveLine] = []
        for line_idx, line in enumerate(active):
            if line_idx in used_lines:
                still_active.append(line)
            else:
                line.end_time = time
                closed.append(line)
        active = still_active
        for det_idx, det in enumerate(detections):
            if det_idx in used_dets:
                continue
            active.append(
                _ActiveLine(det=det, start=time, last_seen_time=time, last_seen_index=index)
            )

    for line in active:
        line.end_time = min(duration, line.last_seen_time + step)
        closed.append(line)

    result: list[OcrLine] = []
    for line in closed:
        end = line.end_time if line.end_time is not None else line.last_seen_time + step
        start = max(0.0, min(line.start, duration))
        end = max(start, min(duration, end))
        dur = round(end - start, 3)
        text = " ".join(line.chosen_text.split())
        chars = len(text)
        confidence = line.mean_confidence
        if chars == 0 or dur <= 0:
            continue
        # Tek karelik kısa gürültüleri ele.
        if line.matches == 1 and dur < 0.6 and (chars <= 3 or (confidence is not None and confidence < 0.85)):
            continue
        if dur < 0.35 and chars <= 2:
            continue
        box = line.box_avg
        cps = round(chars / dur, 2) if dur > 0 else 0.0
        kind = classify_line_kind(box)
        result.append(
            OcrLine(
                id="ocr-pending",
                kind=kind,  # type: ignore[arg-type]
                text=text,
                start=round(start, 3),
                end=round(end, 3),
                duration=dur,
                chars=chars,
                cps=cps,
                confidence=round(confidence, 4) if confidence is not None else None,
                box=box,
                flags=flags_for_box(kind, box, chars, dur, cps, confidence),
                matched_words=0,
                spelling=[],
            )
        )

    result.sort(key=lambda item: (item.start, item.box.y if item.box else 0.0))
    for idx, item in enumerate(result, start=1):
        item.id = f"ocr-{idx}"
    return result


def run_ocr(
    src: Path,
    video,
    workdir: Path,
    settings: Settings,
    transcript_words: Optional[list[str]] = None,
) -> OcrResult:
    """Kareleri çıkarır, PaddleOCR ile okur ve satırları izler."""
    duration = float(video.duration)
    fps = min(settings.ocr_sample_fps, max(0.5, settings.ocr_max_frames / max(duration, 0.5)))
    fps = round(max(0.5, fps), 3)
    try:
        from paddleocr import PaddleOCR  # noqa: F401  # type: ignore
    except Exception:
        return OcrResult(
            status="unavailable",
            frames_analyzed=0,
            sample_fps=fps,
            detail=(
                "PaddleOCR bu ortamda kurulu değil; ekran yazıları, altyazı zamanlaması "
                "ve taşma ölçümleri tespit edilemedi."
            ),
        )
    try:
        try:
            engine = _create_engine(settings.ocr_lang)
        except Exception as exc:
            raise RuntimeError("PaddleOCR başlatılamadı") from exc
        frame_files = extract_ocr_frames(
            src,
            video,
            workdir,
            fps=fps,
            max_frames=settings.ocr_max_frames,
            target_width=720,
            settings=settings,
        )
        if not frame_files:
            return OcrResult(
                status="error",
                frames_analyzed=0,
                sample_fps=fps,
                detail="OCR için video karesi çıkarılamadı.",
            )
        frame_results: list[tuple[float, list[DetectedText]]] = []
        failed_frames = 0
        for frame in frame_files:
            try:
                detections = _run_engine(engine, frame.path, frame.width, frame.height)
            except Exception as exc:
                failed_frames += 1
                if failed_frames == 1:
                    logger.warning("OCR karesi okunamadı: %s", type(exc).__name__)
                detections = []
            frame_results.append((frame.time, detections))
        if failed_frames == len(frame_files):
            return OcrResult(
                status="error",
                frames_analyzed=0,
                sample_fps=fps,
                detail="PaddleOCR kareleri okuyamadı; ekran yazıları ve altyazı ölçümleri tespit edilemedi.",
            )
        lines = track_lines(frame_results, duration=duration, fps=fps)
        known_words = transcript_words or []
        for line in lines:
            hits: list[SpellingHit] = check_text(line.text, known_words) if line.kind == "caption" else []
            line.spelling = hits
            if hits and "spelling" not in line.flags:
                line.flags.append("spelling")
            if line.kind == "caption" and known_words:
                line.matched_words = _count_matched_words(line.text, known_words)
        detail = None
        if failed_frames:
            detail = (
                f"{failed_frames}/{len(frame_files)} kare OCR tarafından okunamadı; "
                "ölçümler kalan karelerden hesaplandı."
            )
        elif not lines:
            detail = "Karelerde okunabilir ekran yazısı veya altyazı bulunamadı."
        return OcrResult(
            status="ok",
            lines=lines,
            frames_analyzed=len(frame_files) - failed_frames,
            sample_fps=fps,
            detail=detail,
        )
    except Exception as exc:  # pragma: no cover - çalışma zamanı hatası
        logger.warning("OCR hattı başarısız: %s", type(exc).__name__)
        return OcrResult(
            status="error",
            frames_analyzed=0,
            sample_fps=fps,
            detail="Ekran yazıları okunamadı; altyazı ölçümleri tespit edilemedi.",
        )


def _count_matched_words(text: str, transcript_words: list[str]) -> int:
    caption_tokens = [normalize_tr(token) for token in tokenize_words(text)]
    spoken = [normalize_tr(token) for token in transcript_words]
    if not caption_tokens or not spoken:
        return 0
    spoken_set = Counter(spoken)
    return sum(min(count, spoken_set[token]) for token, count in Counter(caption_tokens).items())
