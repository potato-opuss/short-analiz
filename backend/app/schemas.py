"""API veri sözleşmesi. frontend/lib/types.ts ile birebir aynı alan adlarını kullanır.

Pydantic v1 (Termux/Python 3.14 uyumluluğu) ile yazılmıştır; v2 ile de çalışır.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

ProviderId = Literal["openai", "anthropic", "google"]
CharacterState = Literal[
    "waiting", "curious", "enjoying", "laughing", "neutral", "bored", "confused", "angry", "swiping"
]
IssueCategory = Literal["hook", "audio", "subtitle", "visual", "pacing", "content", "ai"]
Severity = Literal["critical", "high", "medium", "low"]
StageStatus = Literal["pending", "running", "done", "skipped", "warning", "error"]
JobStatus = Literal["queued", "processing", "done", "error"]


class StrictModel(BaseModel):
    """Pydantic v1 ve v2 ile uyumlu temel model; fazladan alanları yok sayar."""

    class Config:
        extra = "ignore"


# ---------- API zarfları ----------


class ProviderInfo(StrictModel):
    id: ProviderId
    label: str
    key_placeholder: str
    docs_url: str
    supports_native_video: bool
    input_summary: str


class ModelOption(StrictModel):
    id: str
    label: str
    description: Optional[str] = None


class StageInfo(StrictModel):
    id: str
    label: str
    status: StageStatus
    detail: Optional[str] = None
    progress: Optional[float] = None


class ApiError(StrictModel):
    code: str
    title: str
    message: str
    hint: Optional[str] = None


class ErrorEnvelope(StrictModel):
    error: ApiError


class ModelsResponse(StrictModel):
    provider: ProviderId
    models: list[ModelOption]


class CredentialsCheck(StrictModel):
    provider: ProviderId
    ok: bool


# ---------- Video ve ölçümler ----------


class VideoMeta(StrictModel):
    duration: float
    width: int
    height: int
    fps: Optional[float] = None
    aspect_ratio: Optional[float] = None
    is_vertical: bool = False
    has_audio: bool = False
    video_codec: Optional[str] = None
    audio_codec: Optional[str] = None
    size_bytes: int = 0
    bitrate_kbps: Optional[float] = None


class WordTimestamp(StrictModel):
    text: str
    start: float
    end: float
    probability: Optional[float] = None


class TranscriptSegment(StrictModel):
    start: float
    end: float
    text: str


class Transcript(StrictModel):
    status: Literal["ok", "unavailable", "error"] = "unavailable"
    language: Optional[str] = None
    language_probability: Optional[float] = None
    text: str = ""
    words: list[WordTimestamp] = Field(default_factory=list)
    segments: list[TranscriptSegment] = Field(default_factory=list)
    detail: Optional[str] = None


class Box(StrictModel):
    x: float
    y: float
    w: float
    h: float


class SpellingHit(StrictModel):
    wrong: str
    suggestion: str


class OcrLine(StrictModel):
    id: str
    kind: Literal["caption", "text"] = "text"
    text: str
    start: float
    end: float
    duration: float
    chars: int
    cps: float
    confidence: Optional[float] = None
    box: Optional[Box] = None
    flags: list[str] = Field(default_factory=list)
    matched_words: int = 0
    spelling: list[SpellingHit] = Field(default_factory=list)


class OcrResult(StrictModel):
    status: Literal["ok", "unavailable", "error"] = "unavailable"
    lines: list[OcrLine] = Field(default_factory=list)
    frames_analyzed: int = 0
    sample_fps: float = 0.0
    detail: Optional[str] = None


class LatencySample(StrictModel):
    word: str
    spoken_at: float
    shown_at: float
    lag_ms: int
    line_id: str


class LatencyMetrics(StrictModel):
    status: Literal["ok", "unavailable"] = "unavailable"
    mean_ms: Optional[float] = None
    median_ms: Optional[float] = None
    mean_abs_ms: Optional[float] = None
    late_ratio: Optional[float] = None
    resolution_ms: int = 0
    matched_words: int = 0
    total_words: int = 0
    samples: list[LatencySample] = Field(default_factory=list)
    detail: Optional[str] = None


class SpellingIssue(StrictModel):
    line_id: str
    text: str
    wrong: str
    suggestion: str


class SpellingMetrics(StrictModel):
    status: Literal["checked", "unavailable"] = "unavailable"
    issues: list[SpellingIssue] = Field(default_factory=list)


class SubtitleFlags(StrictModel):
    too_long: int = 0
    too_fast: int = 0
    too_short: int = 0
    edge_overflow: int = 0
    under_ui: int = 0
    low_confidence: int = 0


class SubtitleMetrics(StrictModel):
    status: Literal["ok", "unavailable", "error"] = "unavailable"
    line_count: int = 0
    caption_count: int = 0
    max_chars: Optional[int] = None
    avg_cps: Optional[float] = None
    max_cps: Optional[float] = None
    avg_duration: Optional[float] = None
    min_duration: Optional[float] = None
    latency: LatencyMetrics = Field(default_factory=LatencyMetrics)
    spelling: SpellingMetrics = Field(default_factory=SpellingMetrics)
    flagged: SubtitleFlags = Field(default_factory=SubtitleFlags)
    detail: Optional[str] = None


class SilenceSegment(StrictModel):
    start: float
    end: float
    duration: float


class FillerCount(StrictModel):
    word: str
    count: int
    seconds: list[float] = Field(default_factory=list)


class MusicBalance(StrictModel):
    status: Literal["estimated", "not_detected", "unavailable"] = "unavailable"
    music_ratio_db: Optional[float] = None
    music_rms_db: Optional[float] = None
    speech_rms_db: Optional[float] = None
    verdict: Literal["balanced", "too_loud", "too_quiet", "unknown"] = "unknown"
    detail: Optional[str] = None


class AudioMetrics(StrictModel):
    status: Literal["ok", "unavailable", "error"] = "unavailable"
    integrated_lufs: Optional[float] = None
    true_peak_db: Optional[float] = None
    loudness_range_lu: Optional[float] = None
    mean_volume_db: Optional[float] = None
    max_volume_db: Optional[float] = None
    speech_rate_wpm: Optional[float] = None
    pace_including_pauses_wpm: Optional[float] = None
    word_count: int = 0
    active_speech_seconds: Optional[float] = None
    total_speech_span_seconds: Optional[float] = None
    silence_segments: list[SilenceSegment] = Field(default_factory=list)
    silence_total_seconds: Optional[float] = None
    longest_silence_seconds: Optional[float] = None
    fillers: list[FillerCount] = Field(default_factory=list)
    filler_count: int = 0
    filler_ratio: Optional[float] = None
    music_balance: MusicBalance = Field(default_factory=MusicBalance)
    detail: Optional[str] = None


class SceneMetrics(StrictModel):
    status: Literal["ok", "unavailable", "error"] = "unavailable"
    cuts: list[float] = Field(default_factory=list)
    cut_count: int = 0
    cuts_per_second: Optional[float] = None
    avg_scene_duration: Optional[float] = None
    longest_scene_seconds: Optional[float] = None
    static_segments: list[SilenceSegment] = Field(default_factory=list)
    longest_static_seconds: Optional[float] = None
    detail: Optional[str] = None


class FrameMetric(StrictModel):
    second: int
    brightness: Optional[float] = None
    sharpness: Optional[float] = None
    motion: Optional[float] = None
    subject_x: Optional[float] = None
    subject_y: Optional[float] = None
    subject_method: Optional[Literal["face", "saliency"]] = None
    faces: Optional[int] = None
    framing_ok: Optional[bool] = None
    dark: bool = False
    overexposed: bool = False
    blurry: bool = False
    static: bool = False


class VisualMetrics(StrictModel):
    status: Literal["ok", "unavailable", "error"] = "unavailable"
    sampled_frames: int = 0
    brightness_avg: Optional[float] = None
    sharpness_avg: Optional[float] = None
    blurry_seconds: list[int] = Field(default_factory=list)
    dark_seconds: list[int] = Field(default_factory=list)
    overexposed_seconds: list[int] = Field(default_factory=list)
    framing_unsafe_seconds: list[int] = Field(default_factory=list)
    blur_threshold: float = 0.0
    dark_threshold: float = 0.0
    overexposed_threshold: float = 0.0
    frames: list[FrameMetric] = Field(default_factory=list)
    detail: Optional[str] = None


class Factor(StrictModel):
    label: str
    delta: int


class HookOverlay(StrictModel):
    start: float
    end: float
    text: str


class HookMetrics(StrictModel):
    status: Literal["ok", "unavailable"] = "unavailable"
    score: int = 0
    speech_onset: Optional[float] = None
    first_words: str = ""
    word_count: int = 0
    has_question: bool = False
    has_number: bool = False
    text_overlays: list[HookOverlay] = Field(default_factory=list)
    cuts_in_first_3s: int = 0
    mean_motion: Optional[float] = None
    factors: list[Factor] = Field(default_factory=list)
    detail: Optional[str] = None


class RepeatedPhrase(StrictModel):
    phrase: str
    count: int
    seconds: list[float] = Field(default_factory=list)


class EndingMetrics(StrictModel):
    status: Literal["ok", "unavailable"] = "unavailable"
    cta_detected: bool = False
    cta_phrases: list[str] = Field(default_factory=list)
    last_words: str = ""
    mean_interest: Optional[float] = None
    trailing_silence_seconds: float = 0.0
    detail: Optional[str] = None


class ContentMetrics(StrictModel):
    status: Literal["ok", "unavailable"] = "unavailable"
    word_count: int = 0
    repeated_phrases: list[RepeatedPhrase] = Field(default_factory=list)
    ending: EndingMetrics = Field(default_factory=EndingMetrics)
    detail: Optional[str] = None


class InterestPoint(StrictModel):
    second: int
    start: float
    end: float
    score: int
    state: CharacterState
    flags: list[Literal["confusion", "anger"]] = Field(default_factory=list)
    factors: list[Factor] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


class Issue(StrictModel):
    id: str
    category: IssueCategory
    title: str
    start: float
    end: float
    severity: Severity
    severity_label: str
    what: str
    why: str
    how_to_fix: str
    evidence: str
    source: Literal["measurement", "ai"] = "measurement"


class SubScore(StrictModel):
    key: str
    label: str
    score: Optional[int] = None
    detail: str


class OverallScore(StrictModel):
    value: Optional[int] = None
    label: str = "Ölçülemedi"
    subscores: list[SubScore] = Field(default_factory=list)
    method: str = ""


class PriorityFix(StrictModel):
    rank: int
    title: str
    detail: str
    issue_ids: list[str] = Field(default_factory=list)
    start: Optional[float] = None
    end: Optional[float] = None
    source: Literal["measurement", "ai"] = "measurement"


class AiCommentary(StrictModel):
    status: Literal["ok", "skipped", "error"] = "skipped"
    provider: Optional[str] = None
    model: Optional[str] = None
    input_mode: Optional[str] = None
    summary: str = ""
    strengths: list[str] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    detail: Optional[str] = None
    generated_at: Optional[str] = None
    latency_ms: Optional[float] = None
    fallback_note: Optional[str] = None


class AnalysisResult(StrictModel):
    id: str
    demo: bool = False
    created_at: str
    duration: float
    threshold: int = 42
    video: VideoMeta
    transcript: Transcript = Field(default_factory=Transcript)
    ocr: OcrResult = Field(default_factory=OcrResult)
    audio: AudioMetrics = Field(default_factory=AudioMetrics)
    subtitles: SubtitleMetrics = Field(default_factory=SubtitleMetrics)
    scenes: SceneMetrics = Field(default_factory=SceneMetrics)
    visual: VisualMetrics = Field(default_factory=VisualMetrics)
    hook: HookMetrics = Field(default_factory=HookMetrics)
    content: ContentMetrics = Field(default_factory=ContentMetrics)
    interest_curve: list[InterestPoint] = Field(default_factory=list)
    skip_second: Optional[int] = None
    predicted_retention: Optional[int] = None
    issues: list[Issue] = Field(default_factory=list)
    score: OverallScore = Field(default_factory=OverallScore)
    priority_fixes: list[PriorityFix] = Field(default_factory=list)
    ai: AiCommentary = Field(default_factory=AiCommentary)
    notes: list[str] = Field(default_factory=list)


class AnalysisJob(StrictModel):
    id: str
    status: JobStatus = "queued"
    progress: float = 0.0
    stages: list[StageInfo] = Field(default_factory=list)
    result: Optional[AnalysisResult] = None
    error: Optional[ApiError] = None
    created_at: str
    finished_at: Optional[str] = None


class CommentaryRequest(StrictModel):
    provider: ProviderId
    model: str


class HealthResponse(StrictModel):
    status: Literal["ok"] = "ok"
    version: str
    pipeline_features: dict[str, bool] = Field(default_factory=dict)
