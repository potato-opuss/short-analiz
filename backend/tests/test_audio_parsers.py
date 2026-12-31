import numpy as np

from app.pipeline.audio import (
    count_fillers,
    estimate_music_balance,
    filler_kind,
    overlap_with_silence,
    parse_ebur128,
    parse_silencedetect,
    parse_volumedetect,
)
from app.schemas import SilenceSegment, Transcript, WordTimestamp

EBU_OUTPUT = """
[Parsed_ebur128_0 @ 0x1] Summary:

  Integrated loudness:
    I:         -14.3 LUFS
    Threshold: -24.7 LUFS

  Loudness range:
    LRA:         5.6 LU
    Threshold: -34.9 LUFS

  True peak:
    Peak:       -1.2 dBFS
"""

VOLUME_OUTPUT = """
[Parsed_volumedetect_0 @ 0x1] mean_volume: -18.4 dB
[Parsed_volumedetect_0 @ 0x1] max_volume: -2.1 dB
[Parsed_volumedetect_0 @ 0x1] histogram_0db: 0
"""


def test_parse_ebur128_summary():
    integrated, lra, peak = parse_ebur128(EBU_OUTPUT)
    assert integrated == -14.3
    assert lra == 5.6
    assert peak == -1.2


def test_parse_ebur128_missing():
    assert parse_ebur128("not a summary") == (None, None, None)


def test_parse_volumedetect():
    mean, maximum = parse_volumedetect(VOLUME_OUTPUT)
    assert mean == -18.4
    assert maximum == -2.1


def test_parse_silencedetect_including_unfinished_tail():
    stderr = """
[silencedetect @ 0x1] silence_start: 1.25
[silencedetect @ 0x1] silence_end: 2.10 | silence_duration: 0.85
[silencedetect @ 0x1] silence_start: 8.5
"""
    segments = parse_silencedetect(stderr, duration=10.0)
    assert len(segments) == 2
    assert segments[0].start == 1.25 and segments[0].end == 2.1
    assert segments[1].start == 8.5 and segments[1].end == 10.0
    assert segments[1].duration == 1.5


def test_parse_silencedetect_ignores_short_segments():
    stderr = """
[silence_start: 1.0
[silence_end: 1.1 | silence_duration: 0.1]
"""
    assert parse_silencedetect(stderr, 5.0) == []


def test_filler_kind():
    assert filler_kind("yani") == "yani"
    assert filler_kind("İşte") == "işte"
    assert filler_kind("ııı") == "ııı"
    assert filler_kind("ee") == "ee"
    assert filler_kind("hmm") == "hmm"
    assert filler_kind("tarif") is None
    assert filler_kind("") is None


def test_count_fillers():
    words = [
        WordTimestamp(text="yani", start=0.5, end=0.8),
        WordTimestamp(text="tarif", start=0.9, end=1.2),
        WordTimestamp(text="işte", start=1.5, end=1.7),
        WordTimestamp(text="yani", start=2.0, end=2.2),
    ]
    transcript = Transcript(status="ok", words=words, text="yani tarif işte yani")
    fillers, total, ratio = count_fillers(transcript)
    assert total == 3
    assert ratio == 0.75
    by_word = {item.word: item for item in fillers}
    assert by_word["yani"].count == 2
    assert by_word["yani"].seconds == [0.5, 2.0]
    assert by_word["işte"].count == 1


def test_count_fillers_unavailable_transcript():
    assert count_fillers(Transcript(status="unavailable", detail="yok")) == ([], 0, None)


def test_overlap_with_silence():
    silences = [SilenceSegment(start=1.0, end=2.0, duration=1.0)]
    assert overlap_with_silence(0.5, 1.5, silences) == 0.5
    assert overlap_with_silence(2.5, 3.0, silences) == 0.0


def _pcm_with_speech_and_bed(speech_amp: float, bed_amp: float, sr: int = 16000) -> tuple[np.ndarray, Transcript]:
    # 0-2 sn konuşma, 2-4 sn fon (müzik) yatağı.
    t = np.arange(sr * 4) / sr
    pcm = np.zeros(sr * 4, dtype=np.float32)
    speech_slice = slice(0, sr * 2)
    bed_slice = slice(sr * 2, sr * 4)
    pcm[speech_slice] = (speech_amp * np.sin(2 * np.pi * 440 * t[speech_slice])).astype(np.float32)
    pcm[bed_slice] = (bed_amp * np.sin(2 * np.pi * 220 * t[bed_slice])).astype(np.float32)
    words = [
        WordTimestamp(text="kelime", start=0.1, end=0.5),
        WordTimestamp(text="kelime", start=0.6, end=1.0),
        WordTimestamp(text="kelime", start=1.2, end=1.6),
        WordTimestamp(text="kelime", start=1.7, end=1.95),
    ]
    transcript = Transcript(status="ok", words=words, text="kelime kelime kelime kelime")
    return pcm, transcript


def test_music_balance_too_loud():
    pcm, transcript = _pcm_with_speech_and_bed(speech_amp=0.25, bed_amp=0.20)
    balance = estimate_music_balance(pcm, 16000, transcript)
    assert balance.status == "estimated"
    assert balance.verdict == "too_loud"
    assert balance.music_ratio_db is not None and balance.music_ratio_db > -8.0


def test_music_balance_balanced():
    pcm, transcript = _pcm_with_speech_and_bed(speech_amp=0.25, bed_amp=0.02)
    balance = estimate_music_balance(pcm, 16000, transcript)
    assert balance.status == "estimated"
    assert balance.verdict == "balanced"
    assert -32.0 < balance.music_ratio_db < -8.0


def test_music_balance_too_quiet():
    pcm, transcript = _pcm_with_speech_and_bed(speech_amp=0.25, bed_amp=0.004)
    balance = estimate_music_balance(pcm, 16000, transcript)
    assert balance.status == "estimated"
    assert balance.verdict == "too_quiet"


def test_music_balance_no_bed_detected():
    pcm, transcript = _pcm_with_speech_and_bed(speech_amp=0.25, bed_amp=0.0)
    balance = estimate_music_balance(pcm, 16000, transcript)
    assert balance.status == "not_detected"
    assert balance.verdict == "unknown"


def test_music_balance_unavailable_without_transcript():
    balance = estimate_music_balance(np.zeros(100, dtype=np.float32), 16000, Transcript(status="unavailable"))
    assert balance.status == "unavailable"
