"""İçerik ölçümleri: ilk 3 saniye kancası, tekrar eden ifadeler, kapanış ve CTA.

Tüm skorlar ölçümlerden türetilir; yorum ve önceliklendirme yapay zekanın işidir.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Optional

from ..schemas import (
    AudioMetrics,
    ContentMetrics,
    EndingMetrics,
    Factor,
    HookMetrics,
    HookOverlay,
    OcrResult,
    RepeatedPhrase,
    SceneMetrics,
    Transcript,
    VisualMetrics,
)
from .spelling import normalize_tr, tokenize_words

QUESTION_WORDS = {
    "mi", "mı", "mu", "mü", "misin", "mısın", "musun", "müsün", "miydi", "mıydı",
    "nasıl", "neden", "niçin", "niye", "neler", "nedir", "kim", "kimdir", "hangi",
    "kaç", "nerede", "nereye", "nereden", "kimin", "hangisi",
}
_NUMBER_RE = re.compile(r"\d")
STOPWORDS = {
    "bir", "bu", "ve", "da", "de", "ki", "mi", "mı", "mu", "mü", "için", "ile", "çok",
    "daha", "en", "ne", "o", "şu", "ben", "sen", "biz", "siz", "onlar", "ama", "fakat",
    "ancak", "gibi", "kadar", "sonra", "önce", "her", "hiç", "ya", "veya", "yani", "işte",
    "değil", "var", "yok", "olan", "olarak", "ise", "diye", "böyle", "şöyle", "hepsi",
    "bütün", "kendi", "bana", "sana", "ona", "bize", "size", "onlara", "şimdi", "artık",
}

# Kapanış çağrısı (CTA) sezgisel kalıpları: normalize edilmiş kelime dizileri.
CTA_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    ("abone ol", ("abone", "ol")),
    ("abone olun", ("abone", "olun")),
    ("abone olmayı unutma", ("abone", "olmayı", "unutma")),
    ("abone olmayı unutmayın", ("abone", "olmayı", "unutmayın")),
    ("beğen", ("beğen",)),
    ("beğenmeyi unutma", ("beğenmeyi", "unutma")),
    ("beğenmeyi unutmayın", ("beğenmeyi", "unutmayın")),
    ("yorum yap", ("yorum", "yap")),
    ("yorumlara yaz", ("yorumlara", "yaz")),
    ("yorumlara yazın", ("yorumlara", "yazın")),
    ("yorumda buluşalım", ("yorumda", "buluşalım")),
    ("yorumlarda buluşalım", ("yorumlarda", "buluşalım")),
    ("kaydet", ("kaydet",)),
    ("kaydedin", ("kaydedin",)),
    ("paylaş", ("paylaş",)),
    ("paylaşın", ("paylaşın",)),
    ("takip et", ("takip", "et")),
    ("takip edin", ("takip", "edin")),
    ("takipte kal", ("takipte", "kal")),
    ("takipte kalın", ("takipte", "kalın")),
    ("kanala", ("kanala",)),
    ("linke tıkla", ("linke", "tıkla")),
    ("linke tıklayın", ("linke", "tıklayın")),
    ("indir", ("indir",)),
    ("indirin", ("indirin",)),
    ("sipariş ver", ("sipariş", "ver")),
    ("sipariş verin", ("sipariş", "verin")),
    ("deneyin", ("deneyin",)),
    ("dene", ("dene",)),
    ("kaçırma", ("kaçırma",)),
    ("kaçırmayın", ("kaçırmayın",)),
    ("devamı için", ("devamı", "için")),
]


def _first_three_words(transcript: Transcript) -> list[str]:
    if transcript.status != "ok":
        return []
    return sorted(transcript.words, key=lambda w: w.start)


def _hook_texts_in_window(ocr: OcrResult, start: float, end: float) -> list[HookOverlay]:
    overlays: list[HookOverlay] = []
    if ocr.status != "ok":
        return overlays
    for line in ocr.lines:
        if line.kind != "text" or line.chars < 3:
            continue
        if line.start < end and line.end > start:
            overlays.append(HookOverlay(start=line.start, end=min(end, max(line.end, line.start + 0.1)), text=line.text))
    overlays.sort(key=lambda item: item.start)
    return overlays


def build_hook_metrics(
    transcript: Transcript,
    ocr: OcrResult,
    scenes: SceneMetrics,
    visual: VisualMetrics,
    audio: AudioMetrics,
    duration: float,
) -> HookMetrics:
    """İlk 3 saniyedeki ölçülebilir kanca unsurlarını puanlar."""
    window = min(3.0, max(0.5, duration))
    words = _first_three_words(transcript)
    speech_onset = words[0].start if words else None
    first_words = " ".join(word.text for word in words[:8]).strip()
    hook_words = [word for word in words if word.start < window]
    hook_text_joined = " ".join(word.text for word in hook_words)
    overlays = _hook_texts_in_window(ocr, 0.0, window)
    overlay_text = " ".join(overlay.text for overlay in overlays)

    tokens = [normalize_tr(token) for token in tokenize_words(hook_text_joined)]
    overlay_tokens = [normalize_tr(token) for token in tokenize_words(overlay_text)]
    has_question = (
        "?" in hook_text_joined
        or "?" in overlay_text
        or any(token in QUESTION_WORDS for token in tokens + overlay_tokens)
    )
    has_number = bool(
        _NUMBER_RE.search(hook_text_joined) or _NUMBER_RE.search(overlay_text)
    )
    cuts_in_first_3s = sum(1 for cut in scenes.cuts if 0.05 < cut < window) if scenes.status == "ok" else 0

    motion_values: list[float] = []
    if visual.status == "ok":
        for frame in visual.frames:
            if frame.second < int(window + 0.999) and frame.motion is not None:
                motion_values.append(frame.motion)
    mean_motion = round(sum(motion_values) / len(motion_values), 4) if motion_values else None

    transcript_ok = transcript.status == "ok"
    ocr_ok = ocr.status == "ok"
    visual_ok = visual.status == "ok"
    scenes_ok = scenes.status == "ok"
    if not (transcript_ok or ocr_ok or visual_ok or scenes_ok):
        return HookMetrics(
            status="unavailable",
            score=0,
            detail="Kanca ölçümü için yeterli veri yok (konuşma, ekran yazısı ve görüntü ölçümleri kullanılamıyor).",
        )

    score = 40
    factors: list[Factor] = []

    def add(label: str, delta: int) -> None:
        nonlocal score
        score += delta
        if delta != 0:
            factors.append(Factor(label=label, delta=delta))

    if transcript_ok:
        if speech_onset is None:
            add("İlk 3 saniyede konuşma yok", -15)
        elif speech_onset <= 0.3:
            add(f"Konuşma {speech_onset:.2f}. saniyede başlıyor", 18)
        elif speech_onset <= 0.8:
            add(f"Konuşma {speech_onset:.2f}. saniyede başlıyor", 12)
        elif speech_onset <= 1.5:
            add(f"Konuşma {speech_onset:.2f}. saniyede başlıyor", 4)
        else:
            add(f"Konuşma geç başlıyor ({speech_onset:.2f}. saniye)", -8)
        count = len(hook_words)
        if count >= 8:
            add(f"İlk 3 saniyede {count} kelime var", 10)
        elif count >= 4:
            add(f"İlk 3 saniyede {count} kelime var", 6)
        elif count > 0:
            add(f"İlk 3 saniyede yalnızca {count} kelime var", 2)
        else:
            add("İlk 3 saniyede konuşma yok", -8)
        if has_question:
            source = "konuşmada" if ("?" in hook_text_joined or any(t in QUESTION_WORDS for t in tokens)) else "ekran yazısında"
            add(f"Soru {source}", 10)
        if has_number:
            add("Rakam kancası var", 6)
    elif ocr_ok:
        if has_question:
            add("Ekran yazısında soru var", 10)
        if has_number:
            add("Ekran yazısında rakam var", 6)

    if ocr_ok:
        if overlays:
            add("İlk 3 saniyede ekran yazısı var", 10)
        else:
            add("İlk 3 saniyede ekran yazısı yok", -3)

    if scenes_ok:
        if cuts_in_first_3s >= 2:
            add(f"İlk 3 saniyede {cuts_in_first_3s} sahne kesmesi var", 8)
        elif cuts_in_first_3s == 1:
            add("İlk 3 saniyede 1 sahne kesmesi var", 5)
        else:
            add("İlk 3 saniyede sahne kesmesi yok", -4)

    if mean_motion is not None:
        if mean_motion >= 0.05:
            add("İlk saniyelerde hareketli görüntü", 8)
        elif mean_motion >= 0.015:
            add("İlk saniyelerde orta düzey hareket", 4)
        elif mean_motion < 0.004:
            add("İlk saniyelerde görüntü durağan", -6)

    score = max(0, min(100, score))
    return HookMetrics(
        status="ok",
        score=score,
        speech_onset=round(speech_onset, 3) if speech_onset is not None else None,
        first_words=first_words,
        word_count=len(hook_words),
        has_question=has_question,
        has_number=has_number,
        text_overlays=overlays,
        cuts_in_first_3s=cuts_in_first_3s,
        mean_motion=mean_motion,
        factors=factors,
        detail=(
            "Kanca puanı ölçümlerden hesaplanır: konuşma başlangıcı, ilk 3 saniyedeki kelime sayısı, "
            "soru/rakam varlığı, ekran yazısı, sahne kesmesi ve görüntü hareketi."
        ),
    )


def find_repeated_phrases(transcript: Transcript) -> list[RepeatedPhrase]:
    if transcript.status != "ok" or len(transcript.words) < 4:
        return []
    words = sorted(transcript.words, key=lambda w: w.start)
    token_rows: list[tuple[str, float]] = []
    for word in words:
        for token in tokenize_words(word.text):
            token_rows.append((normalize_tr(token), word.start))
    tokens = [token for token, _ in token_rows]
    candidates: list[tuple[str, tuple[str, ...], int, list[float]]] = []
    for n in (4, 3, 2):
        counts: dict[tuple[str, ...], list[int]] = {}
        for i in range(0, len(tokens) - n + 1):
            key = tuple(tokens[i : i + n])
            if all(tok in STOPWORDS for tok in key):
                continue
            if any(len(tok) <= 1 for tok in key):
                continue
            counts.setdefault(key, []).append(i)
        for key, positions in counts.items():
            if len(positions) < 3:
                continue
            phrase = " ".join(key)
            if len(phrase.replace(" ", "")) < 7:
                continue
            seconds = [round(token_rows[pos][1], 2) for pos in positions]
            candidates.append((phrase, key, len(positions), seconds))
    candidates.sort(key=lambda item: (-len(item[1]), -item[2], item[0]))
    selected: list[RepeatedPhrase] = []
    selected_keys: list[tuple[tuple[str, ...], int]] = []
    for phrase, key, count, seconds in candidates:
        # Daha uzun (veya eşit uzunlukta) ve en az aynı sıklıkta tekrar eden bir kalıbın
        # içinde kalan kısa kalıpları atla; örn. "her sabah bir" varsa "sabah bir"i atla.
        contained = False
        for existing_key, existing_count in selected_keys:
            if existing_count < count or len(existing_key) < len(key):
                continue
            n = len(key)
            if any(existing_key[j : j + n] == key for j in range(len(existing_key) - n + 1)):
                contained = True
                break
        if contained:
            continue
        selected.append(RepeatedPhrase(phrase=phrase, count=count, seconds=seconds[:10]))
        selected_keys.append((key, count))
        if len(selected) >= 6:
            break
    return selected


def _ending_window(duration: float) -> tuple[float, float]:
    start = max(0.0, duration - max(3.5, min(5.0, duration * 0.18)))
    return start, duration


def detect_cta(text: str) -> list[str]:
    """Metin içinde geçen kapanış çağrısı kalıplarını döndürür."""
    tokens = [normalize_tr(token) for token in tokenize_words(text)]
    found: list[str] = []
    for label, pattern in CTA_PATTERNS:
        n = len(pattern)
        for i in range(0, len(tokens) - n + 1):
            if tuple(tokens[i : i + n]) == pattern:
                if label not in found:
                    found.append(label)
                break
    # Tek başına "yorum", "abone" gibi kelimeler ve ekli biçimleri de çağrı sayılır
    # (ör. "beğenmeyi", "kaydetmeyi", "paylaşırsanız").
    if any(tok == "yorum" or tok.startswith("yorum") for tok in tokens) and not any(
        "yorum" in label for label in found
    ):
        found.append("yorum")
    if any(tok.startswith("abone") for tok in tokens) and not any("abone" in label for label in found):
        found.append("abone")
    stem_fallbacks = [
        ("beğen", ("beğen",)),
        ("kaydet", ("kaydet",)),
        ("paylaş", ("paylaş", "paylaşırsan", "paylaşın")),
        ("takip", ("takip",)),
        ("indir", ("indir",)),
    ]
    for label, prefixes in stem_fallbacks:
        if any(any(tok.startswith(prefix) for prefix in prefixes) for tok in tokens):
            if not any(label in existing for existing in found):
                found.append(label)
    return found


def build_ending_metrics(
    transcript: Transcript,
    ocr: OcrResult,
    audio: AudioMetrics,
    duration: float,
) -> EndingMetrics:
    start, end = _ending_window(duration)
    transcript_ok = transcript.status == "ok"
    ocr_ok = ocr.status == "ok"
    if not (transcript_ok or ocr_ok):
        return EndingMetrics(
            status="unavailable",
            detail="Konuşma metni ve ekran yazıları olmadığı için kapanış ve CTA tespit edilemedi.",
        )
    words = sorted(transcript.words, key=lambda w: w.start) if transcript_ok else []
    ending_words = [w for w in words if w.end > start]
    last_words = " ".join(w.text for w in words[-10:]).strip()
    text_parts = [" ".join(w.text for w in ending_words), last_words]
    if ocr_ok:
        for line in ocr.lines:
            if line.end > start:
                text_parts.append(line.text)
    cta = detect_cta(" ".join(text_parts))
    trailing = 0.0
    if audio.status == "ok":
        for seg in audio.silence_segments:
            if seg.end >= duration - 0.2 and seg.start > duration * 0.5:
                trailing = round(duration - seg.start, 2)
                break
    return EndingMetrics(
        status="ok",
        cta_detected=bool(cta),
        cta_phrases=cta,
        last_words=last_words,
        mean_interest=None,
        trailing_silence_seconds=trailing,
        detail=(
            "Kapanış çağrısı, videonun son bölümündeki konuşma ve ekran yazılarında anahtar "
            "kalıplar aranarak sezgisel olarak tespit edilir."
        ),
    )


def build_content_metrics(
    transcript: Transcript,
    ocr: OcrResult,
    audio: AudioMetrics,
    duration: float,
) -> ContentMetrics:
    ending = build_ending_metrics(transcript, ocr, audio, duration)
    if transcript.status != "ok":
        return ContentMetrics(
            status="unavailable",
            word_count=0,
            repeated_phrases=[],
            ending=ending,
            detail="Konuşma metni olmadığı için tekrar eden ifadeler ve sözlü içerik tespit edilemedi.",
        )
    repeated = find_repeated_phrases(transcript)
    detail = None
    if not transcript.words:
        detail = "Videoda konuşma bulunamadı; tekrar eden ifade ölçülemedi."
    return ContentMetrics(
        status="ok",
        word_count=len(transcript.words),
        repeated_phrases=repeated,
        ending=ending,
        detail=detail,
    )
