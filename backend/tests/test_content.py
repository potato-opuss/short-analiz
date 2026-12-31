from app.pipeline.content import (
    build_content_metrics,
    build_ending_metrics,
    build_hook_metrics,
    detect_cta,
    find_repeated_phrases,
)
from app.schemas import (
    AudioMetrics,
    FrameMetric,
    HookOverlay,
    OcrLine,
    OcrResult,
    SceneMetrics,
    SilenceSegment,
    Transcript,
    VisualMetrics,
    WordTimestamp,
)


def _transcript(text: str, start: float = 0.0, step: float = 0.25) -> Transcript:
    tokens = text.split()
    words = [
        WordTimestamp(text=token, start=round(start + i * step, 3), end=round(start + i * step + 0.2, 3))
        for i, token in enumerate(tokens)
    ]
    return Transcript(status="ok", language="tr", text=text, words=words)


def _ocr_text(text: str, start: float, end: float, kind: str = "text") -> OcrResult:
    return OcrResult(
        status="ok",
        sample_fps=2.0,
        frames_analyzed=10,
        lines=[
            OcrLine(
                id="ocr-1",
                kind=kind,
                text=text,
                start=start,
                end=end,
                duration=round(end - start, 2),
                chars=len(text),
                cps=round(len(text) / max(0.01, end - start), 2),
                confidence=0.9,
                language="tr",
            )
        ],
    )


def _unavailable_ocr() -> OcrResult:
    return OcrResult(status="unavailable", sample_fps=2.0, detail="OCR yok")


def _audio_unavailable() -> AudioMetrics:
    return AudioMetrics(status="unavailable", detail="Ses yok")


def test_hook_strong_opening_gets_high_score():
    transcript = _transcript("Bu tarifi 5 dakikada nasıl yapacağınızı göstereyim mi?", step=0.2)
    ocr = _ocr_text("5 DAKİKADA TARİF", 0.0, 2.5)
    scenes = SceneMetrics(
        status="ok", cuts=[0.8, 1.6, 2.4], cut_count=3, cuts_per_second=0.5, avg_scene_duration=1.0
    )
    visual = VisualMetrics(
        status="ok",
        sampled_frames=12,
        frames=[FrameMetric(second=s, motion=0.08) for s in range(4)],
    )
    hook = build_hook_metrics(transcript, ocr, scenes, visual, _audio_unavailable(), duration=10.0)
    assert hook.status == "ok"
    assert hook.speech_onset == 0.0
    assert hook.has_question is True
    assert hook.has_number is True
    assert hook.word_count >= 8
    assert hook.cuts_in_first_3s == 3
    assert hook.mean_motion == 0.08
    assert len(hook.text_overlays) == 1
    assert hook.score >= 85
    labels = {factor.label for factor in hook.factors}
    assert any("soru" in label.lower() for label in labels)
    assert any("sahne kesmesi" in label for label in labels)
    assert any("ekran yazısı" in label for label in labels)


def test_hook_late_speech_and_static_frame_gets_low_score():
    transcript = _transcript("Merhaba arkadaşlar bugün sizlere bir tarif göstereceğim", start=2.0, step=0.2)
    scenes = SceneMetrics(status="ok", cuts=[], cut_count=0, cuts_per_second=0.0)
    visual = VisualMetrics(
        status="ok",
        sampled_frames=12,
        frames=[FrameMetric(second=s, motion=0.001) for s in range(4)],
    )
    hook = build_hook_metrics(transcript, _unavailable_ocr(), scenes, visual, _audio_unavailable(), duration=10.0)
    assert hook.status == "ok"
    assert hook.speech_onset == 2.0
    assert hook.word_count <= 5  # 2.0-3.0 sn arası kelimeler
    assert hook.score < 40
    labels = {factor.label for factor in hook.factors}
    assert any("geç başlıyor" in label for label in labels)
    assert "İlk saniyelerde görüntü durağan" in labels
    assert "İlk 3 saniyede sahne kesmesi yok" in labels


