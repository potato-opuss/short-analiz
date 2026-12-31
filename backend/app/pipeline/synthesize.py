"""Ölçümlerden ilgi eğrisi, sorunlar, puan ve öncelikli düzeltmeleri türetir.

Bu modül yalnızca kodla ölçülebilen verileri kullanır. Yapay zekâ yorumu
`result.ai` alanında ayrı tutulur ve genel puanı değiştirmez.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Any, Iterable, Optional

from ..schemas import (
    AnalysisResult,
    Factor,
    InterestPoint,
    Issue,
    IssueCategory,
    OverallScore,
    PriorityFix,
    Severity,
    SilenceSegment,
    SubScore,
)

DEFAULT_THRESHOLD = 42
BASE_SCORE = 54

SEVERITY_LABEL = {
    "critical": "Kritik",
    "high": "Yüksek",
    "medium": "Orta",
    "low": "Düşük",
}
SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}

CATEGORY_WEIGHTS: dict[str, float] = {
    "hook": 25.0,
    "pacing": 20.0,
    "audio": 15.0,
    "subtitle": 15.0,
    "visual": 10.0,
    "content": 15.0,
}
CATEGORY_LABELS = {
    "hook": "Kanca",
    "pacing": "Tempo",
    "audio": "Ses",
    "subtitle": "Altyazı",
    "visual": "Görüntü",
    "content": "İçerik",
}

# Öncelikli düzeltme başlıkları: sorun başlığı anahtar kelimelerine göre eşlenir.
FIX_TITLES: list[tuple[tuple[str, ...], str]] = [
    (("kanca",), "İlk 3 saniyeyi güçlü bir kancayla yeniden kurgula"),
    (("konuşma geç",), "Konuşmayı ilk saniyeye çek"),
    (("arayüz",), "Altyazıyı ve ekran yazılarını güvenli alana taşı"),
    (("okunamayacak kadar hızlı", "çok kısa görünüyor", "satırları çok uzun"), "Altyazıları kısalt ve okunabilir hızda göster"),
    (("gerisinde", "önce görünüyor"), "Altyazıyı konuşmayla senkronla"),
    (("yazım",), "Altyazıdaki yazım hatalarını düzelt"),
    (("altyazı yok",), "Konuşmaya altyazı ekle"),
    (("düşük güven",), "Altyazıların kontrastını ve punto boyutunu artır"),
    (("dolgu",), "Dolgu kelimeleri kurguda kes"),
    (("müzik",), "Müziği konuşmanın altına çek"),
    (("tepe",), "Ses seviyesini -14 LUFS'a normalize et, tepeyi sınırla"),
    (("ses seviyesi",), "Ses seviyesini -14 LUFS'a normalize et"),
    (("sessizlikle bitiyor",), "Sondaki sessizliği kes"),
    (("sessizlik", "ağır tempoda", "çok hızlı"), "Duraksama ve konuşma temposunu düzenle"),
    (("tek çekim", "değişmeyen", "sahne kesmesi yok"), "Durgun kadrajı sahne değişimleriyle kır"),
    (("kesmeler çok sık",), "Kesme sıklığını azalt"),
    (("bulanık",), "Odak ve netliği düzelt"),
    (("karanlık", "pozlanmış"), "Işık dengesini düzelt"),
    (("kadraj",), "Özneyi güvenli kadraj alanında tut"),
    (("9:16", "dikey değil"), "Videoyu 9:16 dikey formata uyarla"),
    (("tekrar eden",), "Tekrar eden ifadeleri çıkar"),
    (("çağrı",), "Kapanışa net bir çağrı ekle"),
]


def fnum(value: Optional[float], digits: int = 1, unit: str = "") -> str:
    """Türkçe ondalık virgüllü sayı biçimi; değer yoksa 'tespit edilemedi'."""
    if value is None:
        return "tespit edilemedi"
    text = f"{value:.{digits}f}".replace(".", ",")
    return f"{text}{unit}"


def fsec(value: float) -> str:
    return f"{value:.1f}".replace(".", ",") + " sn"


def derive_state(score: int, second: int, flags: list[str], threshold: int = DEFAULT_THRESHOLD) -> str:
    """frontend/lib/interest.ts içindeki deriveState ile birebir aynı kural."""
    if second <= 1 and score >= threshold:
        return "curious"
    if score >= 86:
        return "laughing"
    if score >= 70:
        return "enjoying"
    if score >= 58:
        return "neutral"
    if "confusion" in flags:
        return "confused"
    if "anger" in flags:
        return "angry"
    return "bored"


def compute_skip_second(curve: list[InterestPoint], threshold: int = DEFAULT_THRESHOLD) -> Optional[int]:
    ordered = sorted(curve, key=lambda p: p.second)
    for prev, current in zip(ordered, ordered[1:]):
        if prev.second + 1 != current.second:
            continue
        if current.score < threshold and prev.score < threshold:
            return current.second
    return None


def _group_seconds(seconds: Iterable[int], max_gap: int = 0) -> list[tuple[int, int]]:
    items = sorted(set(int(s) for s in seconds))
    if not items:
        return []
    groups: list[tuple[int, int]] = []
    start = prev = items[0]
    for value in items[1:]:
        if value <= prev + 1 + max_gap:
            prev = value
        else:
            groups.append((start, prev))
            start = prev = value
    groups.append((start, prev))
    return groups


def _overlap(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    return max(0.0, min(a_end, b_end) - max(a_start, b_start))


# ---------------------------------------------------------------------------
# İlgi eğrisi
# ---------------------------------------------------------------------------


def _words_by_second(words: list[Any], total_seconds: int) -> dict[int, list[Any]]:
    buckets: dict[int, list[Any]] = {second: [] for second in range(total_seconds)}
    for word in words:
        start = max(0, int(word.start))
        end = max(start, int(min(word.end - 1e-6, total_seconds - 1)))
        for second in range(start, end + 1):
            if second in buckets:
                buckets[second].append(word)
    return buckets


def _ocr_lines_by_second(lines: list[Any], total_seconds: int) -> dict[int, list[Any]]:
    buckets: dict[int, list[Any]] = {second: [] for second in range(total_seconds)}
    for line in lines:
        start = max(0, int(line.start))
        end = max(start, int(math.ceil(line.end - 1e-6)) - 1)
        end = min(total_seconds - 1, end)
        for second in range(start, end + 1):
            if line.end > second and line.start < second + 1:
                buckets[second].append(line)
    return buckets


def build_interest_curve(result: AnalysisResult, threshold: int = DEFAULT_THRESHOLD) -> list[InterestPoint]:
    duration = max(0.5, float(result.duration))
    total_seconds = max(1, int(math.ceil(duration - 1e-6)))
    audio = result.audio
    transcript = result.transcript
    ocr = result.ocr
    scenes = result.scenes
    visual = result.visual
    hook = result.hook
    content = result.content

    words = sorted(transcript.words, key=lambda w: w.start) if transcript.status == "ok" else []
    words_by_second = _words_by_second(words, total_seconds)
    lines_by_second = _ocr_lines_by_second(ocr.lines, total_seconds) if ocr.status == "ok" else {}
    frame_by_second = {frame.second: frame for frame in visual.frames} if visual.status == "ok" else {}
    fillers = audio.fillers if audio.status == "ok" else []
    fillers_by_second: dict[int, list[str]] = {}
    for filler in fillers:
        for stamp in filler.seconds:
            fillers_by_second.setdefault(max(0, int(stamp)), []).append(filler.word)
    # Dolgu kelimeleri ikinci sınırının hemen altına düşebilir; komşu saniyeye de yaz.
    fillers_adjacent: dict[int, list[str]] = {}
    for second, names in fillers_by_second.items():
        for target in (second, min(total_seconds - 1, second + 1)):
            fillers_adjacent.setdefault(target, []).extend(names)

    latency_samples = result.subtitles.latency.samples if result.subtitles.latency.status == "ok" else []
    late_by_second: dict[int, list[Any]] = {}
    for sample in latency_samples:
        late_by_second.setdefault(max(0, min(total_seconds - 1, int(sample.spoken_at))), []).append(sample)
    late_by_second_adjacent: dict[int, list[Any]] = {}
    for second, samples in late_by_second.items():
        for target in (second, min(total_seconds - 1, second + 1)):
            late_by_second_adjacent.setdefault(target, []).extend(samples)

    cuts_by_second: dict[int, list[float]] = {}
    if scenes.status == "ok":
        for cut in scenes.cuts:
            second = max(0, min(total_seconds - 1, int(cut)))
            cuts_by_second.setdefault(second, []).append(cut)

    static_by_second: dict[int, SilenceSegment] = {}
    for seg in scenes.static_segments if scenes.status == "ok" else []:
        for second in range(max(0, int(seg.start)), min(total_seconds, int(math.ceil(seg.end)))):
            if _overlap(seg.start, seg.end, second, second + 1.0) >= 0.5:
                static_by_second[second] = seg

    music = audio.music_balance
    music_too_loud = audio.status == "ok" and music.status == "estimated" and music.verdict == "too_loud"
    loudness_high = audio.status == "ok" and audio.integrated_lufs is not None and audio.integrated_lufs > -11.0
    loudness_low = audio.status == "ok" and audio.integrated_lufs is not None and audio.integrated_lufs < -20.0
    peak_risk = audio.status == "ok" and audio.true_peak_db is not None and audio.true_peak_db > -1.0

    ending_window_start = max(0.0, duration - max(3.5, min(5.0, duration * 0.18)))
    repeated = content.repeated_phrases if content.status == "ok" else []
    repeated_hits: dict[int, list[tuple[str, int]]] = {}
    for phrase in repeated:
        for occurrence, stamp in enumerate(phrase.seconds):
            if occurrence >= 2:  # ilk iki kullanım doğal; sonraki tekrarlar cezalanır
                second = max(0, min(total_seconds - 1, int(stamp)))
                repeated_hits.setdefault(second, []).append((phrase.phrase, occurrence + 1))

    points: list[InterestPoint] = []
    for second in range(total_seconds):
        factors: list[Factor] = []
        flags: list[str] = []
        confusion = False
        anger = False

        def add(label: str, delta: int) -> None:
            nonlocal factors
            if delta != 0:
                factors.append(Factor(label=label, delta=delta))

        # 1) Kanca: ilk iki saniyeye kanca ölçümünün katkısını yay.
        if hook.status == "ok" and second <= 1:
            weight = 0.4 if second == 0 else 0.25
            for factor in hook.factors:
                scaled = int(round(factor.delta * weight))
                if scaled != 0:
                    add(factor.label, scaled)

        # 2) Konuşma: yerel tempo ve dolgu kelimeler.
        if transcript.status == "ok" and words:
            local_words = words_by_second.get(second, [])
            local_wpm = len(local_words) * 60
            if second <= 2 and len(local_words) >= 4:
                add(f"İlk saniyelerde akıcı konuşma ({local_wpm} kelime/dk)", 2)
            if local_wpm > 260:
                add(f"Çok hızlı konuşma ({local_wpm} kelime/dk)", -4)
                anger = True
            elif local_wpm > 210:
                add(f"Hızlı konuşma ({local_wpm} kelime/dk)", -2)
            elif local_words and local_wpm < 40 and second >= 2:
                add("Yavaş konuşma temposu", -2)
            filler_names = fillers_adjacent.get(second, [])
            if filler_names:
                counts = Counter(filler_names)
                sample = ", ".join(f"'{name}'" for name in list(counts)[:2])
                add(f"Gereksiz dolgu kelime: {sample}", -3 * min(2, len(filler_names)))
                if len(filler_names) >= 2 or sum(counts.values()) >= 3:
                    anger = True

        # 3) Sessizlikler.
        if audio.status == "ok":
            for seg in audio.silence_segments:
                overlap = _overlap(seg.start, seg.end, float(second), second + 1.0)
                if overlap >= 0.85:
                    if seg.duration >= 2.0:
                        add(f"Duraksama 2 saniyeyi aştı ({fsec(seg.duration)})", -12)
                    else:
                        add(f"Uzun duraksama ({fsec(seg.duration)})", -9)
                elif overlap >= 0.35:
                    add("Duraksama uzuyor", -4)

        # 4) Görüntü: netlik, ışık, durgunluk, kadraj.
        frame = frame_by_second.get(second)
        if frame is not None:
            if frame.blurry:
                add(f"Görüntü bulanık (netlik {fnum(frame.sharpness, 0)})", -5)
            if frame.dark:
                add(f"Görüntü çok karanlık (parlaklık {fnum(frame.brightness, 2)})", -5)
            if frame.overexposed:
                add("Görüntü aşırı pozlanmış", -4)
            if frame.framing_ok is False:
                add("Özne kadraj kenarına yakın", -3)
        if second in static_by_second:
            seg = static_by_second[second]
            add(f"Görüntü {fsec(seg.duration)} değişmiyor", -5)
        for cut in cuts_by_second.get(second, []):
            add(f"Sahne kesmesi ({fsec(cut)})", 5)
            break

        # 5) Altyazı / ekran yazıları.
        for line in lines_by_second.get(second, []):
            if line.kind == "caption":
                if "under_ui" in line.flags:
                    add("Altyazı arayüz alanına taşıyor", -8)
                    confusion = True
                if "edge_overflow" in line.flags:
                    add("Altyazı ekran kenarından taşıyor", -6)
                    confusion = True
                if line.cps > 25.0:
                    add(f"Okuma hızı {fnum(line.cps, 1)} karakter/sn", -6)
                    confusion = True
                elif line.cps > 21.0:
                    add(f"Okuma hızı sınırda ({fnum(line.cps, 1)} karakter/sn)", -3)
                if line.chars > 42:
                    add(f"Altyazı çok uzun ({line.chars} karakter)", -4)
                if "too_short" in line.flags:
                    add("Altyazı çok kısa süre görünüyor", -3)
                if line.spelling:
                    hit = line.spelling[0]
                    add(f"Yazım hatası: '{hit.wrong}' → '{hit.suggestion}'", -3)
                    confusion = True
                if "low_confidence" in line.flags:
                    add("Düşük OCR güveni", -2)
            else:
                if "under_ui" in line.flags:
                    add("Ekran yazısı arayüz alanının altında", -6)
                    confusion = True
                if "edge_overflow" in line.flags:
                    add("Ekran yazısı kenardan taşıyor", -6)
                    confusion = True
                if "too_fast" in line.flags:
                    add(f"Ekran yazısı çok hızlı değişiyor ({fnum(line.cps, 1)} karakter/sn)", -3)

        # 6) Altyazı gecikmesi (kelime bazlı).
        for sample in late_by_second_adjacent.get(second, []):
            if sample.lag_ms > 600:
                add(f"Altyazı konuşmanın {sample.lag_ms} ms gerisinde", -6)
                confusion = True
            elif sample.lag_ms > 300:
                add(f"Altyazı {sample.lag_ms} ms geç görünüyor", -3)
            elif sample.lag_ms < -700:
                add(f"Altyazı konuşmadan {abs(sample.lag_ms)} ms önce görünüyor", -2)

        # 7) Ses: yükseklik, tepe, müzik dengesi (konuşma veya genel saniyelerde).
        if audio.status == "ok" and (not words or words_by_second.get(second)):
            if loudness_low:
                add("Ses seviyesi düşük", -2)
            if loudness_high:
                add("Ses seviyesi çok yüksek", -2)
            if peak_risk:
                add("Ses tepe seviyesi sınırı aşıyor", -3)
            if music_too_loud:
                ratio = abs(music.music_ratio_db or 0.0)
                add(f"Müzik yatağı konuşmayla yarışıyor ({fnum(ratio, 1)} dB)", -4)
                anger = True

        # 8) Tekrar eden ifadeler.
        for phrase, occurrence in repeated_hits.get(second, []):
            add(f"Tekrar eden ifade: '{phrase}' ({occurrence}. kez)", -4)

        # 9) Kapanış.
        if second >= int(math.ceil(ending_window_start)) and content.ending.status == "ok":
            if content.ending.cta_detected:
                add("Kapanışta net çağrı var", 4)
            else:
                add("Kapanışta çağrı yok", -2)

        if not factors:
            factors = [Factor(label="Akışta belirgin sorun yok", delta=2)]

        score = BASE_SCORE + sum(factor.delta for factor in factors)
        score = max(5, min(98, int(round(score))))
        if confusion:
            flags.append("confusion")
        if anger:
            flags.append("anger")
        points.append(
            InterestPoint(
                second=second,
                start=float(second),
                end=float(second + 1),
                score=score,
                state=derive_state(score, second, flags, threshold),  # type: ignore[arg-type]
                flags=flags,  # type: ignore[arg-type]
                factors=factors,
                reasons=[
                    f"{factor.label} ({'+' if factor.delta >= 0 else ''}{factor.delta})"
                    for factor in factors
                ],
            )
        )
    return points


# ---------------------------------------------------------------------------
# Sorunlar
# ---------------------------------------------------------------------------


class IssueCollector:
    def __init__(self, duration: float):
        self.duration = max(0.5, duration)
        self.items: list[Issue] = []
        self.counters: Counter = Counter()

    def add(
        self,
        category: IssueCategory,
        title: str,
        start: float,
        end: float,
        severity: Severity,
        what: str,
        why: str,
        how_to_fix: str,
        evidence: str,
    ) -> None:
        self.counters[category] += 1
        start_c = max(0.0, min(self.duration, float(start)))
        end_c = max(start_c + 0.01, min(self.duration, float(end)))
        self.items.append(
            Issue(
                id=f"{category}-{self.counters[category]}",
                category=category,
                title=title,
                start=round(start_c, 2),
                end=round(end_c, 2),
                severity=severity,
                severity_label=SEVERITY_LABEL[severity],
                what=what,
                why=why,
                how_to_fix=how_to_fix,
                evidence=evidence,
                source="measurement",
            )
        )


def _group_lines(lines: list[Any], predicate) -> list[tuple[float, float, list[Any]]]:
    flagged = sorted((line for line in lines if predicate(line)), key=lambda l: (l.start, l.end))
    groups: list[tuple[float, float, list[Any]]] = []
    for line in flagged:
        if groups and line.start <= groups[-1][1] + 0.9:
            start, end, items = groups[-1]
            groups[-1] = (start, max(end, line.end), items + [line])
        else:
            groups.append((line.start, line.end, [line]))
    return groups


def _samples_text(lines: list[Any], limit: int = 2, max_chars: int = 44) -> str:
    parts = []
    for line in lines[:limit]:
        text = line.text if len(line.text) <= max_chars else line.text[: max_chars - 1] + "…"
        parts.append(f"'{text}' ({fsec(line.start)}–{fsec(line.end)})")
    return "; ".join(parts)


def _line_evidence(lines: list[Any], limit: int = 4) -> str:
    parts = []
    for line in lines[:limit]:
        extra = f"cps {fnum(line.cps, 1)}" if line.kind == "caption" else "ekran yazısı"
        parts.append(f"{line.id}: {fsec(line.start)}–{fsec(line.end)}, {extra}")
    if len(lines) > limit:
        parts.append(f"+{len(lines) - limit} satır")
    return "; ".join(parts)


def collect_issues(result: AnalysisResult) -> list[Issue]:
    duration = max(0.5, float(result.duration))
    c = IssueCollector(duration)
    hook = result.hook
    transcript = result.transcript
    ocr = result.ocr
    subtitles = result.subtitles
    audio = result.audio
    scenes = result.scenes
    visual = result.visual
    content = result.content
    video = result.video

    # ----------------------------- Kanca -----------------------------
    if hook.status == "ok":
        if hook.score < 55:
            severity: Severity = "high" if hook.score < 35 else "medium"
            onset = f"{fnum(hook.speech_onset, 2)}. saniye" if hook.speech_onset is not None else "konuşma yok"
            c.add(
                "hook",
                "İlk 3 saniye kancası zayıf",
                0,
                min(3.0, duration),
                severity,
                (
                    f"İlk 3 saniyenin kanca puanı {hook.score}/100. Konuşma başlangıcı: {onset}; "
                    f"ilk 3 saniyede {hook.word_count} kelime, {hook.cuts_in_first_3s} sahne kesmesi, "
                    f"{len(hook.text_overlays)} ekran yazısı var."
                ),
                (
                    "Kısa videoda izleyici ilk 3 saniyede kalıp kalmayacağına karar verir. Yavaş başlangıç, "
                    "düşük görsel hareket ve zayıf bir açılış cümlesi kaydırmayı hızlandırır."
                ),
                (
                    "Videoya doğrudan bir soru, iddia veya sonucun en çarpıcı karesiyle başla. İlk cümleyi "
                    "0,5 saniyede söyle; ilk 3 saniyede en az bir sahne değişimi veya hareket, ekranda büyük "
                    "ve kısa bir başlık kullan. Açılıştaki boşluğu ve nefesi kurguda kes."
                ),
                (
                    f"Kanca puanı {hook.score}; konuşma başlangıcı {onset}; ilk 3 sn kelime {hook.word_count}; "
                    f"soru {hook.has_question}; rakam {hook.has_number}; kesme {hook.cuts_in_first_3s}; "
                    f"ortalama hareket {fnum(hook.mean_motion, 3)}."
                ),
            )
        if hook.speech_onset is not None and hook.speech_onset > 1.0:
            c.add(
                "hook",
                "Konuşma geç başlıyor",
                0,
                min(hook.speech_onset + 0.2, duration),
                "high" if hook.speech_onset > 2.0 else "medium",
                (
                    f"İlk kelime {fnum(hook.speech_onset, 2)}. saniyede geliyor; ilk "
                    f"{fnum(hook.speech_onset, 2)} saniyede konuşma yok."
                ),
                (
                    "Kısa videolarda sesin gecikmesi, izleyicinin ilk karede ne izleyeceğini anlamamasına yol açar; "
                    "boşluğu sessizlik veya hazırlık görüntüsüyle geçirmek kaydırmayı tetikler."
                ),
                (
                    "Kurguyu ilk kelimenin başında başlat; açılıştaki nefes, hazırlık ve giriş cümlelerini kes. "
                    "Konuşma başlamadan önce bir saniyeden kısa bir görsel kanca (hareketli görüntü veya başlık) kullan."
                ),
                f"İlk kelimenin başlangıcı {fnum(hook.speech_onset, 2)} sn (faster-whisper kelime zaman damgası).",
            )

    # ----------------------------- Altyazı -----------------------------
    if ocr.status == "ok":
        all_lines = list(ocr.lines)
        captions = [line for line in all_lines if line.kind == "caption"]

        if transcript.status == "ok" and transcript.words and subtitles.caption_count == 0:
            c.add(
                "subtitle",
                "Konuşma var ama altyazı yok",
                0,
                duration,
                "high" if duration >= 10 else "medium",
                (
                    f"{len(transcript.words)} kelimelik konuşma var; ekranın alt bölgesinde altyazı satırı bulunamadı. "
                    "Videoda yalnızca üst/orta bölgede ekran yazısı var veya hiç yazı yok."
                ),
                (
                    "Sessiz izleyenler ve sesi kısık izleyenler videoyu takip edemez. Altyazısız videolar "
                    "hem erişilebilirlik hem de izlenme süresi açısından dezavantajlıdır."
                ),
                (
                    "Konuşmayı kelime zamanlamasıyla ekranın alt-orta bölgesine, alt butonların üstünde kalacak "
                    "şekilde altyazıla. Satırları 38-42 karakteri geçmeyecek şekilde böl ve konuşma hızına senkronla."
                ),
                f"Transkriptte {len(transcript.words)} kelime; OCR {len(ocr.lines)} satır buldu, altyazı bölgesinde 0 satır.",
            )

        under_ui = _group_lines(all_lines, lambda l: "under_ui" in l.flags)
        for start, end, lines in under_ui[:2]:
            has_caption = any(line.kind == "caption" for line in lines)
            c.add(
                "subtitle",
                "Altyazı arayüz alanına taşıyor" if has_caption else "Ekran yazısı arayüz alanının altında",
                start,
                end,
                "high" if has_caption else "medium",
                (
                    f"{len(lines)} satır arayüz güvenli alanının dışında: {_samples_text(lines)}."
                ),
                (
                    "Alt butonlar, başlık ve sağdaki etkileşim ikonları yazının bir kısmını kapatır. İzleyici "
                    "okuyamadığı veya yanlış okuduğu için videodan kopar."
                ),
                (
                    "Altyazıyı alt kenardan en az %13 yukarıda tut (alt buton çizgisinin üstünde); sağdaki ikon "
                    "sütununu boş bırak; uzun satırı iki kısa satıra böl ve metni yatayda ortala."
                ),
                _line_evidence(lines),
            )

        edge = _group_lines(all_lines, lambda l: "edge_overflow" in l.flags)
        for start, end, lines in edge[:2]:
            c.add(
                "subtitle" if any(line.kind == "caption" for line in lines) else "visual",
                "Yazı ekran kenarından taşıyor",
                start,
                end,
                "medium",
                f"{len(lines)} satır ekran kenarına değiyor veya taşıyor: {_samples_text(lines)}.",
                (
                    "Kenara dayanan yazı kırpılır ve okunmaz. Özellikle dikey videolarda kenar payı bırakılmayan "
                    "uzun başlıklar ilk bakışta dağınık görünür."
                ),
                (
                    "Metni kenarlardan en az %5 içeride tut; punto büyütmek yerine satırı kısalt veya iki satıra böl. "
                    "Otomatik satır sonu kullanıyorsan kenar boşluğunu artır."
                ),
                _line_evidence(lines),
            )

        fast_groups = _group_lines(captions, lambda l: "too_fast" in l.flags)
        for start, end, lines in fast_groups[:2]:
            max_cps = max(line.cps for line in lines)
            c.add(
                "subtitle",
                "Altyazı okunamayacak kadar hızlı",
                start,
                end,
                "high" if max_cps > 28 else "medium",
                (
                    f"{len(lines)} altyazı satırı 21 karakter/sn üzerinde; en yükseği {fnum(max_cps, 1)} karakter/sn: "
                    f"{_samples_text(lines)}."
                ),
                (
                    "Bir saniyede 21 karakterin üzerini okumak çoğu izleyici için zordur; altyazı bitmeden görüntü "
                    "değişir ve izleyici hem dinlemek hem okumak arasında sıkışır."
                ),
                (
                    "Uzun cümleleri 2-3 kısa altyazıya böl; her satırı en fazla 38-42 karakter ve 21 karakter/sn "
                    "altında tut. Kelimeleri konuşma zamanına yay; gerekirse cümleyi kısalt."
                ),
                f"Okuma hızı eşiği 21 karakter/sn (OCR saniyede {fnum(ocr.sample_fps or None, 1)} kare örnekledi). "
                + _line_evidence(lines),
            )

        long_groups = _group_lines(captions, lambda l: "too_long" in l.flags)
        for start, end, lines in long_groups[:1]:
            longest = max(line.chars for line in lines)
            c.add(
                "subtitle",
                "Altyazı satırları çok uzun",
                start,
                end,
                "medium",
                f"{len(lines)} altyazı satırı 42 karakteri aşıyor; en uzunu {longest} karakter: {_samples_text(lines)}.",
                (
                    "Uzun altyazı satırı küçük yazı veya iki satıra sıkışma demektir; izleyici tek bakışta "
                    "okuyamaz, gözü ekranda çok kalır ve görüntüyü kaçırır."
                ),
                (
                    "Her altyazıyı en fazla iki satır ve 38-42 karakterle sınırla. Cümleyi anlam birimlerinden böl; "
                    "satır sonlarını anlamı bozmayacak şekilde yerleştir."
                ),
                f"Satır uzunluğu eşiği 42 karakter. " + _line_evidence(lines),
            )

        short_groups = _group_lines(captions, lambda l: "too_short" in l.flags)
        for start, end, lines in short_groups[:1]:
            c.add(
                "subtitle",
                "Bazı altyazılar çok kısa görünüyor",
                start,
                end,
                "low",
                (
                    f"{len(lines)} altyazı satırı 0,8 saniyeden kısa süre ekranda kalıyor: "
                    f"{_samples_text(lines)}."
                ),
                (
                    "Kısa süre görünen altyazı okunmadan kaybolur; hızlı kesme veya yanlış zamanlama izlenimini "
                    "güçlendirir."
                ),
                (
                    "Altyazı ekran süresini en az 0,8-1,2 saniyeye çıkar; çok kısa kelimeleri önceki/sonraki "
                    "satırla birleştir veya konuşma temposunu biraz yavaşlat."
                ),
                _line_evidence(lines),
            )

        low_conf = _group_lines(captions, lambda l: "low_confidence" in l.flags)
        for start, end, lines in low_conf[:1]:
            c.add(
                "subtitle",
                "Bazı altyazılar düşük güvenle okundu",
                start,
                end,
                "low",
                f"{len(lines)} altyazı satırında OCR güveni 0,60'ın altında: {_samples_text(lines)}. Bu satırların metni hatalı okunmuş olabilir.",
                (
                    "Düşük OCR güveni, ölçümün kendisine olan güveni azaltır; içerikte gerçek bir hata olduğu "
                    "kesin değildir, bu satırların kaynaktan doğrulanması gerekir."
                ),
                (
                    "Bu satırları kaynak projede kontrol et. Altyazılarda yüksek kontrastlı düz yazı, sade arka plan "
                    "ve yeterli punto kullanmak hem OCR güvenini hem izleyici okunabilirliğini artırır."
                ),
                _line_evidence(lines),
            )

        spelling_issues = subtitles.spelling.issues
        if spelling_issues:
            first_line = next(
                (line for line in captions if line.id == spelling_issues[0].line_id), captions[0]
            )
            last_line = next(
                (line for line in reversed(captions) if line.id == spelling_issues[-1].line_id), captions[-1]
            )
            pairs = []
            seen_pairs: set[tuple[str, str]] = set()
            for issue in spelling_issues:
                key = (issue.wrong, issue.suggestion)
                if key not in seen_pairs:
                    seen_pairs.add(key)
                    pairs.append(f"'{issue.wrong}' → '{issue.suggestion}'")
            c.add(
                "subtitle",
                "Altyazıda yazım hatası",
                first_line.start,
                last_line.end,
                "medium",
                f"{len(spelling_issues)} yazım bulgusu: " + ", ".join(pairs[:5]) + ".",
                (
                    "Yazım hataları anlamayı geciktirir ve içeriğin özensiz hazırlandığı izlenimini verir. "
                    "Yanlış yazılmış kelimeler izleyicinin dikkatini dağıtır."
                ),
                (
                    "Belirtilen kelimeleri düzelt ve yayından önce Türkçe yazım denetimini çalıştır. "
                    "Şüpheli özel adları ve marka yazımlarını sözlüğe ekle."
                ),
                "Yüksek kesinlikli sözlük + düzenleme mesafesi denetimi. " + "; ".join(
                    f"{issue.line_id}: '{issue.wrong}' → '{issue.suggestion}'" for issue in spelling_issues[:5]
                ),
            )

        latency = subtitles.latency
        if latency.status == "ok" and latency.mean_ms is not None:
            late_samples = [s for s in latency.samples if s.lag_ms > 250]
            if latency.mean_ms > 300 or (latency.late_ratio is not None and latency.late_ratio >= 0.35 and latency.mean_ms > 150):
                worst = max(latency.samples, key=lambda s: s.lag_ms)
                severity = "high" if (latency.mean_ms > 600 or (latency.late_ratio or 0) > 0.6) else "medium"
                start = min((s.spoken_at for s in (late_samples or latency.samples)), default=0.0)
                end = min(duration, worst.shown_at + 2.0)
                c.add(
                    "subtitle",
                    "Altyazı konuşmanın gerisinde kalıyor",
                    start,
                    end,
                    severity,
                    (
                        f"{latency.matched_words}/{latency.total_words} kelime eşleşti; ortalama gecikme "
                        f"{fnum(latency.mean_ms, 0)} ms, ortanca {fnum(latency.median_ms, 0)} ms. Kelimelerin "
                        f"%{fnum((latency.late_ratio or 0) * 100, 0)} kadarı 250 ms'den geç görünüyor; en büyük "
                        f"gecikme {worst.lag_ms} ms ('{worst.word}')."
                    ),
                    (
                        "Altyazı konuşmanın gerisinde kalınca izleyici hem dinlemek hem okumak zorunda kalır; "
                        "geç gelen kelime önceki görüntüyle eşleşmez ve bağlantı kopar."
                    ),
                    (
                        "Altyazıları kelime zaman damgalarına göre yaklaşık 150-250 ms öne al; satırları konuşma "
                        "başlamadan 1-2 kare önce göster. Kelime kelime vurgulayan (karaoke) stil veya daha kısa "
                        "satırlarla zamanlamayı sıkılaştır."
                    ),
                    (
                        f"Kelime bazlı ölçüm; örnekleme çözünürlüğü {latency.resolution_ms} ms, "
                        f"{latency.matched_words} eşleşen kelime, ortanca {fnum(latency.median_ms, 0)} ms, "
                        f"ortalama mutlak sapma {fnum(latency.mean_abs_ms, 0)} ms."
                    ),
                )
            elif latency.mean_ms < -700:
                c.add(
                    "subtitle",
                    "Altyazı konuşmadan çok önce görünüyor",
                    min(s.spoken_at for s in latency.samples),
                    min(duration, max(s.shown_at for s in latency.samples) + 2.0),
                    "medium",
                    (
                        f"Altyazı kelimeleri konuşmadan ortalama {fnum(abs(latency.mean_ms), 0)} ms önce ekranda "
                        f"({latency.matched_words}/{latency.total_words} kelime eşleşti)."
                    ),
                    (
                        "İzleyici duymadığı kelimeyi önce okur; ses ile yazı arasındaki bu kopukluk dikkati dağıtır "
                        "ve altyazının güvenilirliğini azaltır."
                    ),
                    (
                        "Altyazı girişlerini konuşma zamanına yaklaştır; satırı kelime başlamadan en fazla 200-300 ms "
                        "önce göster. Sahne kesmeleriyle altyazı değişimlerini hizala."
                    ),
                    f"Ortalama işaretli gecikme {fnum(latency.mean_ms, 0)} ms; negatif değer altyazının önce göründüğünü gösterir.",
                )

    # ----------------------------- Ses -----------------------------
    if audio.status == "ok":
        if audio.filler_count >= 3 or (audio.filler_ratio is not None and audio.filler_ratio >= 0.035):
            stamps = [stamp for filler in audio.fillers for stamp in filler.seconds]
            start = min(stamps) if stamps else 0.0
            end = max(stamps) + 0.6 if stamps else min(3.0, duration)
            summary = ", ".join(f"'{item.word}' ×{item.count}" for item in audio.fillers[:4])
            severity = "high" if (audio.filler_count >= 8 or (audio.filler_ratio or 0) >= 0.08) else "medium"
            c.add(
                "audio",
                "Gereksiz dolgu kelimeler",
                start,
                end,
                severity,
                (
                    f"{audio.filler_count} dolgu kelime tespit edildi"
                    + (f" (kelimelerin %{fnum(audio.filler_ratio * 100, 1)}'i)" if audio.filler_ratio is not None else "")
                    + f": {summary}."
                ),
                (
                    "Dolgu kelimeler cümleyi zayıflatır, tempo algısını düşürür ve izleyicide 'boş konuşma' hissi "
                    "oluşturur. Kısa videoda her saniye değerli olduğu için bu kelimeler doğrudan kaydırma sebebidir."
                ),
                (
                    "Dolgu kelimeleri kurguda kes; her cümleye tek fikir koy ve cümleleri yazılı metinden okuyarak "
                    "kaydet. Tereddüt ettiğin yerde 'yani/işte/şey' demek yerine kısa bir nefes bırak."
                ),
                (
                    f"Dolgu sayısı {audio.filler_count}/{audio.word_count} kelime; ilk görüldükleri saniyeler: "
                    + ", ".join(fnum(s, 1) for s in stamps[:8])
                ),
            )

        if audio.integrated_lufs is not None and audio.integrated_lufs < -20.0:
            c.add(
                "audio",
                "Ses seviyesi düşük",
                0,
                duration,
                "medium",
                (
                    f"EBU R128 entegre ses yüksekliği {fnum(audio.integrated_lufs, 1)} LUFS; kısa videolar için "
                    "hedef aralık yaklaşık -16 ile -14 LUFS'tur."
                ),
                (
                    "Kısık ses, izleyicinin telefon sesini açmasını gerektirir. Pek çok izleyici bu noktada videoyu "
                    "kaydırır; ayrıca kısık ses 'düşük prodüksiyon' izlenimi verir."
                ),
                (
                    "Sesi -14 LUFS civarına normalize et; konuşma kanalını yükselt, müziği yatak seviyesinde tut. "
                    "Yayından önce telefon hoparlöründe kontrol et."
                ),
                f"Entegre {fnum(audio.integrated_lufs, 1)} LUFS; true peak {fnum(audio.true_peak_db, 1)} dBTP; "
                f"ortalama {fnum(audio.mean_volume_db, 1)} dB, tepe {fnum(audio.max_volume_db, 1)} dB.",
            )
        elif audio.integrated_lufs is not None and audio.integrated_lufs > -11.0:
            c.add(
                "audio",
                "Ses seviyesi çok yüksek",
                0,
                duration,
                "medium",
                f"EBU R128 entegre ses yüksekliği {fnum(audio.integrated_lufs, 1)} LUFS; hedef yaklaşık -14 LUFS'tur.",
                (
                    "Aşırı yüksek ses kulak rahatsız eder ve izleyicinin sesi kısmasına yol açar; bu sırada video "
                    "kaydırılır. Yüksek seviye bozulma ve dinleme yorgunluğu da yaratır."
                ),
                "Ses seviyesini -14 LUFS civarına düşür; limiter ekleyerek true peak'i -1 dBTP altında tut.",
                f"Entegre {fnum(audio.integrated_lufs, 1)} LUFS; true peak {fnum(audio.true_peak_db, 1)} dBTP.",
            )

        if audio.true_peak_db is not None and audio.true_peak_db > -1.0:
            c.add(
                "audio",
                "Ses tepe seviyesi kırpılma sınırında",
                0,
                duration,
                "high" if audio.true_peak_db > 0.5 else "medium",
                (
                    f"True peak {fnum(audio.true_peak_db, 1)} dBTP; kırpılma riski -1,0 dBTP üzerinde başlar "
                    f"(en yüksek örnek {fnum(audio.max_volume_db, 1)} dB)."
                ),
                (
                    "Ani yüksek sesler kulak rahatsız eder ve bozulma izlenimi verir. Telefon hoparlörleri düşük "
                    "seviyede kırpıldığı için tepe yönetimi özellikle önemlidir."
                ),
                (
                    "True peak'i -1 dBTP veya altına sabitleyen bir limiter kullan; müzik ve efektleri konuşmanın "
                    "altına al. Yayın öncesi tepe ölçerle kontrol et."
                ),
                f"EBU R128 true peak {fnum(audio.true_peak_db, 2)} dBTP (eşik -1,0 dBTP); sample peak {fnum(audio.max_volume_db, 2)} dB.",
            )

        music = audio.music_balance
        if music.status == "estimated" and music.verdict == "too_loud" and music.music_ratio_db is not None:
            c.add(
                "audio",
                "Müzik konuşmayı bastırıyor",
                0,
                duration,
                "high" if music.music_ratio_db >= -5.0 else "medium",
                (
                    "Konuşma dışı pencerelerde kalan fon sesi, konuşmadan yalnızca "
                    f"{fnum(abs(music.music_ratio_db), 1)} dB düşük. Konuşma RMS {fnum(music.speech_rms_db, 1)} dBFS, "
                    f"fon RMS {fnum(music.music_rms_db, 1)} dBFS."
                ),
                (
                    "Müzik konuşmaya yaklaştığında kelimeler ayırt edilemez; izleyici konuşmayı takip etmek için "
                    "efor harcar ve bilişsel yük nedeniyle videodan kopar. Bu özellikle telefon hoparlörlerinde belirgindir."
                ),
                (
                    "Müziği konuşmanın en az 18-20 dB altına indir; konuşma sırasında müziği otomatik düşüren "
                    "ducking/sidechain kullan. 2-4 kHz aralığını konuşmaya bırak ve müziği geniş stereo yerine "
                    "merkezsel tut."
                ),
                (
                    f"Sezgisel tahmin: konuşma dışı pencerelerdeki RMS {fnum(music.music_rms_db, 1)} dBFS, konuşma "
                    f"RMS {fnum(music.speech_rms_db, 1)} dBFS, fark {fnum(music.music_ratio_db, 1)} dB. "
                    "Kaynak ayrıştırma değildir; konuşma aralarındaki artık enerji müzik yatağı kabul edilir."
                ),
            )
        elif music.status == "estimated" and music.verdict == "too_quiet" and music.music_ratio_db is not None:
            c.add(
                "audio",
                "Müzik yatağı çok kısık",
                0,
                duration,
                "low",
                (
                    f"Konuşma dışı pencerelerdeki fon sesi konuşmadan {fnum(abs(music.music_ratio_db), 1)} dB düşük; "
                    f"fon RMS {fnum(music.music_rms_db, 1)} dBFS."
                ),
                (
                    "Neredeyse duyulmayan müzik kancadaki atmosferi zayıflatır ve video amatör duyulur; ancak bu "
                    "bir hata olmaktan çok tercih meselesidir."
                ),
                (
                    "Müziği konuşmanın yaklaşık 18-24 dB altına getir; giriş ve kapanışta birkaç desibel yükseltmek "
                    "videoya enerji katabilir."
                ),
                f"Sezgisel tahmin: fark {fnum(music.music_ratio_db, 1)} dB (eşik -32 dB).",
            )

        if audio.speech_rate_wpm is not None and audio.word_count > 0:
            if audio.speech_rate_wpm < 95.0:
                c.add(
                    "audio",
                    "Konuşma ağır tempoda",
                    0,
                    duration,
                    "medium",
                    (
                        f"Konuşma hızı duraksız ölçümde {fnum(audio.speech_rate_wpm, 0)} kelime/dk; kısa videolarda "
                        "akıcı aralık yaklaşık 110-190 kelime/dk'dır."
                    ),
                    (
                        "Ağır tempo yeni bilgi akışını yavaşlatır; izleyici ilgisini canlı tutamaz ve video "
                        "sıkıcı hisseder."
                    ),
                    (
                        "Cümleleri kısalt, gereksiz duraklama ve tekrarları kurguda çıkar. Hedef 130-170 kelime/dk; "
                        "metni yüksek sesle prova edip süreyi ölç."
                    ),
                    (
                        f"{audio.word_count} kelime; aktif konuşma {fnum(audio.active_speech_seconds, 1)} sn, "
                        f"toplam aralık {fnum(audio.total_speech_span_seconds, 1)} sn; duraklar dahil hız "
                        f"{fnum(audio.pace_including_pauses_wpm, 0)} kelime/dk."
                    ),
                )
            elif audio.speech_rate_wpm > 210.0:
                c.add(
                    "audio",
                    "Konuşma çok hızlı",
                    0,
                    duration,
                    "medium",
                    (
                        f"Konuşma hızı duraksız ölçümde {fnum(audio.speech_rate_wpm, 0)} kelime/dk; kısa videolarda "
                        "akıcı aralık yaklaşık 110-190 kelime/dk'dır."
                    ),
                    "Çok hızlı konuşma takip edilemez, altyazı yetişemez ve kelimeler yutulabilir.",
                    (
                        "Nefes için kısa aralar ver, cümleleri böl ve gereksiz tekrarları çıkar. Hedef 130-190 "
                        "kelime/dk; altyazıları kelime zamanlamasıyla eşleştir."
                    ),
                    f"{audio.word_count} kelime; aktif konuşma {fnum(audio.active_speech_seconds, 1)} sn; "
                    f"duraklar dahil hız {fnum(audio.pace_including_pauses_wpm, 0)} kelime/dk.",
                )

    # ----------------------------- Tempo: sessizlikler -----------------------------
    if audio.status == "ok" and audio.silence_segments:
        ending = content.ending if content.status == "ok" or content.ending.status == "ok" else None
        trailing = ending.trailing_silence_seconds if ending is not None else 0.0
        candidates: list[SilenceSegment] = []
        for seg in sorted(audio.silence_segments, key=lambda s: -s.duration):
            if seg.duration < 1.0:
                continue
            # Sonu sessizlikle biten segment aşağıda ayrı ele alınır.
            if trailing >= 1.0 and seg.end >= duration - 0.2:
                continue
            candidates.append(seg)
            if len(candidates) >= 2:
                break
        for seg in candidates:
            if seg.end - seg.start < 1.0:
                continue
            c.add(
                "pacing",
                "Uzun sessizlik",
                seg.start,
                seg.end,
                "high" if seg.duration >= 2.5 else "medium",
                (
                    f"{fnum(seg.start, 1)}–{fnum(seg.end, 1)}. saniyeler arasında {fsec(seg.start)}'lik sessizlik var "
                    f"(-38 dB altı; {fsec(seg.duration)})."
                ),
                (
                    "Sessizlikte yeni bilgi gelmez. İzleyici bu boşlukta videonun devam edip etmeyeceğini sorgular "
                    "ve kaydırma kararını tam olarak bu aralıkta verir."
                ),
                (
                    "Nefes ve bekleme boşluklarını kurguda kısalt; sessizliği doldurmak yerine süresini kısalt. "
                    "Sahne değişimini veya yeni cümleyi boşluğun ortasına getirmek yerine kesip birleştir."
                ),
                (
                    f"silencedetect -38 dB, en az 0,35 sn eşiği; toplam sessizlik {fnum(audio.silence_total_seconds, 1)} sn, "
                    f"en uzun {fnum(audio.longest_silence_seconds, 1)} sn."
                ),
            )

    # ----------------------------- Görüntü / sahne -----------------------------
    if visual.status == "ok":
        frame_lookup = {frame.second: frame for frame in visual.frames}

        def _avg_field(seconds: list[int], field: str) -> Optional[float]:
            values = [
                getattr(frame_lookup[s], field)
                for s in seconds
                if s in frame_lookup and getattr(frame_lookup[s], field) is not None
            ]
            return sum(values) / len(values) if values else None

        blurry_groups = [g for g in _group_seconds(visual.blurry_seconds) if g[1] - g[0] + 1 >= 1]
        for start_s, end_s in blurry_groups[:2]:
            span = end_s - start_s + 1
            avg_sharp = _avg_field(list(range(start_s, end_s + 1)), "sharpness")
            c.add(
                "visual",
                "Görüntü bulanık",
                float(start_s),
                float(end_s + 1),
                "high" if span >= 4 else "medium",
                (
                    f"{start_s}–{end_s + 1}. saniyeler arasında görüntü net değil: ortalama netlik "
                    f"{fnum(avg_sharp, 0)} (Laplacian varyansı eşiği {visual.blur_threshold:g})."
                ),
                (
                    "Net olmayan görüntüde izleyici ayrıntıyı seçemez; video amatör ve düşük çözünürlüklü görünür. "
                    "Kısa videoda netlik, ilk saniyede güven oluşturan en güçlü görsel sinyaldir."
                ),
                (
                    "Kritik anlarda manuel odak kullan; 1080p veya üzeri çekip 1080×1920'ye ölçekle. Hareketli "
                    "sahnelerde daha kısa deklanşör süresi kullan ve postta aşırı keskinleştirme yerine net kaynak tercih et."
                ),
                (
                    f"Laplacian varyansı; bulanık saniyeler: {', '.join(str(s) for s in visual.blurry_seconds[:12])}"
                    + ("…" if len(visual.blurry_seconds) > 12 else "")
                    + f" (eşik {visual.blur_threshold:g})."
                ),
            )

        dark_groups = [g for g in _group_seconds(visual.dark_seconds) if g[1] - g[0] + 1 >= 1]
        for start_s, end_s in dark_groups[:2]:
            avg_bright = _avg_field(list(range(start_s, end_s + 1)), "brightness")
            c.add(
                "visual",
                "Görüntü çok karanlık",
                float(start_s),
                float(end_s + 1),
                "medium",
                (
                    f"{start_s}–{end_s + 1}. saniyeler arasında ortalama parlaklık {fnum(avg_bright, 2)} "
                    f"(eşik {visual.dark_threshold:g}); karelerin ayrıntıları karanlıkta kayboluyor."
                ),
                (
                    "Karanlık kareler telefon ekranında ayrıntıyı yutar; izleyici ne gördüğünü anlamadan kaydırır. "
                    "Karanlık aynı zamanda düşük prodüksiyon izlenimi verir."
                ),
                (
                    "Konuyu aydınlatan yumuşak bir ışık ekle veya pozu yükselt; arka planı konudan ayır. "
                    "Karanlık atmosfer bilinçli tercihse bile yüzün/ürünün seçilebilir olduğundan emin ol."
                ),
                f"Ortalama parlaklık {fnum(avg_bright, 2)} (0-1 aralığı; eşik {visual.dark_threshold:g}); "
                f"karanlık saniyeler: {', '.join(str(s) for s in visual.dark_seconds[:12])}.",
            )

        over_groups = [g for g in _group_seconds(visual.overexposed_seconds) if g[1] - g[0] + 1 >= 1]
        for start_s, end_s in over_groups[:1]:
            avg_bright = _avg_field(list(range(start_s, end_s + 1)), "brightness")
            c.add(
                "visual",
                "Görüntü aşırı pozlanmış",
                float(start_s),
                float(end_s + 1),
                "medium",
                (
                    f"{start_s}–{end_s + 1}. saniyeler arasında ortalama parlaklık {fnum(avg_bright, 2)}; "
                    f"eşik {visual.overexposed_threshold:g}. Açık alanların dokusu kayboluyor."
                ),
                (
                    "Aşırı parlak karelerde renkler ve dokular beyaza doygunlaşır; izleyici özneyi seçmekte zorlanır "
                    "ve görüntü ucuz görünür."
                ),
                (
                    "Pozu düşür veya ışığı yumuşat; arka plandaki parlak kaynakları kadrajdan çıkar. Postta "
                    "highlight recovery ve hafif kontrast ayarı kullan."
                ),
                f"Ortalama parlaklık {fnum(avg_bright, 2)} (eşik {visual.overexposed_threshold:g}); "
                f"aşırı pozlanan saniyeler: {', '.join(str(s) for s in visual.overexposed_seconds[:12])}.",
            )

        framing_groups = _group_seconds(visual.framing_unsafe_seconds)
        total_framing = len(visual.framing_unsafe_seconds)
        if total_framing >= 2:
            first_start, last_end = framing_groups[0][0], framing_groups[-1][1]
            method = "yüz tespiti" if any(
                (frame_lookup.get(s).subject_method == "face") for s in visual.framing_unsafe_seconds[:6] if frame_lookup.get(s)
            ) else "gradyan merkezi (saliency)"
            c.add(
                "visual",
                "Özne kadrajda güvenli alanın dışında",
                float(first_start),
                float(last_end + 1),
                "medium" if total_framing < 5 else "high",
                (
                    f"{total_framing} saniye boyunca özne ekranın kenarına yakın konumlanıyor. "
                    f"Konum yöntemi: {method}. Güvenli alan yatayda %18-82, dikeyde %10-82 aralığıdır."
                ),
                (
                    "Sağdaki etkileşim ikonları ve alttaki butonlar öznenin yüzünü veya ürünü kapatabilir. "
                    "Kenara sıkışan özne dengesiz bir kadraj oluşturur ve dikkati dağıtır."
                ),
                (
                    "Özneyi yatayda %25-75, dikeyde %15-75 aralığında tut; 9:16 kadrajda sağ ve alt güvenli alanı "
                    "boş bırak. Gerekirse kaynağı yeniden çerçevele veya kamerayı özneye yaklaştır."
                ),
                (
                    f"Kadraj dışı saniyeler: {', '.join(str(s) for s in visual.framing_unsafe_seconds[:12])}"
                    + ("…" if total_framing > 12 else "")
                    + ". Özne konumu "
                    + ("yüz tespitiyle" if method == "yüz tespiti" else "gradyan merkezinden (saliency) tahminle")
                    + " ölçüldü."
                ),
            )

    aspect = video.aspect_ratio if video.aspect_ratio else (
        video.width / video.height if video.height else None
    )
    if aspect is not None:
        target = 9.0 / 16.0
        if abs(aspect - target) > 0.06:
            landscape = aspect > 1.0
            c.add(
                "visual",
                "Video 9:16 dikey formatta değil",
                0.0,
                duration,
                "high" if landscape else "medium",
                (
                    f"Video {video.width}×{video.height} çözünürlüğünde; en-boy oranı {fnum(aspect, 2)} "
                    "(9:16 hedefi 0,56)."
                ),
                (
                    "Dikey kısa video akışı 9:16 oranını dolduran videoları gösterir. Farklı oranlarda video küçük "
                    "görünür, siyah bantlar oluşur veya kenarlardan kırpılır."
                ),
                (
                    "Videoyu 9:16 (1080×1920) olarak yeniden kurgula. Yatay kaynağı ortadan kırp veya özneyi merkeze "
                    "alıp dikey kadrajda yeniden çek; gerekirse bulanıklaştırılmış dikey arka plan kullan."
                ),
                f"FFprobe: {video.width}×{video.height}, en-boy {fnum(aspect, 3)}, dikey={video.is_vertical}.",
            )

    if scenes.status == "ok":
        static_issues = 0
        for seg in sorted(scenes.static_segments, key=lambda s: -s.duration):
            if seg.duration < 2.0 or static_issues >= 2:
                continue
            static_issues += 1
            c.add(
                "visual",
                "Uzun süre değişmeyen görüntü",
                seg.start,
                seg.end,
                "high" if seg.duration >= 4.0 else "medium",
                (
                    f"{fnum(seg.start, 1)}–{fnum(seg.end, 1)}. saniyeler arasında görüntü {fsec(seg.duration)} "
                    "boyunca neredeyse hiç değişmiyor (kare farkı düşük)."
                ),
                (
                    "Hareketin durduğu yerde izleyicinin gözüne yeni bir uyaran gelmez; dikkat dağılır ve izleyici "
                    "bu aralıkta kaydırmayı düşünür."
                ),
                (
                    "2-4 saniyede bir çekim ölçeği değiştir (yakın plan, geniş plan, B-roll); konuşmayla eşzamanlı "
                    "metin kartı veya hareketli grafik ekle. Sabit çekimde kameraya hafif hareket (push-in) ver."
                ),
                (
                    f"Durgun segment {fnum(seg.start, 2)}–{fnum(seg.end, 2)} sn, süre {fsec(seg.duration)}; "
                    f"kare farkı eşiği {0.004:g}. En uzun durgunluk {fnum(scenes.longest_static_seconds, 1)} sn."
                ),
            )

        # Uzun tek çekim: durgun segment cezasıyla çakışmıyorsa ayrıca raporla.
        boundaries = [0.0] + scenes.cuts + [duration]
        longest_start, longest_end = boundaries[0], boundaries[1]
        longest_scene = longest_end - longest_start
        for a, b in zip(boundaries, boundaries[1:]):
            if b - a > longest_scene:
                longest_start, longest_end = a, b
                longest_scene = b - a
        overlaps_static = any(
            _overlap(longest_start, longest_end, seg.start, seg.end) >= 0.5 * min(longest_scene, seg.duration)
            for seg in scenes.static_segments
        )
        if longest_scene > 5.0 and not overlaps_static:
            c.add(
                "pacing",
                "Tek çekim çok uzun sürüyor",
                longest_start,
                longest_end,
                "high" if longest_scene > 8.0 else "medium",
                (
                    f"{fnum(longest_start, 1)}–{fnum(longest_end, 1)}. saniyeler arasındaki tek çekim "
                    f"{fsec(longest_scene)} sürüyor; videoda toplam {scenes.cut_count} kesme var "
                    f"(ortalama çekim {fnum(scenes.avg_scene_duration, 1)} sn)."
                ),
                (
                    "Uzun tek çekimlerde görsel ilgi tekdüzeleşir. Kısa videolarda 2-4 saniyede bir görsel "
                    "değişiklik izleyicinin dikkatini canlı tutar."
                ),
                (
                    "Uzun çekimi konuşmanın viraj noktalarından böl; yakın/uzak plan değişimi, B-roll veya "
                    "hareketli grafikle çeşitlendir. Gereksiz bölümleri kurguda çıkar."
                ),
                (
                    f"PySceneDetect/kare farkı kesmeleri: {scenes.cut_count}; kesme/sn {fnum(scenes.cuts_per_second, 2)}; "
                    f"en uzun çekim {fnum(longest_scene, 1)} sn."
                ),
            )
        elif scenes.cut_count == 0 and not scenes.static_segments and duration >= 6.0:
            c.add(
                "pacing",
                "Videoda hiç sahne kesmesi yok",
                longest_start,
                longest_end,
                "medium",
                (
                    f"{fsec(duration)} boyunca tek çekim sürüyor; PySceneDetect/kare farkı {scenes.cut_count} kesme buldu."
                ),
                (
                    "Tek çekimli videolar görsel olarak tekdüzedir; izleyici yeni bir açı veya hareket görmediğinde "
                    "ilgisi azalır."
                ),
                (
                    "Konuşmanın bölümlerine karşılık gelen en az 2-3 görsel değişim ekle: yakın plan, B-roll, "
                    "ekran yazısı veya geçiş. Kesmeleri cümle sonlarına denk getir."
                ),
                f"Sahne kesmesi 0; ortalama çekim {fnum(scenes.avg_scene_duration, 1)} sn; en uzun çekim {fnum(longest_scene, 1)} sn.",
            )
        if scenes.cuts_per_second is not None and scenes.cuts_per_second > 1.5:
            c.add(
                "pacing",
                "Kesmeler çok sık",
                longest_start,
                longest_end,
                "low",
                (
                    f"Saniyede ortalama {fnum(scenes.cuts_per_second, 2)} kesme var (ortalama çekim "
                    f"{fnum(scenes.avg_scene_duration, 2)} sn); {scenes.cut_count} kesme görüntüyü parçalıyor."
                ),
                (
                    "Çok hızlı kesme göz yorgunluğu yaratır ve izleyicinin sahneyi anlamasına fırsat vermez; "
                    "videonun ritmi kaotik hissedilir."
                ),
                (
                    "Ortalama çekim süresini 1-2 saniyeye çıkar; her kesmenin bir anlam değişimi taşımasını sağla. "
                    "Gereksiz mikro kesmeleri tek çekimde birleştir."
                ),
                f"Kesme sayısı {scenes.cut_count}; kesme/sn {fnum(scenes.cuts_per_second, 2)}; süre {fsec(duration)}.",
            )

    # ----------------------------- İçerik -----------------------------
    if content.status == "ok":
        for phrase in content.repeated_phrases[:3]:
            start = min(phrase.seconds) if phrase.seconds else 0.0
            end = max(phrase.seconds) + 1.5 if phrase.seconds else min(3.0, duration)
            c.add(
                "content",
                f"Tekrar eden ifade: “{phrase.phrase}”",
                start,
                end,
                "medium" if phrase.count >= 4 else "low",
                (
                    f"“{phrase.phrase}” ifadesi {phrase.count} kez tekrarlanıyor; görüldüğü saniyeler: "
                    + ", ".join(fnum(s, 1) for s in phrase.seconds[:8])
                    + "."
                ),
                (
                    "Aynı ifadenin tekrarı yeni bilgi eklemez; izleyici tekrarı fark ettiğinde videonun "
                    "döngüye girdiğini düşünür ve ilgisi düşer."
                ),
                (
                    "Tekrarı çıkar veya yalnızca sonuncusunu bırak. Her tekrarda yeni bir ayrıntı, örnek veya "
                    "sonuç vermek yerine aynı fikri tek ve güçlü bir cümlede söyle."
                ),
                f"Transkriptte {phrase.count} eşleşme; anlamlı kelime dizileri (2-4 kelime) üzerinden tekrar analizi.",
            )

    ending = content.ending
    if ending.status == "ok" and not ending.cta_detected and duration >= 8.0:
        window_start = max(0.0, duration - max(3.5, min(5.0, duration * 0.18)))
        last_line = f" Son cümle: “{ending.last_words}”." if ending.last_words else ""
        c.add(
            "content",
            "Kapanışta net bir çağrı yok",
            window_start,
            duration,
            "medium" if (ending.mean_interest is not None and ending.mean_interest < 55) else "low",
            (
                f"Son {fsec(duration - window_start)} içinde 'abone ol', 'kaydet', 'yorum yaz', 'deneyin' gibi bir "
                "kapanış çağrısı bulunamadı; konuşma ve ekran yazıları tarandı." + last_line
            ),
            (
                "Net bir çağrı olmadan izleyici videonun bittiğini fark etmez; beğeni, kaydetme ve yorum gibi "
                "etkileşimler azalır. Kapanış aynı zamanda videonun akılda kalmasını sağlar."
            ),
            (
                "Son 2 saniyede tek ve net bir çağrı ver: 'Tarifi kaydet', 'Yorumlara fikrini yaz', 'Deneyip "
                "sonucu paylaş'. Çağrıyı altyazı ve ekran yazısıyla destekle; birden fazla çağrı kullanma."
            ),
            (
                f"CTA kelime kalıpları konuşma ve OCR satırlarında arandı; eşleşme yok. Aranan pencere "
                f"{fnum(window_start, 1)}–{fnum(duration, 1)} sn. Bu sezgisel bir tespittir; eşanlamlı çağrılar gözden kaçabilir."
            ),
        )

    if ending.status == "ok" and ending.trailing_silence_seconds >= 1.5:
        trailing = ending.trailing_silence_seconds
        c.add(
            "pacing",
            "Video sessizlikle bitiyor",
            duration - trailing,
            duration,
            "low" if trailing < 2.5 else "medium",
            f"Videonun son {fsec(trailing)} kadarı sessiz (-38 dB altı).",
            (
                "Sondaki sessizlik videonun yarım kalmış gibi hissettirmesine yol açar; izleyici son mesajı "
                "almadan videodan çıkar."
            ),
            "Sondaki sessizliği kurguda kes; son cümleyi net bir kapanış veya çağrıyla bitir.",
            f"silencedetect -38 dB; son sessizlik {fnum(trailing, 2)} sn, video süresi {fnum(duration, 2)} sn.",
        )

    # Deterministik sıralama: zamana göre, eşitlikte şiddet ve ekleme sırasına göre.
    indexed = list(enumerate(c.items))
    indexed.sort(key=lambda pair: (pair[1].start, SEVERITY_RANK[pair[1].severity], pair[0]))
    return [item for _, item in indexed]


# ---------------------------------------------------------------------------
# Puan
# ---------------------------------------------------------------------------


def _clamp_score(value: float) -> int:
    return int(max(5, min(100, round(value))))


def _score_label(value: Optional[int]) -> str:
    if value is None:
        return "Ölçülemedi"
    if value >= 88:
        return "Çok güçlü"
    if value >= 75:
        return "Güçlü"
    if value >= 60:
        return "İyi"
    if value >= 40:
        return "Geliştirilmeli"
    return "Zayıf"


def build_score(result: AnalysisResult, issues: list[Issue]) -> OverallScore:
    duration = max(0.5, float(result.duration))
    subscores: list[SubScore] = []

    # Kanca
    hook = result.hook
    if hook.status == "ok":
        onset = f"{fnum(hook.speech_onset, 2)} sn" if hook.speech_onset is not None else "konuşma yok"
        detail = (
            f"Konuşma başlangıcı {onset}; ilk 3 saniyede {hook.word_count} kelime, "
            f"{hook.cuts_in_first_3s} sahne kesmesi, {len(hook.text_overlays)} ekran yazısı."
        )
        if hook.has_question:
            detail += " Soru var."
        if hook.has_number:
            detail += " Rakam var."
        subscores.append(SubScore(key="hook", label="Kanca", score=hook.score, detail=detail))
    else:
        subscores.append(SubScore(key="hook", label="Kanca", score=None, detail=hook.detail or "Kanca ölçülemedi."))

    # Tempo
    scenes = result.scenes
    audio = result.audio
    transcript = result.transcript
    pacing_available = (
        scenes.status == "ok"
        or (audio.status == "ok" and audio.speech_rate_wpm is not None)
        or bool(audio.status == "ok" and audio.silence_segments is not None)
        or (transcript.status == "ok" and bool(transcript.words) and audio.status == "ok")
    )
    pacing_score: Optional[int] = None
    pacing_detail = ""
    if pacing_available:
        score = 100.0
        notes: list[str] = []
        if audio.status == "ok":
            wpm = audio.speech_rate_wpm
            if wpm is not None:
                if wpm < 95:
                    penalty = min(22.0, (95 - wpm) * 0.8 + 5)
                    score -= penalty
                    notes.append(f"konuşma hızı {fnum(wpm, 0)} kelime/dk")
                elif wpm > 210:
                    penalty = min(18.0, (wpm - 210) * 0.4 + 4)
                    score -= penalty
                    notes.append(f"konuşma hızı {fnum(wpm, 0)} kelime/dk")
            silence_penalty = 0.0
            for seg in audio.silence_segments:
                if seg.duration >= 1.0:
                    silence_penalty += min(18.0, 6.0 + (seg.duration - 1.0) * 6.0)
            if silence_penalty:
                score -= min(30.0, silence_penalty)
                notes.append(f"{sum(1 for s in audio.silence_segments if s.duration >= 1.0)} uzun sessizlik")
        if scenes.status == "ok":
            if scenes.static_segments:
                static_total = sum(seg.duration for seg in scenes.static_segments)
                static_penalty = min(18.0, 4.0 + (scenes.longest_static_seconds or 0) * 3.0)
                score -= static_penalty
                notes.append(f"{fnum(static_total, 1)} sn durgun görüntü")
            if scenes.cut_count == 0 and (scenes.longest_scene_seconds or 0) > 5.0:
                score -= min(12.0, ((scenes.longest_scene_seconds or 0) - 5.0) * 1.5 + 4)
                notes.append(f"{fnum(scenes.longest_scene_seconds, 1)} sn tek çekim")
            if scenes.cuts_per_second is not None and scenes.cuts_per_second > 1.5:
                score -= 6.0
                notes.append(f"saniyede {fnum(scenes.cuts_per_second, 2)} kesme")
        pacing_score = _clamp_score(score)
        pacing_detail = (
            "Tempoyu düşüren ölçümler: " + "; ".join(notes[:4]) + "."
            if notes
            else "Akış akıcı; belirgin tempo sorunu ölçülmedi."
        )
    else:
        pacing_detail = "Ses ve sahne ölçümleri olmadığı için tempo puanı tespit edilemedi."
    subscores.append(SubScore(key="pacing", label="Tempo", score=pacing_score, detail=pacing_detail))

    # Ses
    audio_score: Optional[int] = None
    audio_detail = ""
    if audio.status == "ok":
        score = 100.0
        notes = []
        if audio.integrated_lufs is not None:
            if audio.integrated_lufs < -20.0:
                score -= min(20.0, (-20.0 - audio.integrated_lufs) * 1.3 + 5.0)
                notes.append(f"ses yüksekliği {fnum(audio.integrated_lufs, 1)} LUFS")
            elif audio.integrated_lufs > -11.0:
                score -= min(18.0, (audio.integrated_lufs + 11.0) * 3.0 + 4.0)
                notes.append(f"ses yüksekliği {fnum(audio.integrated_lufs, 1)} LUFS")
        if audio.true_peak_db is not None and audio.true_peak_db > -1.0:
            score -= min(16.0, (audio.true_peak_db + 1.0) * 6.0 + 4.0)
            notes.append(f"true peak {fnum(audio.true_peak_db, 1)} dBTP")
        if audio.filler_ratio is not None and (audio.filler_count >= 3 or audio.filler_ratio >= 0.035):
            score -= min(22.0, 4.0 + audio.filler_count * 1.8 + (audio.filler_ratio * 100.0))
            notes.append(f"{audio.filler_count} dolgu kelime")
        if audio.speech_rate_wpm is not None:
            if audio.speech_rate_wpm < 95:
                score -= min(15.0, (95 - audio.speech_rate_wpm) * 0.5 + 3.0)
                notes.append(f"ağır konuşma ({fnum(audio.speech_rate_wpm, 0)} kelime/dk)")
            elif audio.speech_rate_wpm > 210:
                score -= min(15.0, (audio.speech_rate_wpm - 210) * 0.25 + 3.0)
                notes.append(f"hızlı konuşma ({fnum(audio.speech_rate_wpm, 0)} kelime/dk)")
        music = audio.music_balance
        if music.status == "estimated" and music.verdict == "too_loud":
            score -= 14.0
            notes.append(f"fon konuşmadan yalnızca {fnum(abs(music.music_ratio_db or 0.0), 1)} dB kısık")
        elif music.status == "estimated" and music.verdict == "too_quiet":
            score -= 4.0
            notes.append("fon sesi çok kısık")
        audio_score = _clamp_score(score)
        audio_detail = (
            "Ses puanını düşüren ölçümler: " + "; ".join(notes[:4]) + "."
            if notes
            else "Ses dengesi, yükseklik ve tepe seviyesi ölçümlerinde belirgin sorun yok."
        )
        if audio.word_count == 0:
            audio_detail += " Videoda konuşma tespit edilmedi; konuşmaya bağlı ölçümler (hız, dolgu) yapılmadı."
    else:
        audio_detail = audio.detail or "Ses ölçümleri tespit edilemedi."
    subscores.append(SubScore(key="audio", label="Ses", score=audio_score, detail=audio_detail))

    # Altyazı
    subtitles = result.subtitles
    subtitle_score: Optional[int] = None
    subtitle_detail = ""
    if subtitles.status == "ok":
        if subtitles.caption_count == 0:
            if transcript.status == "ok" and transcript.words:
                subtitle_score = 20
                subtitle_detail = "Konuşma var ancak ekranın altyazı bölgesinde altyazı satırı bulunamadı."
            else:
                subtitle_detail = "Altyazı satırı bulunamadı ve konuşma da tespit edilmedi; altyazı puanı uygulanamaz."
        else:
            score = 100.0
            notes = []
            flagged = subtitles.flagged
            if flagged.under_ui:
                score -= min(24.0, flagged.under_ui * 7.0 + 4.0)
                notes.append(f"{flagged.under_ui} satır arayüz alanında")
            if flagged.too_fast:
                score -= min(22.0, flagged.too_fast * 5.0 + 4.0)
                notes.append(f"{flagged.too_fast} satır hızlı ({fnum(subtitles.max_cps, 1)} karakter/sn'ye kadar)")
            if flagged.too_long:
                score -= min(14.0, flagged.too_long * 4.0 + 2.0)
                notes.append(f"{flagged.too_long} satır 42 karakterden uzun")
            if flagged.edge_overflow:
                score -= min(14.0, flagged.edge_overflow * 5.0 + 2.0)
                notes.append(f"{flagged.edge_overflow} satır kenara taşıyor")
            if flagged.too_short:
                score -= min(8.0, flagged.too_short * 3.0)
                notes.append(f"{flagged.too_short} satır çok kısa görünüyor")
            if flagged.low_confidence:
                score -= min(6.0, flagged.low_confidence * 2.0)
                notes.append(f"{flagged.low_confidence} satırda OCR güveni düşük")
            if subtitles.spelling.issues:
                score -= min(12.0, len(subtitles.spelling.issues) * 3.5 + 3.0)
                notes.append(f"{len(subtitles.spelling.issues)} yazım bulgusu")
            latency = subtitles.latency
            if latency.status == "ok" and latency.mean_ms is not None:
                if latency.mean_ms > 300:
                    score -= min(22.0, (latency.mean_ms - 300.0) / 25.0 + 7.0)
                    notes.append(f"ortalama {fnum(latency.mean_ms, 0)} ms altyazı gecikmesi")
                elif latency.mean_ms < -700:
                    score -= min(12.0, (abs(latency.mean_ms) - 700.0) / 60.0 + 4.0)
                    notes.append(f"altyazı {fnum(abs(latency.mean_ms), 0)} ms erken")
                if latency.late_ratio is not None and latency.late_ratio >= 0.35 and latency.mean_ms > 150:
                    score -= min(10.0, (latency.late_ratio - 0.35) * 25.0 + 3.0)
                    notes.append(f"kelimelerin %{fnum(latency.late_ratio * 100, 0)} kadarı geç")
            subtitle_score = _clamp_score(score)
            subtitle_detail = (
                "Altyazı puanını düşüren ölçümler: " + "; ".join(notes[:4]) + "."
                if notes
                else "Okuma hızı, satır uzunluğu, güvenli alan ve yazım ölçümlerinde belirgin sorun yok."
            )
            if latency.status != "ok":
                subtitle_detail += " Gecikme: " + (latency.detail or "tespit edilemedi.")
    else:
        subtitle_detail = subtitles.detail or "Altyazı ölçümleri tespit edilemedi."
    subscores.append(SubScore(key="subtitle", label="Altyazı", score=subtitle_score, detail=subtitle_detail))

    # Görüntü
    visual = result.visual
    video = result.video
    visual_score: Optional[int] = None
    visual_detail = ""
    if visual.status == "ok":
        score = 100.0
        notes = []
        if visual.blurry_seconds:
            score -= min(24.0, len(visual.blurry_seconds) * 5.0 + 4.0)
            notes.append(f"{len(visual.blurry_seconds)} sn bulanık")
        if visual.dark_seconds:
            score -= min(18.0, len(visual.dark_seconds) * 4.5 + 2.0)
            notes.append(f"{len(visual.dark_seconds)} sn karanlık")
        if visual.overexposed_seconds:
            score -= min(14.0, len(visual.overexposed_seconds) * 4.0 + 2.0)
            notes.append(f"{len(visual.overexposed_seconds)} sn aşırı pozlanmış")
        if visual.framing_unsafe_seconds:
            score -= min(16.0, len(visual.framing_unsafe_seconds) * 2.5 + 2.0)
            notes.append(f"{len(visual.framing_unsafe_seconds)} sn güvensiz kadraj")
        aspect = video.aspect_ratio if video.aspect_ratio else (video.width / video.height if video.height else None)
        if aspect is not None and abs(aspect - 9.0 / 16.0) > 0.06:
            score -= 20.0 if aspect > 1.0 else 10.0
            notes.append(f"en-boy oranı {fnum(aspect, 2)} (9:16 değil)")
        visual_score = _clamp_score(score)
        visual_detail = (
            "Görüntü puanını düşüren ölçümler: " + "; ".join(notes[:4]) + "."
            if notes
            else f"Netlik (ort. {fnum(visual.sharpness_avg, 0)}), parlaklık (ort. {fnum(visual.brightness_avg, 2)}) "
            "ve kadraj ölçümlerinde belirgin sorun yok."
        )
    else:
        visual_detail = visual.detail or "Görüntü ölçümleri tespit edilemedi."
    subscores.append(SubScore(key="visual", label="Görüntü", score=visual_score, detail=visual_detail))

    # İçerik
    content = result.content
    ending = content.ending
    content_score: Optional[int] = None
    content_detail = ""
    if content.status == "ok" or ending.status == "ok":
        score = 100.0
        notes = []
        if content.repeated_phrases:
            penalty = 0.0
            for phrase in content.repeated_phrases:
                penalty += max(0, phrase.count - 2) * 6.0
            score -= min(24.0, penalty)
            notes.append(f"{len(content.repeated_phrases)} tekrar eden ifade")
        if ending.status == "ok":
            if not ending.cta_detected and duration >= 8.0:
                score -= 10.0
                notes.append("kapanış çağrısı yok")
            if ending.trailing_silence_seconds >= 1.5:
                score -= 6.0
                notes.append(f"son {fnum(ending.trailing_silence_seconds, 1)} sn sessiz")
            if ending.mean_interest is not None and ending.mean_interest < 50:
                score -= min(14.0, (50.0 - ending.mean_interest) * 0.35 + 3.0)
                notes.append(f"son saniyelerin ilgi tahmini {fnum(ending.mean_interest, 0)}")
        if content.status == "ok" and content.word_count == 0:
            score -= 8.0
            notes.append("konuşma yok")
        content_score = _clamp_score(score)
        content_detail = (
            "İçerik puanını düşüren ölçümler: " + "; ".join(notes[:4]) + "."
            if notes
            else "Tekrar, kapanış ve çağrı ölçümlerinde belirgin sorun yok."
        )
    else:
        content_detail = content.detail or "İçerik ölçümleri tespit edilemedi."
    subscores.append(SubScore(key="content", label="İçerik", score=content_score, detail=content_detail))

    measured = [
        (sub.key, sub.score, CATEGORY_WEIGHTS.get(sub.key, 1.0))
        for sub in subscores
        if sub.score is not None and sub.key in CATEGORY_WEIGHTS
    ]
    if not measured:
        return OverallScore(
            value=None,
            label="Ölçülemedi",
            subscores=subscores,
            method=(
                "Yeterli ölçüm elde edilemediği için genel puan hesaplanamadı. Alt puanlar ölçülebildiği "
                "ölçüde gösterilir; ölçülemeyenler 'tespit edilemedi' olarak kalır."
            ),
        )
    total_weight = sum(weight for _, _, weight in measured)
    value = int(round(sum(score * weight for _, score, weight in measured) / total_weight))
    measured_labels = {key for key, _, _ in measured}
    omitted = [CATEGORY_LABELS[key] for key in CATEGORY_WEIGHTS if key not in measured_labels]
    method = (
        "Genel puan yalnızca kodla ölçülen alt puanların ağırlıklı ortalamasıdır "
        "(kanca %25, tempo %20, ses %15, altyazı %15, görüntü %10, içerik %15)."
    )
    if omitted:
        method += (
            f" Ölçülemeyen alt puanlar ({', '.join(omitted)}) dışarıda bırakıldı ve ağırlıklar kalan "
            "ölçümlere göre yeniden dağıtıldı."
        )
    method += " Yapay zekâ yorumu bu puana dahil değildir; ilgi ve izlenme oranı tahmindir."
    return OverallScore(value=value, label=_score_label(value), subscores=subscores, method=method)


# ---------------------------------------------------------------------------
# Öncelikli düzeltmeler
# ---------------------------------------------------------------------------


def _fix_title(issue: Issue) -> str:
    haystack = issue.title.lower()
    for keywords, title in FIX_TITLES:
        if any(keyword in haystack for keyword in keywords):
            return title
    return issue.title


def build_priority_fixes(issues: list[Issue]) -> list[PriorityFix]:
    if not issues:
        return []
    ordered = sorted(
        enumerate(issues),
        key=lambda pair: (SEVERITY_RANK[pair[1].severity], pair[1].start, pair[0]),
    )
    groups: list[dict[str, Any]] = []
    for _idx, issue in ordered:
        title = _fix_title(issue)
        existing = next((g for g in groups if g["title"] == title), None)
        if existing is not None:
            existing["issue_ids"].append(issue.id)
            existing["detail"].append(issue.how_to_fix)
            existing["start"] = min(existing["start"], issue.start) if existing["start"] is not None else issue.start
            existing["end"] = max(existing["end"], issue.end) if existing["end"] is not None else issue.end
            existing["severity"] = min(existing["severity"], SEVERITY_RANK[issue.severity])
        else:
            groups.append(
                {
                    "title": title,
                    "issue_ids": [issue.id],
                    "detail": [issue.how_to_fix],
                    "start": issue.start,
                    "end": issue.end,
                    "severity": SEVERITY_RANK[issue.severity],
                }
            )
    groups.sort(key=lambda g: (g["severity"], g["start"] if g["start"] is not None else 0.0))
    fixes: list[PriorityFix] = []
    for rank, group in enumerate(groups[:5], start=1):
        # Aynı başlıkta birleşen sorunlarda talimatları tekrarsız birleştir.
        details: list[str] = []
        for text in group["detail"]:
            if text not in details:
                details.append(text)
        fixes.append(
            PriorityFix(
                rank=rank,
                title=group["title"],
                detail=" ".join(details),
                issue_ids=group["issue_ids"],
                start=group["start"],
                end=group["end"],
                source="measurement",
            )
        )
    return fixes


def build_notes(result: AnalysisResult) -> list[str]:
    notes: list[str] = [
        "İlgi puanı ve izlenme oranı, ölçümlerden türetilen bir tahmindir; gerçek izleyici verisi değildir.",
        "Genel puan ve öncelikli düzeltmeler kodla hesaplanan ölçümlere dayanır; yapay zekâ yalnızca yorumlar.",
    ]
    transcript = result.transcript
    ocr = result.ocr
    visual = result.visual
    scenes = result.scenes
    subtitles = result.subtitles
    audio = result.audio

    if not result.video.has_audio:
        notes.append("Videoda ses akışı yok; ses, sessizlik, konuşma hızı ve müzik dengesi ölçümleri tespit edilemedi.")
    if transcript.status != "ok":
        notes.append(
            "Konuşma metni çıkarılamadı: "
            + (transcript.detail or "faster-whisper sonucu yok.")
            + " Transkripte bağlı ölçümler (konuşma hızı, dolgu kelime, altyazı gecikmesi, tekrar) 'tespit edilemedi' olarak işaretlendi."
        )
    elif not transcript.words:
        notes.append("Videoda konuşma tespit edilmedi; konuşmaya bağlı ölçümler (hız, dolgu, altyazı gecikmesi) uygulanamadı.")
    if ocr.status != "ok":
        notes.append(
            "Ekran yazıları okunamadı: "
            + (ocr.detail or "PaddleOCR sonucu yok.")
            + " Altyazı okuma hızı, taşma, gecikme ve yazım ölçümleri 'tespit edilemedi'."
        )
    elif not any(line.kind == "caption" for line in ocr.lines):
        notes.append(
            "OCR çalıştı ancak alt bölgede altyazı satırı bulunamadı; okuma hızı, taşma ve gecikme gibi altyazıya özgü ölçümler bu görüntü için hesaplanamadı."
        )
    if visual.status != "ok":
        notes.append(
            "Görüntü kareleri ölçülemedi: "
            + (visual.detail or "FFmpeg görüntü çözümü başarısız.")
            + " Netlik, ışık, hareket ve kadraj ölçümleri 'tespit edilemedi'."
        )
    if scenes.status != "ok":
        notes.append("Sahne kesmeleri tespit edilemedi: " + (scenes.detail or "PySceneDetect ve kare farkı verisi yok."))
    elif scenes.detail and "kare farkı sıçramalarından" in scenes.detail:
        notes.append(
            "Sahne kesmeleri PySceneDetect yerine kare farkı sıçramalarından tahmin edildi; kesme sayısı yaklaşıktır."
        )
    latency = subtitles.latency
    if subtitles.status == "ok" and latency.status != "ok":
        notes.append("Altyazı gecikmesi: " + (latency.detail or "eşleşen kelime bulunamadı."))
    if subtitles.status == "ok" and subtitles.spelling.status != "checked":
        notes.append("Yazım denetimi yapılamadı (altyazı satırı bulunamadı).")
    elif (
        subtitles.status == "ok"
        and subtitles.caption_count > 0
        and latency.status == "ok"
        and latency.total_words > 0
        and latency.matched_words / latency.total_words < 0.35
    ):
        notes.append(
            f"Altyazı gecikmesi yalnızca {latency.matched_words}/{latency.total_words} eşleşen kelimeye dayanıyor; "
            "altyazılar konuşmayı birebir yansıtmıyorsa gecikme tahmini güvenilirliği düşüktür."
        )
    music = audio.music_balance
    if audio.status == "ok" and music.status == "estimated":
        notes.append(
            "Müzik dengesi sezgisel tahmindir: konuşma dışı pencerelerde kalan ses enerjisi fon/müzik yatağı kabul edilir; "
            "kaynak ayrıştırma yapılmaz."
        )
    if audio.status == "ok" and music.status == "not_detected":
        notes.append("Konuşma aralarında belirgin bir müzik veya fon sesi bulunamadı.")
    if audio.status == "ok" and music.status == "unavailable":
        notes.append(
            "Müzik dengesi: " + (music.detail or "tespit edilemedi.")[:220]
        )
    if not result.video.is_vertical:
        notes.append(
            f"Video yatay ({result.video.width}×{result.video.height}); dikey kısa video akışı için 9:16 (1080×1920) önerilir."
        )
    notes.append(
        "Görüntü ölçümleri sezgisel eşikler kullanır: netlik Laplacian varyansı, karanlık/aydınlık ortalama parlaklık, "
        "kadraj güvenliği özne merkezinin konumu (yüz tespiti veya gradyan merkezi) ile değerlendirilir."
    )
    return notes


def synthesize(result: AnalysisResult, threshold: int = DEFAULT_THRESHOLD) -> AnalysisResult:
    """Tüm türetilmiş alanları doldurur ve sonucu döndürür (yerinde değiştirir)."""
    result.threshold = threshold
    curve = build_interest_curve(result, threshold)
    result.interest_curve = curve
    skip_second = compute_skip_second(curve, threshold)
    result.skip_second = skip_second
    duration = max(0.5, float(result.duration))
    result.predicted_retention = (
        max(0, min(100, int(round(skip_second / duration * 100)))) if skip_second is not None else 100
    )
    if curve and result.content.ending.status == "ok":
        tail = curve[-min(3, len(curve)) :]
        result.content.ending.mean_interest = round(sum(p.score for p in tail) / len(tail), 1)
    result.issues = collect_issues(result)
    result.score = build_score(result, result.issues)
    result.priority_fixes = build_priority_fixes(result.issues)
    existing = list(result.notes or [])
    for note in build_notes(result):
        if note not in existing:
            existing.append(note)
    result.notes = existing
    return result
