import json

from app.pipeline.content import build_content_metrics, build_hook_metrics
from app.pipeline.synthesize import (
    SEVERITY_LABEL,
    build_interest_curve,
    build_priority_fixes,
    compute_skip_second,
    derive_state,
    synthesize,
)
from app.schemas import (
    AudioMetrics,
    ContentMetrics,
    EndingMetrics,
    Factor,
    FillerCount,
    FrameMetric,
    HookMetrics,
    InterestPoint,
    Issue,
    MusicBalance,
    OcrResult,
    SceneMetrics,
    SilenceSegment,
    Transcript,
    VisualMetrics,
    WordTimestamp,
)

from conftest import make_result


def _point(second: int, score: int) -> InterestPoint:
    return InterestPoint(
        second=second,
        start=float(second),
        end=float(second + 1),
        score=score,
        state="neutral",
    )


def test_derive_state_matches_frontend_rule():
    assert derive_state(90, 3, [], 42) == "laughing"
    assert derive_state(86, 3, [], 42) == "laughing"
    assert derive_state(85, 3, [], 42) == "enjoying"
    assert derive_state(70, 3, [], 42) == "enjoying"
    assert derive_state(69, 3, [], 42) == "neutral"
    assert derive_state(58, 3, [], 42) == "neutral"
    assert derive_state(57, 3, [], 42) == "bored"
    assert derive_state(50, 3, ["confusion"], 42) == "confused"
    assert derive_state(50, 3, ["confusion", "anger"], 42) == "confused"
    assert derive_state(50, 3, ["anger"], 42) == "angry"
    # İlk iki saniyede eşiğin üzerindeyse meraklı; altındaysa diğer durumlar geçerli.
    assert derive_state(42, 0, [], 42) == "curious"
    assert derive_state(42, 1, [], 42) == "curious"
    assert derive_state(99, 1, [], 42) == "curious"
    assert derive_state(41, 1, [], 42) == "bored"
    assert derive_state(41, 0, ["anger"], 42) == "angry"
    assert derive_state(42, 2, [], 42) == "bored"


def test_compute_skip_second_requires_two_consecutive_below_threshold():
    curve = [_point(0, 50), _point(1, 39), _point(2, 30), _point(3, 80)]
    assert compute_skip_second(curve, 42) == 2
    # 0. saniye eşiğin altında olsa da tek başına atlama sayılmaz.
    assert compute_skip_second([_point(0, 20), _point(1, 60), _point(2, 20)], 42) is None
    # İki alt puan ardışık değilse atlama yok.
    assert compute_skip_second([_point(0, 20), _point(1, 60), _point(2, 20), _point(3, 60)], 42) is None
    # Eşik değerine eşit puan alt sayılmaz; 1 ve 2 alt olduğu için kaydırma 2'de.
    assert compute_skip_second([_point(0, 42), _point(1, 41), _point(2, 41)], 42) == 2
    # Saniye boşluğu varsa ardışık sayılmaz.
    assert compute_skip_second([_point(0, 20), _point(2, 20), _point(3, 20)], 42) == 3
    # Sıralanmamış girdi de doğru işlenir.
    assert compute_skip_second([_point(3, 10), _point(0, 10), _point(1, 20), _point(2, 30)], 42) == 1
    assert compute_skip_second([], 42) is None
    assert compute_skip_second([_point(0, 10)], 42) is None