def test_hook_question_only_in_overlay():
    transcript = _transcript("Merhaba arkadaşlar hoş geldiniz", start=0.0, step=0.2)
    ocr = _ocr_text("Hangisi daha iyi?", 0.0, 2.0)
    scenes = SceneMetrics(status="ok", cuts=[1.0, 2.0], cut_count=2)
    visual = VisualMetrics(status="ok", frames=[FrameMetric(second=0, motion=0.02)])
    hook = build_hook_metrics(transcript, ocr, scenes, visual, _audio_unavailable(), duration=8.0)
    assert hook.has_question is True
    labels = {factor.label for factor in hook.factors}
    assert "Soru ekran yazısında" in labels


def test_hook_unavailable_when_no_measurement():
    hook = build_hook_metrics(
        Transcript(status="unavailable"),
        _unavailable_ocr(),
        SceneMetrics(status="unavailable"),
        VisualMetrics(status="unavailable"),
        _audio_unavailable(),
        duration=8.0,
    )
    assert hook.status == "unavailable"
    assert hook.score == 0
    assert "tespit" in (hook.detail or "").lower() or "yeterli veri yok" in (hook.detail or "").lower()


def test_hook_caps_at_100_with_overlay_question_and_motion():
    transcript = _transcript("Nasıl 3 adımda yapılır?", step=0.15)
    ocr = _ocr_text("3 ADIMDA NASIL?", 0.0, 2.0)
    scenes = SceneMetrics(status="ok", cuts=[0.5, 1.0, 1.5])
    visual = VisualMetrics(status="ok", frames=[FrameMetric(second=0, motion=0.2)])
    hook = build_hook_metrics(transcript, ocr, scenes, visual, _audio_unavailable(), duration=6.0)
    assert 0 <= hook.score <= 100
    assert hook.text_overlays[0].text == "3 ADIMDA NASIL?"


def test_find_repeated_phrases_selects_most_frequent_longest():
    text = (
        "her sabah bir fincan kahve içiyorum her sabah bir fincan kahve içiyorum "
        "her sabah bir fincan kahve içiyorum sonra başka şeyler yapıyorum"
    )
    transcript = _transcript(text, step=0.2)
    phrases = find_repeated_phrases(transcript)
    assert phrases
    top = phrases[0]
    assert top.phrase == "bir fincan kahve içiyorum"
    assert top.count == 3
    assert len(top.seconds) == 3
    # Daha kısa iç kalıplar uzun kalıbın içinde olduğu için seçilmez.
    keys = {p.phrase for p in phrases}
    assert "sabah bir" not in keys
    assert "fincan kahve" not in keys


def test_find_repeated_phrases_ignores_stopword_only_repetition():
    transcript = _transcript("bir bu ve da bir bu ve da bir bu ve da bir bu ve da")
    assert find_repeated_phrases(transcript) == []


def test_find_repeated_phrases_requires_three_occurrences():
    transcript = _transcript("çok özel tarif çok özel tarif başka cümle")
    assert find_repeated_phrases(transcript) == []


def test_find_repeated_phrases_non_ok_or_short():
    assert find_repeated_phrases(Transcript(status="unavailable")) == []
    assert find_repeated_phrases(Transcript(status="ok", words=[])) == []


def test_detect_cta_patterns():
    phrases = detect_cta("Videoyu beğenmeyi ve abone olmayı unutmayın")
    assert "abone olmayı unutmayın" in phrases
    assert "beğen" in phrases
    assert detect_cta("Tarifi kaydetmeyi unutmayın") == ["kaydet"]
    assert detect_cta("Yorumlara yazın") == ["yorumlara yazın"]
    assert detect_cta("Bugün hava çok güzel") == []
    assert detect_cta("Yorum yap, abone ol") == ["abone ol", "yorum yap"]
    assert detect_cta("Yorum yapmayı unutma, abone ol") == ["abone ol", "yorum"]
    assert detect_cta("Kanala abone ol") == ["abone ol", "kanala"]
    assert detect_cta("Beğen") == ["beğen"]
    assert detect_cta("Beğenmeyi unutmayın") == ["beğenmeyi unutmayın"]
    assert detect_cta("Bu tarifi kaydetmeyi unutmayın") == ["kaydet"]


