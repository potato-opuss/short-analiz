from app.pipeline.ocr import (
    DetectedText,
    classify_line_kind,
    flags_for_box,
    normalize_ocr_output,
    track_lines,
)
from app.schemas import Box


def test_parse_v2_nested_output():
    poly = [[10, 10], [110, 10], [110, 40], [10, 40]]
    raw = [[[poly, ("Merhaba dünya", 0.94)]]]
    items = normalize_ocr_output(raw, 1000, 1000)
    assert len(items) == 1
    item = items[0]
    assert item.text == "Merhaba dünya"
    assert round(item.confidence, 2) == 0.94
    assert item.box.x == 0.01
    assert item.box.y == 0.01
    assert item.box.w == 0.10
    assert item.box.h == 0.03


def test_parse_v3_dict_output():
    raw = {
        "rec_texts": ["Alt yazı", "düşük güven"],
        "rec_scores": [0.9, 0.4],
        "rec_polys": [
            [[100, 700], [400, 700], [400, 760], [100, 760]],
            [[100, 200], [400, 200], [400, 240], [100, 240]],
        ],
    }
    items = normalize_ocr_output(raw, 1000, 1000)
    assert [i.text for i in items] == ["Alt yazı", "düşük güven"]
    assert items[0].box.y > 0.55
    assert items[1].confidence < 0.6


def test_parse_json_string_input():
    poly = [[10, 10], [100, 10], [100, 30], [10, 30]]
    raw = '{"rec_texts": ["Test"], "rec_scores": [0.8], "rec_polys": [' + str(poly) + "]}"
    items = normalize_ocr_output(raw, 1000, 1000)
    assert len(items) == 1
    assert items[0].text == "Test"


def test_parse_ignores_empty_and_malformed():
    assert normalize_ocr_output(None, 1000, 1000) == []
    assert normalize_ocr_output([], 1000, 1000) == []
    raw = [[[None, ("boş", 0.9)]], [["bozuk"]]]
    assert normalize_ocr_output(raw, 1000, 1000) == []


def test_classify_line_kind():
    caption_box = Box(x=0.1, y=0.72, w=0.8, h=0.05)
    title_box = Box(x=0.1, y=0.1, w=0.8, h=0.06)
    assert classify_line_kind(caption_box) == "caption"
    assert classify_line_kind(title_box) == "text"


def test_flags_for_caption():
    safe = Box(x=0.1, y=0.70, w=0.8, h=0.05)
    assert flags_for_box("caption", safe, chars=20, duration=1.5, cps=13.3, confidence=0.9) == []

    under_ui = Box(x=0.1, y=0.84, w=0.8, h=0.06)
    flags = flags_for_box("caption", under_ui, chars=50, duration=0.6, cps=27.8, confidence=0.5)
    assert "under_ui" in flags
    assert "too_long" in flags
    assert "too_fast" in flags
    assert "too_short" in flags
    assert "low_confidence" in flags

    edge = Box(x=0.02, y=0.7, w=0.98, h=0.05)
    assert "edge_overflow" in flags_for_box("caption", edge, chars=20, duration=1.5, cps=13.3, confidence=0.9)


def test_flags_for_overlay_text():
    safe = Box(x=0.2, y=0.2, w=0.6, h=0.05)
    assert flags_for_box("text", safe, chars=15, duration=2.0, cps=7.5, confidence=0.9) == []

    right_ui = Box(x=0.70, y=0.45, w=0.25, h=0.05)
    flags = flags_for_box("text", right_ui, chars=15, duration=2.0, cps=7.5, confidence=0.9)
    assert "under_ui" in flags

    top = Box(x=0.2, y=0.01, w=0.5, h=0.05)
    assert "edge_overflow" in flags_for_box("text", top, chars=15, duration=2.0, cps=7.5, confidence=0.9)

    bottom = Box(x=0.2, y=0.92, w=0.5, h=0.07)
    assert "edge_overflow" in flags_for_box("text", bottom, chars=15, duration=2.0, cps=7.5, confidence=0.9)


def test_track_lines_merges_consecutive_frames_and_votes():
    box_a = Box(x=0.1, y=0.7, w=0.8, h=0.05)
    jitter = Box(x=0.105, y=0.702, w=0.8, h=0.05)
    det = lambda text, conf=0.9, box=box_a: DetectedText(text=text, confidence=conf, box=box)
    frames = [
        (0.0, [det("Merhaba")]),
        (0.5, [det("Merhaba", 0.85, jitter)]),
        (1.0, [det("Merhabaa", 0.5, jitter)]),
        (1.5, []),
    ]
    lines = track_lines(frames, duration=2.0, fps=2.0)
    assert len(lines) == 1
    line = lines[0]
    assert line.id == "ocr-1"
    assert line.text == "Merhaba"  # çoğunluk oyu
    assert line.start == 0.0
    assert line.duration >= 1.0
    assert line.kind == "caption"


def test_track_lines_splits_different_text_and_positions():
    caption = Box(x=0.1, y=0.72, w=0.8, h=0.05)
    title = Box(x=0.1, y=0.1, w=0.5, h=0.05)
    frames = [
        (0.0, [DetectedText(text="Birinci cümle", confidence=0.9, box=caption)]),
        (0.5, [DetectedText(text="Tamamen farklı", confidence=0.9, box=title)]),
        (1.0, [DetectedText(text="Birinci cümle", confidence=0.9, box=caption)]),
    ]
    lines = track_lines(frames, duration=2.0, fps=2.0)
    texts = sorted(line.text for line in lines)
    assert "Birinci cümle" in texts
    assert "Tamamen farklı" in texts
    # Satır kimlikleri sıralı ve tekil.
    assert [line.id for line in lines] == [f"ocr-{i}" for i in range(1, len(lines) + 1)]
    kinds = {line.text: line.kind for line in lines}
    assert kinds["Tamamen farklı"] == "text"