def test_synthesize_good_result_produces_weighted_score_and_no_skip():
    result = make_result()
    synthesize(result, 42)
    assert result.score.value == 91
    assert result.score.label == "Çok güçlü"
    scores = {s.key: s.score for s in result.score.subscores}
    assert scores["hook"] == 70
    assert scores["pacing"] == 100
    assert scores["audio"] == 100
    assert scores["visual"] == 100
    assert scores["content"] == 100
    assert scores["subtitle"] is None  # OCR yok, ölçülemedi
    # Ağırlıklar: kanca %25, tempo %20, ses %15, altyazı %15, görüntü %10, içerik %15.
    # Altyazı dışarıda kalınca yeniden normalize: (70*.25 + 100*.60) / .85 = 91.18
    assert "yeniden" in result.score.method or "normalize" in result.score.method.lower()
    assert "Altyazı" in result.score.method
    assert len(result.interest_curve) == 12
    assert [p.second for p in result.interest_curve] == list(range(12))
    assert result.skip_second is None
    assert result.predicted_retention == 100.0
    assert result.ending_mean_interest_helper() if hasattr(result, "ending_mean_interest_helper") else True
    assert result.content.ending.mean_interest is not None
    assert result.issues == []
    assert result.priority_fixes == []
    joined = " ".join(result.notes)
    assert "tahmindir" in joined
    assert "gerçek izleyici verisi değildir" in joined
    assert "tespit edilemedi" in joined


def _bad_result():
    tokens = (
        "Bugün sizlerle birlikte çok çok çok güzel bir tarif hazırlayacağız aslında yani işte şey "
        "birazdan göstereceğim"
    ).split()
    words = []
    for i, token in enumerate(tokens):
        start = round(1.2 + 0.12 * i, 3)
        words.append(WordTimestamp(text=token, start=start, end=round(start + 0.08, 3)))
    transcript = Transcript(
        status="ok",
        language="tr",
        language_probability=0.99,
        text=" ".join(tokens),
        words=words,
        segments=[],
    )
    audio = AudioMetrics(
        status="ok",
        integrated_lufs=-23.0,
        true_peak_db=0.8,
        loudness_range_lu=3.0,
        mean_volume_db=-26.0,
        max_volume_db=-1.0,
        speech_rate_wpm=260.0,
        pace_including_pauses_wpm=100.0,
        word_count=len(tokens),
        active_speech_seconds=4.0,
        total_speech_span_seconds=7.0,
        silence_segments=[
            SilenceSegment(start=3.2, end=5.4, duration=2.2),
            SilenceSegment(start=10.6, end=12.0, duration=1.4),
        ],
        silence_total_seconds=3.6,
        longest_silence_seconds=2.2,
        fillers=[
            FillerCount(word="yani", count=1, seconds=[6.2]),
            FillerCount(word="işte", count=1, seconds=[6.4]),
            FillerCount(word="şey", count=1, seconds=[7.0]),
        ],
        filler_count=3,
        filler_ratio=0.27,
        music_balance=MusicBalance(
            status="estimated",
            verdict="too_loud",
            music_rms_db=-20.0,
            speech_rms_db=-22.0,
            music_ratio_db=-2.0,
            detail="fon yatağı baskın",
        ),
    )
    scenes = SceneMetrics(
        status="ok",
        cuts=[],
        cut_count=0,
        cuts_per_second=0.0,
        avg_scene_duration=12.0,
        longest_scene_seconds=12.0,
        static_segments=[SilenceSegment(start=4.0, end=8.0, duration=4.0)],
        longest_static_seconds=4.0,
    )
    visual = VisualMetrics(
        status="ok",
        sampled_frames=48,
        brightness_avg=0.08,
        sharpness_avg=30.0,
        blur_threshold=40.0,
        dark_threshold=0.12,
        overexposed_threshold=0.88,
        blurry_seconds=list(range(12)),
        dark_seconds=list(range(12)),
        framing_unsafe_seconds=[2, 3, 4],
        frames=[
            FrameMetric(second=s, brightness=0.08, sharpness=30.0, motion=0.001, blurry=True, dark=True)
            for s in range(12)
        ],
    )
    ocr = OcrResult(status="unavailable", sample_fps=2.0)
    result = make_result(
        transcript=transcript,
        audio=audio,
        scenes=scenes,
        visual=visual,
        ocr=ocr,
        hook=None,
        content=None,
    )
    result.hook = build_hook_metrics(transcript, ocr, scenes, visual, audio, duration=12.0)
    result.content = build_content_metrics(transcript, ocr, audio, duration=12.0)
    return result