def test_ending_metrics_detects_cta_and_trailing_silence():
    transcript = _transcript(
        "Bu videoyu faydalı bulduysan beğenmeyi ve abone olmayı unutmayın", start=8.0, step=0.3
    )
    audio = AudioMetrics(
        status="ok",
        silence_segments=[SilenceSegment(start=11.4, end=12.0, duration=0.6)],
        silence_total_seconds=0.6,
        longest_silence_seconds=0.6,
    )
    ending = build_ending_metrics(transcript, _unavailable_ocr(), audio, duration=12.0)
    assert ending.status == "ok"
    assert ending.cta_detected is True
    assert "abone olmayı unutmayın" in ending.cta_phrases
    assert ending.last_words.endswith("unutmayın")
    assert ending.trailing_silence_seconds == 0.6


def test_ending_metrics_uses_ocr_text_and_no_cta():
    ocr = _ocr_text("Takip et ve paylaş", 9.0, 11.0)
    transcript = _transcript("Bugün hava çok güzel", start=0.0, step=0.3)
    ending = build_ending_metrics(transcript, ocr, _audio_unavailable(), duration=12.0)
    assert ending.cta_detected is True
    assert "takip et" in ending.cta_phrases
    assert "paylaş" in ending.cta_phrases
    assert ending.trailing_silence_seconds == 0.0


def test_ending_metrics_unavailable_without_text():
    ending = build_ending_metrics(Transcript(status="unavailable"), _unavailable_ocr(), _audio_unavailable(), 12.0)
    assert ending.status == "unavailable"
    assert ending.cta_detected is False
    assert "tespit edilemedi" in (ending.detail or "")


def test_build_content_metrics_with_transcript():
    transcript = _transcript(
        "her sabah bir kahve içiyorum her sabah bir kahve içiyorum her sabah bir kahve içiyorum kaydetmeyi unutma",
        start=7.0,
        step=0.2,
    )
    content = build_content_metrics(transcript, _unavailable_ocr(), _audio_unavailable(), duration=12.0)
    assert content.status == "ok"
    assert content.word_count == len(transcript.words)
    assert content.repeated_phrases
    assert content.ending.status == "ok"
    assert content.ending.cta_detected is True


def test_build_content_metrics_unavailable_without_transcript():
    content = build_content_metrics(Transcript(status="unavailable"), _unavailable_ocr(), _audio_unavailable(), 12.0)
    assert content.status == "unavailable"
    assert content.word_count == 0
    assert content.repeated_phrases == []
    assert content.ending.status == "unavailable"
    assert "tespit edilemedi" in (content.detail or "")


def test_hook_overlay_window_filters_outside_and_captions():
    inside = HookOverlay(start=0.5, end=2.0, text="içeride")
    ocr = OcrResult(
        status="ok",
        sample_fps=2.0,
        lines=[
            OcrLine(id="a", kind="text", text="içeride", start=0.5, end=2.0, duration=1.5, chars=7, cps=4.7, confidence=0.9),
            OcrLine(id="b", kind="text", text="dışarıda", start=5.0, end=6.0, duration=1.0, chars=8, cps=8.0, confidence=0.9),
            OcrLine(id="c", kind="caption", text="altyazı", start=0.5, end=2.0, duration=1.5, chars=7, cps=4.7, confidence=0.9),
        ],
    )
    hook = build_hook_metrics(
        _transcript("Merhaba bugün nasılsınız arkadaşlar", start=0.0, step=0.2),
        ocr,
        SceneMetrics(status="ok", cuts=[1.0]),
        VisualMetrics(status="ok", frames=[FrameMetric(second=0, motion=0.02)]),
        _audio_unavailable(),
        duration=10.0,
    )
    assert [overlay.text for overlay in hook.text_overlays] == ["içeride"]
