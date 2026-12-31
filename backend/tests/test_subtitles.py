from app.pipeline.subtitles import build_subtitle_metrics, compute_latency, collect_spelling
from app.schemas import OcrLine, OcrResult, Transcript, WordTimestamp


def _transcript(words: list[tuple[str, float, float]]) -> Transcript:
    return Transcript(
        status="ok",
        language="tr",
        text=" ".join(text for text, _s, _e in words),
        words=[WordTimestamp(text=text, start=start, end=end) for text, start, end in words],
    )


def _caption(line_id: str, text: str, start: float, end: float, **kwargs) -> OcrLine:
    duration = max(0.01, end - start)
    chars = len(text)
    return OcrLine(
        id=line_id,
        kind="caption",
        text=text,
        start=start,
        end=end,
        duration=round(duration, 2),
        chars=chars,
        cps=round(chars / duration, 2),
        confidence=kwargs.get("confidence", 0.92),
        box=kwargs.get("box"),
        flags=list(kwargs.get("flags", [])),
    )


def test_latency_exact_and_late_samples():
    transcript = _transcript(
        [
            ("bugün", 0.5, 0.7),
            ("hava", 1.0, 1.2),
            ("çok", 1.5, 1.7),
            ("güzel", 2.0, 2.4),
        ]
    )
    captions = [
        _caption("ocr-1", "Bugün hava", 0.7, 2.5),  # sırasıyla +200 ms ve -300 ms
        _caption("ocr-2", "çok güzel", 2.25, 4.0),  # sırasıyla +750 ms ve +250 ms
    ]
    latency = compute_latency(captions, transcript, sample_fps=2.0)
    assert latency.status == "ok"
    assert latency.resolution_ms == 500
    assert latency.total_words == 4
    assert latency.matched_words == 4
    lags = [sample.lag_ms for sample in latency.samples]
    assert lags == [200, -300, 750, 250]
    # 250 ms "geç" sayılmaz (eşik kesin büyük).
    assert latency.late_ratio == 0.25
    assert latency.mean_ms == 225.0
    assert latency.median_ms == 225.0
    assert latency.mean_abs_ms == 375.0


def test_latency_early_subtitle_negative_lag():
    transcript = _transcript([("merhaba", 1.0, 1.3), ("dünya", 2.0, 2.3)])
    captions = [_caption("ocr-1", "Merhaba dünya", 0.5, 3.0)]
    latency = compute_latency(captions, transcript, sample_fps=4.0)
    assert latency.status == "ok"
    assert [s.lag_ms for s in latency.samples] == [-500, -1500]
    assert latency.mean_ms == -1000.0
    assert latency.mean_abs_ms == 1000.0
    assert latency.late_ratio == 0.0


def test_latency_word_order_and_unmatched_words():
    transcript = _transcript(
        [
            ("bir", 0.0, 0.2),
            ("iki", 0.5, 0.7),
            ("üç", 1.0, 1.3),
        ]
    )
    # "iki" atlanmış, "üç" eşleşmeli; "fazla" eşleşmez.
    captions = [_caption("ocr-1", "Bir üç fazla", 0.4, 2.0)]
    latency = compute_latency(captions, transcript, sample_fps=5.0)
    assert latency.matched_words == 2
    assert latency.total_words == 3
    assert [(s.word, s.lag_ms) for s in latency.samples] == [("bir", 400), ("üç", -600)]
    assert latency.resolution_ms == 200


def test_latency_unavailable_cases():
    transcript = _transcript([("bir", 0.0, 0.2)])
    unavailable = compute_latency([], transcript, sample_fps=2.0)
    assert unavailable.status == "unavailable"
    assert "Altyazı satırı bulunamadı" in unavailable.detail

    no_match = compute_latency(
        [_caption("ocr-1", "tamamen alakasız", 0.0, 1.0)], transcript, sample_fps=2.0
    )
    assert no_match.status == "unavailable"
    assert "eşleştirilemedi" in no_match.detail

    no_transcript = compute_latency(
        [_caption("ocr-1", "bir", 0.0, 1.0)], Transcript(status="unavailable"), sample_fps=2.0
    )
    assert no_transcript.status == "unavailable"

    empty_transcript = compute_latency(
        [_caption("ocr-1", "bir", 0.0, 1.0)], _transcript([]), sample_fps=2.0
    )
    assert empty_transcript.status == "unavailable"
    assert "konuşma bulunamadı" in empty_transcript.detail


def test_build_subtitle_metrics_aggregates_flags_and_spelling():
    transcript = _transcript([("yanlız", 1.0, 1.2), ("geldim", 1.5, 1.8)])
    captions = [
        _caption("ocr-1", "Yanlız geldim", 1.2, 3.0, flags=["too_fast"], confidence=0.4),
        _caption("ocr-2", "birşey", 3.0, 3.2, flags=["too_short", "under_ui"]),
        _caption("ocr-3", "x", 4.0, 4.5),
    ]
    ocr = OcrResult(
        status="ok",
        sample_fps=2.0,
        frames_analyzed=20,
        lines=captions,
        detail=None,
    )
    metrics = build_subtitle_metrics(ocr, transcript)
    assert metrics.status == "ok"
    assert metrics.line_count == 3
    assert metrics.caption_count == 3
    assert metrics.max_chars == len("Yanlız geldim")
    assert metrics.max_cps == max(line.cps for line in captions)
    assert metrics.min_duration == 0.2
    assert metrics.flagged.too_fast == 1
    assert metrics.flagged.too_short == 1
    assert metrics.flagged.under_ui == 1
    assert metrics.latency.status == "ok"
    assert metrics.spelling.status == "checked"
    pairs = {(issue.wrong, issue.suggestion) for issue in metrics.spelling.issues}
    assert ("Yanlız", "yalnız") in pairs
    assert ("birşey", "bir şey") in pairs
    # Yazım bulgusu olan satırlara "spelling" bayrağı eklenir.
    assert "spelling" in captions[0].flags
    assert "spelling" in captions[1].flags
    assert "spelling" not in captions[2].flags


def test_subtitle_metrics_without_captions_reports_honest_detail():
    text_line = _caption("ocr-1", "Başlık yazısı", 0.0, 2.0)
    text_line.kind = "text"
    ocr = OcrResult(status="ok", sample_fps=2.0, frames_analyzed=10, lines=[text_line])
    transcript = _transcript([("başlık", 0.0, 0.3)])
    metrics = build_subtitle_metrics(ocr, transcript)
    assert metrics.status == "ok"
    assert metrics.line_count == 1
    assert metrics.caption_count == 0
    assert metrics.latency.status == "unavailable"
    assert metrics.spelling.status == "unavailable"
    assert "altyazı olarak konumlanan yazı bulunamadı" in metrics.detail


def test_subtitle_metrics_propagates_ocr_unavailable():
    ocr = OcrResult(status="unavailable", sample_fps=2.0, detail="PaddleOCR yok")
    metrics = build_subtitle_metrics(ocr, _transcript([("bir", 0.0, 0.2)]))
    assert metrics.status == "unavailable"
    assert metrics.detail == "PaddleOCR yok"
    assert metrics.latency.status == "unavailable"
    assert metrics.spelling.status == "unavailable"


def test_collect_spelling_uses_transcript_words_to_suppress_false_positives():
    transcript = _transcript([("kahvemı", 0.0, 0.3)])
    caption = _caption("ocr-1", "kahvemı", 0.0, 1.0)
    result = collect_spelling([caption], transcript)
    assert result.status == "checked"
    assert result.issues == []