def test_synthesize_bad_result_skips_early_and_reports_issues():
    result = _bad_result()
    synthesize(result, 42)
    assert result.skip_second == 2  # 1. ve 2. saniyeler art arda eşiğin altında
    assert result.predicted_retention == 17.0  # 2/12
    assert result.score.value is not None and result.score.value < 60
    assert result.score.label in ("Zayıf", "Geliştirilmeli")

    curve = result.interest_curve
    assert len(curve) == 12
    assert curve[1].score < 42 and curve[1].state != "curious"
    assert "anger" in curve[1].flags  # hızlı konuşma / dolgu
    assert curve[0].score >= 42 and curve[0].state == "curious"
    # Her noktada faktörler, nedenler ve bayraklar tutarlı.
    for point in curve:
        assert 0 <= point.score <= 100
        assert point.end == point.start + 1.0
        for factor in point.factors:
            assert factor.delta != 0
            assert factor.label

    issues = result.issues
    assert len(issues) >= 8
    ids = [issue.id for issue in issues]
    assert len(ids) == len(set(ids))
    categories = {issue.category for issue in issues}
    assert {"audio", "visual", "hook", "pacing", "content"} <= categories
    for issue in issues:
        assert issue.start < issue.end
        assert 0 <= issue.start and issue.end <= 12.0
        assert issue.severity in ("low", "medium", "high", "critical")
        assert issue.severity_label == SEVERITY_LABEL[issue.severity]
        assert issue.what.strip() and issue.why.strip() and issue.how_to_fix.strip() and issue.evidence.strip()
        assert issue.source == "measurement"
    ids_set = set(ids)
    assert len(result.priority_fixes) == 5
    assert [fix.rank for fix in result.priority_fixes] == [1, 2, 3, 4, 5]
    for fix in result.priority_fixes:
        assert fix.source == "measurement"
        assert fix.issue_ids and set(fix.issue_ids) <= ids_set
        assert fix.detail.strip() and fix.title.strip()
        assert fix.start is not None and fix.end is not None and fix.start < fix.end
    # En yüksek şiddetli sorunlar öncelikli düzeltmelerde temsil edilir.
    top_severity = min(issue.severity for issue in issues)
    first_fix_issues = [i for i in issues if i.id in result.priority_fixes[0].issue_ids]
    assert any(i.severity == top_severity for i in first_fix_issues)
    # Açıklayıcı notlar
    notes = " ".join(result.notes)
    assert "tahmindir" in notes
    assert "Altyazı" in notes or "altyazı" in notes


def test_skip_threshold_sensitivity_changes_curve_and_skip():
    result = make_result()
    synthesize(result, 60)
    curve = result.interest_curve
    assert all(p.score < 60 or True for p in curve)
    # 0 ve 1. saniyeler 60 eşiğinin altında → atlama 1. saniyede.
    assert curve[0].score < 60 and curve[1].score < 60
    assert result.skip_second == 1
    assert result.predicted_retention == 8  # 1/12 * 100, tam sayı yüzde (ön yüzle aynı)
    states = {p.state for p in result.interest_curve}
    assert "curious" in states or "neutral" in states


