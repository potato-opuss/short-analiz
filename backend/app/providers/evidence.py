"""Yapay zekâya gönderilecek kanıt paketi, kare çıkarımı, istem ve JSON ayrıştırma."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from ..config import Settings
from ..schemas import AnalysisResult, Issue, Severity
from ..pipeline.media import MediaToolError, run_command
from .base import InputFrame, ProviderError, clean_json_text

SYSTEM_PROMPT = (
    "Sen kısa dikey videolar (Shorts/Reels/TikTok tarzı) için izleyici tutma ve kurgu "
    "danışmanısın. Sana bir Türkçe kısa video analiz hattının KODLA ölçtüğü veriler ve "
    "videodan alınmış örnek kareler verilir. Ölçümler kod tarafından yapılmıştır; senin "
    "görevin yorumlamak, önceliklendirmek ve ölçümlerin söylemediklerini (hikâye akışı, "
    "kanca ile içerik uyumu, kapanış etkisi, izleyici psikolojisi) yorumlamaktır.\n"
    "Kurallar:\n"
    "1) VERİLERDE OLMAYAN SAYI, SÜRE, ORAN VEYA ÖLÇÜM UYDURMA. Bir şey ölçülmemişse "
    "'tespit edilemedi' de; ölçüm durumu unavailable/error ise onu ölçülmüş gibi konuşma.\n"
    "2) İlgi puanı ve izlenme oranı gerçek izleyici verisi değil, ölçümlerden türetilmiş bir "
    "tahmindir; bunu yorumlarında gerçek izleyici davranışı gibi sunma.\n"
    "3) Genel puanı ve ölçülen sorunları yeniden hesaplama; onları veri olarak kullan.\n"
    "4) Sorunlar için verilen saniye aralıklarını videonun süresi içinde tut ve kanıt "
    "olarak yalnızca verilen ölçümlere veya karelerde gerçekten gördüklerine dayan.\n"
    "5) Yanıtın YALNIZCA geçerli bir JSON nesnesi olsun; markdown, kod bloğu veya "
    "açıklama ekleme.\n"
    "6) Türkçe, net ve uygulanabilir yaz. Aşağılayıcı dil kullanma; her sorunda neyin "
    "yanlış olduğunu, neden ilgiyi düşürdüğünü ve nasıl düzeltileceğini somut anlat.\n"
)

SCHEMA_HINT = """{
  "summary": "Videonun güçlü ve zayıf yanlarını özetleyen 2-4 cümle",
  "strengths": ["en fazla 4 kısa güçlü yön"],
  "caveats": ["en fazla 4 kısa sınırlama/uyarı; ölçülemeyenler dahil"],
  "priority_fixes": [
    {
      "title": "kısa eylem başlığı",
      "detail": "nasıl uygulanacağına dair 1-2 cümle",
      "issue_ids": ["mevcut bir sorun kimliği veya kendi eklediğin AI sorununun başlığıyla eşleşen kimlik"],
      "start": 0,
      "end": 3
    }
  ],
  "issues": [
    {
      "title": "kısa sorun başlığı",
      "start": 0,
      "end": 3,
      "severity": "low | medium | high | critical",
      "what": "ne yanlış",
      "why": "neden ilgiyi düşürüyor",
      "how_to_fix": "nasıl düzeltilir"
    }
  ]
}"""


def _round(value: Any, digits: int = 2) -> Any:
    if isinstance(value, float) and math.isfinite(value):
        return round(value, digits)
    return value


def build_evidence(result: AnalysisResult) -> dict[str, Any]:
    """Sonuçtan yapay zekâya gönderilecek sıkı ve ölçüm odaklı kanıt paketini üretir."""
    video = result.video
    transcript = result.transcript
    ocr = result.ocr
    audio = result.audio
    subtitles = result.subtitles
    scenes = result.scenes
    visual = result.visual
    hook = result.hook
    content = result.content
    ending = content.ending
    music = audio.music_balance
    latency = subtitles.latency

    measured_issues = [issue for issue in result.issues if issue.source == "measurement"][:40]
    issues_payload = [
        {
            "id": issue.id,
            "kategori": issue.category,
            "baslik": issue.title,
            "baslangic": issue.start,
            "bitis": issue.end,
            "siddet": issue.severity,
            "ne": issue.what,
            "neden": issue.why[:220],
            "nasil_duzeltilir": issue.how_to_fix[:260],
            "kanit": issue.evidence[:260],
        }
        for issue in measured_issues
    ]

    curve_scores = ", ".join(f"{point.second}:{point.score}" for point in result.interest_curve)
    notable_seconds = []
    for point in result.interest_curve:
        negative = sum(f.delta for f in point.factors if f.delta < 0)
        if point.score < result.threshold or point.flags or negative <= -6:
            notable_seconds.append(
                {
                    "saniye": point.second,
                    "puan": point.score,
                    "durum": point.state,
                    "bayraklar": point.flags,
                    "nedenler": point.reasons[:5],
                }
            )
    if len(notable_seconds) > 18:
        # En düşük puanlı ve bayraklı saniyeleri öncele.
        notable_seconds.sort(key=lambda item: (item["puan"], -len(item["bayraklar"]), item["saniye"]))
        notable_seconds = sorted(notable_seconds[:18], key=lambda item: item["saniye"])

    evidence: dict[str, Any] = {
        "video": {
            "sure_sn": _round(video.duration),
            "genislik": video.width,
            "yukseklik": video.height,
            "fps": _round(video.fps, 2),
            "en_boy_orani": _round(video.aspect_ratio, 4),
            "dikey": video.is_vertical,
            "ses_var": video.has_audio,
            "video_kodek": video.video_codec,
            "ses_kodek": video.audio_codec,
            "boyut_mb": _round(video.size_bytes / (1024 * 1024), 1),
        },
        "genel_puan": {
            "deger": result.score.value,
            "etiket": result.score.label,
            "alt_puanlar": [
                {"anahtar": sub.key, "etiket": sub.label, "puan": sub.score, "detay": sub.detail[:220]}
                for sub in result.score.subscores
            ],
            "yontem": result.score.method[:300],
        },
        "ilgi_egrisi": {
            "esik": result.threshold,
            "puanlar_saniye_puan": curve_scores,
            "atlama_saniyesi": result.skip_second,
            "tahmini_izlenme_yuzdesi": result.predicted_retention,
            "dikkat_ceken_saniyeler": notable_seconds,
            "not": "Puanlar ölçümlerden türetilmiş tahmindir; gerçek izleyici verisi değildir.",
        },
        "kanca": {
            "durum": hook.status,
            "puan": hook.score if hook.status == "ok" else None,
            "konusma_baslangici_sn": hook.speech_onset,
            "ilk_kelimeler": hook.first_words[:220],
            "ilk_3_sn_kelime_sayisi": hook.word_count,
            "soru_var": hook.has_question,
            "rakam_var": hook.has_number,
            "ekran_yazilari": [
                {"baslangic": o.start, "bitis": o.end, "metin": o.text[:140]}
                for o in hook.text_overlays[:5]
            ],
            "ilk_3_sn_kesme": hook.cuts_in_first_3s,
            "ortalama_hareket": _round(hook.mean_motion, 4),
            "faktorler": [{"etiket": f.label, "delta": f.delta} for f in hook.factors],
            "detay": hook.detail,
        },
        "ses": {
            "durum": audio.status,
            "entegre_lufs": audio.integrated_lufs,
            "true_peak_dbtp": audio.true_peak_db,
            "loudness_range_lu": audio.loudness_range_lu,
            "ortalama_ses_db": audio.mean_volume_db,
            "tepe_ses_db": audio.max_volume_db,
            "konusma_hizi_kelime_dk": audio.speech_rate_wpm,
            "duraklar_dahil_hiz_kelime_dk": audio.pace_including_pauses_wpm,
            "kelime_sayisi": audio.word_count,
            "aktif_konusma_sn": audio.active_speech_seconds,
            "konusma_araligi_sn": audio.total_speech_span_seconds,
            "sessizlik_toplam_sn": audio.silence_total_seconds,
            "en_uzun_sessizlik_sn": audio.longest_silence_seconds,
            "sessizlikler": [
                {"baslangic": s.start, "bitis": s.end, "sure": s.duration}
                for s in sorted(audio.silence_segments, key=lambda s: -s.duration)[:6]
            ],
            "dolgu_kelimeler": [
                {"kelime": f.word, "adet": f.count, "saniyeler": f.seconds[:8]}
                for f in audio.fillers[:8]
            ],
            "dolgu_toplam": audio.filler_count,
            "dolgu_orani": audio.filler_ratio,
            "muzik_dengesi": {
                "durum": music.status,
                "karar": music.verdict,
                "muzik_rms_db": music.music_rms_db,
                "konusma_rms_db": music.speech_rms_db,
                "fark_db": music.music_ratio_db,
                "detay": music.detail,
            },
            "detay": audio.detail,
            "olculemeyen": None if audio.status == "ok" else "tespit edilemedi",
        },
        "altyazi": {
            "durum": subtitles.status,
            "satir_sayisi": subtitles.line_count,
            "altyazi_sayisi": subtitles.caption_count,
            "en_uzun_satir_karakter": subtitles.max_chars,
            "ortalama_okuma_hizi_kar_sn": subtitles.avg_cps,
            "en_yuksek_okuma_hizi_kar_sn": subtitles.max_cps,
            "ortalama_ekran_suresi_sn": subtitles.avg_duration,
            "en_kisa_ekran_suresi_sn": subtitles.min_duration,
            "bayrak_sayilari": subtitles.flagged.dict(),
            "gecikme": {
                "durum": latency.status,
                "ortalama_ms": latency.mean_ms,
                "ortanca_ms": latency.median_ms,
                "ortalama_mutlak_ms": latency.mean_abs_ms,
                "gec_orani": latency.late_ratio,
                "cozunurluk_ms": latency.resolution_ms,
                "eslesen_kelime": latency.matched_words,
                "toplam_kelime": latency.total_words,
                "detay": latency.detail,
            },
            "yazim_bulgulari": [
                {"satir": item.line_id, "yanlis": item.wrong, "onerilen": item.suggestion}
                for item in subtitles.spelling.issues[:8]
            ],
            "ocr_satirlari": [
                {
                    "id": line.id,
                    "tur": line.kind,
                    "metin": line.text[:120],
                    "baslangic": line.start,
                    "bitis": line.end,
                    "krs": line.cps,
                    "bayraklar": line.flags,
                }
                for line in ocr.lines[:25]
            ]
            if ocr.status == "ok"
            else [],
            "detay": subtitles.detail or ocr.detail,
            "olculemeyen": None if subtitles.status == "ok" else "tespit edilemedi",
        },
        "sahne": {
            "durum": scenes.status,
            "kesme_sayisi": scenes.cut_count,
            "kesmeler_sn": scenes.cuts[:40],
            "saniyede_kesme": scenes.cuts_per_second,
            "ortalama_cekim_sn": scenes.avg_scene_duration,
            "en_uzun_cekim_sn": scenes.longest_scene_seconds,
            "durgun_araliklar": [
                {"baslangic": s.start, "bitis": s.end, "sure": s.duration}
                for s in scenes.static_segments[:6]
            ],
            "en_uzun_durgun_sn": scenes.longest_static_seconds,
            "detay": scenes.detail,
        },
        "goruntu": {
            "durum": visual.status,
            "orneklenen_kare": visual.sampled_frames,
            "ortalama_parlaklik": visual.brightness_avg,
            "ortalama_netlik": visual.sharpness_avg,
            "bulanik_saniyeler": visual.blurry_seconds[:30],
            "karanlik_saniyeler": visual.dark_seconds[:30],
            "asiri_pozanmis_saniyeler": visual.overexposed_seconds[:30],
            "guvensiz_kadraj_saniyeler": visual.framing_unsafe_seconds[:30],
            "netlik_esigi": visual.blur_threshold,
            "karanlik_esigi": visual.dark_threshold,
            "asiri_pozlama_esigi": visual.overexposed_threshold,
            "detay": visual.detail,
        },
        "icerik": {
            "durum": content.status,
            "kelime_sayisi": content.word_count,
            "tekrar_eden_ifadeler": [
                {"ifade": p.phrase, "adet": p.count, "saniyeler": p.seconds[:8]}
                for p in content.repeated_phrases[:6]
            ],
            "kapanis": {
                "durum": ending.status,
                "cta_var": ending.cta_detected,
                "cta_kaliplari": ending.cta_phrases,
                "son_kelimeler": ending.last_words[:240],
                "son_saniyeler_ilgi_tahmini": ending.mean_interest,
                "sondaki_sessizlik_sn": ending.trailing_silence_seconds,
                "detay": ending.detail,
            },
            "detay": content.detail,
        },
        "transkript": {
            "durum": transcript.status,
            "dil": transcript.language,
            "dil_olasiligi": transcript.language_probability,
            "metin": transcript.text[:2400],
            "kelime_sayisi": len(transcript.words),
            "detay": transcript.detail,
        },
        "olculen_sorunlar": issues_payload,
        "notlar": [note[:300] for note in result.notes[:14]],
    }
    return evidence


def build_generation_prompt(result: AnalysisResult, frames: list[InputFrame]) -> tuple[str, str]:
    """Sistem ve kullanıcı istemini üretir."""
    evidence = build_evidence(result)
    if frames:
        frame_times = ", ".join(f"{frame.time:.1f} sn" for frame in frames)
        frame_note = (
            f"Videodan kronolojik sırayla {len(frames)} örnek kare eklenmiştir. "
            f"Karelerin yaklaşık zamanları: {frame_times}."
        )
    else:
        frame_note = (
            "Bu istekte kare eklenemedi (kare çıkarımı başarısız oldu); yalnızca ölçüm verilerini kullan."
        )
    duration = result.duration
    user_prompt = (
        "Aşağıda bir kısa dikey video için kodla ölçülmüş veriler ve görev talimatları var.\n"
        f"{frame_note}\n"
        "Görev:\n"
        "- Videonun güçlü yanlarını, ilgiyi düşüren noktaları ve ölçümlerin gösterdiği en önemli "
        "sorunları yorumla.\n"
        "- Ölçülen sorunlara ek olarak, yalnızca karelerde ve transkriptte gördüğün hikâye akışı, "
        "anlatım düzeni veya kapanışla ilgili en fazla 2 yeni içgörü ekleyebilirsin; bunları "
        "uydurma sayılarla destekleme.\n"
        "- 'priority_fixes' en fazla 5 madde olsun; her maddeyi mevcut bir sorunun id'sine veya "
        "kendi eklediğin sorunun başlığına bağla. Mevcut id'ler ölçülen_sorunlar listesindedir; "
        "kendi eklediğin sorunlar için başlıklarını issue_ids alanına yaz.\n"
        "- Ölçülemeyen bir şey hakkında yorum yaparken 'tespit edilemedi' ifadesini kullan.\n"
        f"- Tüm başlangıç/bitiş saniyeleri 0 ile {duration:.2f} arasında olmalı.\n"
        f"JSON şeması:\n{SCHEMA_HINT}\n\n"
        "ÖLÇÜM VERİLERİ (JSON):\n"
        + json.dumps(evidence, ensure_ascii=False, indent=1, default=str)
    )
    return SYSTEM_PROMPT, user_prompt


def extract_ai_frames(src: Path, result: AnalysisResult, settings: Settings) -> list[InputFrame]:
    """Videodan eşit aralıklı, küçültülmüş JPEG kareleri çıkarır."""
    duration = max(0.5, float(result.video.duration))
    video = result.video
    wanted = int(max(1, min(settings.ai_max_frames, math.ceil(min(duration, 90.0) / 2.0))))
    if duration < 2.0:
        wanted = 1
    out_dir = src.parent / "ai_frames"
    try:
        if out_dir.exists():
            for old in out_dir.glob("*.jpg"):
                old.unlink(missing_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        return []
    long_edge = max(video.width, video.height)
    factor = min(1.0, settings.ai_frame_max_edge / max(1, long_edge))
    out_w = max(2, int(round(video.width * factor / 2.0)) * 2)
    out_h = max(2, int(round(video.height * factor / 2.0)) * 2)
    fps = max(0.05, wanted / duration)
    quality = settings.ai_frame_jpeg_quality
    qscale = int(max(2, min(31, round(31 - (quality - 40) * (29.0 / 55.0)))))
    try:
        proc = run_command(
            [
                settings.ffmpeg_bin,
                "-y",
                "-v",
                "error",
                "-i",
                str(src),
                "-an",
                "-vf",
                f"fps={fps:.5f},scale={out_w}:{out_h}",
                "-frames:v",
                str(wanted),
                "-q:v",
                str(qscale),
                str(out_dir / "frame_%03d.jpg"),
            ],
            timeout=settings.ffmpeg_timeout_seconds,
        )
    except MediaToolError:
        return []
    if proc.returncode != 0:
        return []
    files = sorted(out_dir.glob("frame_*.jpg"))[:wanted]
    frames: list[InputFrame] = []
    for index, path in enumerate(files):
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if not data:
            continue
        stamp = min(duration, (index + 0.5) / fps)
        frames.append(InputFrame(time=round(stamp, 2), data=data, mime="image/jpeg"))
    return frames


def strip_frames(frames_dir: Path) -> None:
    """Geçici kare dosyalarını temizler."""
    try:
        if frames_dir.exists():
            for old in frames_dir.glob("*.jpg"):
                old.unlink(missing_ok=True)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Yapay zekâ JSON yanıtının doğrulanması
# ---------------------------------------------------------------------------

SEVERITY_ALIASES = {
    "critical": "critical",
    "kritik": "critical",
    "high": "high",
    "yüksek": "high",
    "yuksek": "high",
    "medium": "medium",
    "orta": "medium",
    "low": "low",
    "düşük": "low",
    "dusuk": "low",
}


@dataclass
class CommentaryIssue:
    title: str
    start: float
    end: float
    severity: Severity
    what: str
    why: str
    how_to_fix: str


@dataclass
class CommentaryFix:
    title: str
    detail: str
    issue_ids: list[str] = field(default_factory=list)
    start: Optional[float] = None
    end: Optional[float] = None


@dataclass
class ParsedCommentary:
    summary: str
    strengths: list[str]
    caveats: list[str]
    issues: list[CommentaryIssue]
    priority_fixes: list[CommentaryFix]


def _extract_json_object(text: str) -> Optional[dict[str, Any]]:
    cleaned = clean_json_text(text)
    if not cleaned:
        return None
    candidates = [cleaned]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        candidates.append(cleaned[start : end + 1])
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except Exception:
            continue
        if isinstance(data, dict):
            return data
    # Dengesiz parantezleri elle onarmayı denemeden ikinci bir tarama yap.
    decoder = json.JSONDecoder()
    for index, char in enumerate(cleaned):
        if char != "{":
            continue
        try:
            data, _end = decoder.raw_decode(cleaned[index:])
        except Exception:
            continue
        if isinstance(data, dict):
            return data
    return None


def _as_text(value: Any, max_chars: int = 600) -> str:
    if isinstance(value, str):
        return " ".join(value.split())[:max_chars]
    return ""


def _as_text_list(value: Any, max_items: int = 6, max_chars: int = 400) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    items: list[str] = []
    for entry in value:
        text = _as_text(entry, max_chars)
        if text and text not in items:
            items.append(text)
        if len(items) >= max_items:
            break
    return items


def _as_number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, str):
        try:
            number = float(value.strip().replace(",", "."))
        except ValueError:
            return None
        return number if math.isfinite(number) else None
    return None


def _normalize_severity(value: Any) -> Severity:
    if isinstance(value, str):
        mapped = SEVERITY_ALIASES.get(value.strip().lower())
        if mapped:
            return mapped  # type: ignore[return-value]
    return "medium"


def parse_commentary(text: str, duration: float) -> ParsedCommentary:
    """Modelin metnini yapılandırılmış yoruma dönüştürür; geçersizse hata verir."""
    data = _extract_json_object(text)
    if data is None:
        raise ProviderError("ai_provider_error")
    summary = _as_text(data.get("summary"), 1400)
    if not summary:
        raise ProviderError("ai_provider_error")
    strengths = _as_text_list(data.get("strengths"), max_items=5)
    caveats = _as_text_list(data.get("caveats"), max_items=5)
    safe_duration = max(0.5, float(duration))

    issues: list[CommentaryIssue] = []
    raw_issues = data.get("issues")
    if isinstance(raw_issues, list):
        for item in raw_issues:
            if not isinstance(item, dict):
                continue
            title = _as_text(item.get("title"), 140)
            what = _as_text(item.get("what"), 600)
            how_to_fix = _as_text(item.get("how_to_fix") or item.get("howToFix"), 700)
            if not title or not what or not how_to_fix:
                continue
            why = _as_text(item.get("why"), 600) or "Bu nokta izleyici ilgisini düşürebilir."
            start_raw = _as_number(item.get("start"))
            end_raw = _as_number(item.get("end"))
            start = max(0.0, min(safe_duration - 0.01, start_raw if start_raw is not None else 0.0))
            end_default = min(safe_duration, start + 2.0)
            end = max(start + 0.01, min(safe_duration, end_raw if end_raw is not None else end_default))
            if end <= start:
                end = min(safe_duration, start + 0.01)
            issues.append(
                CommentaryIssue(
                    title=title,
                    start=round(start, 2),
                    end=round(end, 2),
                    severity=_normalize_severity(item.get("severity")),
                    what=what,
                    why=why,
                    how_to_fix=how_to_fix,
                )
            )
            if len(issues) >= 4:
                break

    fixes: list[CommentaryFix] = []
    raw_fixes = data.get("priority_fixes")
    if not isinstance(raw_fixes, list):
        raw_fixes = data.get("priorityFixes")
    if isinstance(raw_fixes, list):
        for item in raw_fixes:
            if not isinstance(item, dict):
                continue
            title = _as_text(item.get("title"), 160)
            detail = _as_text(item.get("detail"), 700)
            if not title or not detail:
                continue
            raw_ids = item.get("issue_ids")
            if raw_ids is None:
                raw_ids = item.get("related_issue_ids")
            ids: list[str] = []
            if isinstance(raw_ids, str):
                raw_ids = [raw_ids]
            if isinstance(raw_ids, list):
                for value in raw_ids:
                    if isinstance(value, str) and value.strip() and value.strip() not in ids:
                        ids.append(value.strip()[:80])
            start_val = _as_number(item.get("start"))
            end_val = _as_number(item.get("end"))
            start = (
                max(0.0, min(safe_duration - 0.1, start_val)) if start_val is not None else None
            )
            end = max(0.0, min(safe_duration, end_val)) if end_val is not None else None
            if start is not None and end is not None and end <= start:
                end = min(safe_duration, start + 0.5)
            fixes.append(CommentaryFix(title=title, detail=detail, issue_ids=ids, start=start, end=end))
            if len(fixes) >= 5:
                break

    return ParsedCommentary(
        summary=summary,
        strengths=strengths,
        caveats=caveats,
        issues=issues,
        priority_fixes=fixes,
    )


def evidence_issues(result: AnalysisResult) -> list[Issue]:
    return [issue for issue in result.issues if issue.source == "measurement"]