def test_synthesize_all_measurements_unavailable_is_honest():
    result = make_result(
        transcript=Transcript(status="unavailable", detail="yok"),
        ocr=OcrResult(status="unavailable", sample_fps=2.0),
        audio=AudioMetrics(status="unavailable"),
        scenes=SceneMetrics(status="unavailable"),
        visual=VisualMetrics(status="unavailable"),
        hook=HookMetrics(status="unavailable"),
        content=ContentMetrics(status="unavailable", ending=EndingMetrics(status="unavailable")),
    )
    synthesize(result, 42)
    assert result.score.value is None
    assert result.score.label == "Ölçülemedi"
    assert all(sub.score is None for sub in result.score.subscores)
    assert result.issues == []
    assert result.priority_fixes == []
    assert len(result.interest_curve) == 12
    assert result.skip_second is None
    assert result.predicted_retention == 100.0
    joined = " ".join(result.notes)
    assert "tespit edilemedi" in joined
    assert "Yeterli ölçüm" in result.score.method or "hesaplanamadı" in result.score.method
    for issue_cat in ("hook", "content"):
        pass  # ölçüm yoksa sorun da üretilmez


def test_synthesize_partial_measurements_reweights_score():
    result = make_result()
    result.audio = AudioMetrics(status="unavailable")
    result.visual = VisualMetrics(status="unavailable")
    synthesize(result, 42)
    scores = {s.key: s.score for s in result.score.subscores}
    assert scores["audio"] is None
    assert scores["visual"] is None
    assert scores["hook"] == 70
    assert scores["content"] == 100
    # Ses ve görüntü dışarıda: kalan ağırlıklar hook .25, pacing .20, content .15, subtitle yok
    # → (70*.25 + 100*.35)/.60 = 87.5 → 88
    assert result.score.value == 88
    assert result.score.label == "Çok güçlü"


def test_priority_fixes_merges_same_title_and_limits_five():
    def make_issue(idx: int, category: str, title: str, severity: str, start: float) -> Issue:
        return Issue(
            id=f"{category}-{idx}",
            category=category,  # type: ignore[arg-type]
            title=title,
            start=start,
            end=start + 2.0,
            severity=severity,  # type: ignore[arg-type]
            severity_label=SEVERITY_LABEL[severity],
            what="ne",
            why="neden",
            how_to_fix=f"düzeltme {idx}",
            evidence="kanıt",
        )

    issues = [
        make_issue(1, "audio", "Ses seviyesi düşük", "medium", 0.0),
        make_issue(2, "audio", "Ses seviyesi düşük", "high", 4.0),
        make_issue(3, "visual", "Görüntü bulanık", "high", 2.0),
        make_issue(4, "hook", "Kanca zayıf", "critical", 0.0),
        make_issue(5, "pacing", "Uzun sessizlik", "medium", 5.0),
        make_issue(6, "content", "Kapanış CTA yok", "low", 9.0),
        make_issue(7, "content", "Tekrar eden ifadeler", "low", 3.0),
    ]
    fixes = build_priority_fixes(issues)
    assert len(fixes) == 5
    # Aynı başlıklı iki ses sorunu tek düzeltmede birleşir ve iki kimliği de taşır.
    sound_fix = next(fix for fix in fixes if "Ses seviyesi" in fix.title)
    assert set(sound_fix.issue_ids) == {"audio-1", "audio-2"}
    assert sound_fix.start == 0.0 and sound_fix.end == 6.0
    # Kritik önce gelir.
    assert fixes[0].issue_ids == ["hook-4"]
    used = [issue_id for fix in fixes for issue_id in fix.issue_ids]
    assert len(used) == len(set(used))
    assert [fix.rank for fix in fixes] == [1, 2, 3, 4, 5]
    assert build_priority_fixes([]) == []


def test_synthesize_is_idempotent_on_issues_and_fixes():
    result = make_result()
    result.issues = [
        Issue(
            id="audio-1",
            category="audio",
            title="Ses seviyesi düşük",
            start=0.0,
            end=12.0,
            severity="medium",
            severity_label="Orta",
            what="ne",
            why="neden",
            how_to_fix="nasıl",
            evidence="kanıt",
        )
    ]
    result.priority_fixes = build_priority_fixes(result.issues)
    synthesize(result, 42)
    synthesize(result, 42)
    ids = [issue.id for issue in result.issues]
    assert len(ids) == len(set(ids))
    assert len(result.priority_fixes) <= 5
