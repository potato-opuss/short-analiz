export type ProviderId = "openai" | "anthropic" | "google";

export interface ProviderInfo {
  id: ProviderId;
  label: string;
  key_placeholder: string;
  docs_url: string;
  supports_native_video: boolean;
  input_summary: string;
}

export interface ModelOption {
  id: string;
  label: string;
  description?: string | null;
}

export interface Credentials {
  provider: ProviderId;
  model: string;
  key: string;
  modelLabel?: string;
}

export type AppScreen = "idle" | "uploading" | "analyzing" | "ready" | "error";

export type StageStatus = "pending" | "running" | "done" | "skipped" | "warning" | "error";

export interface StageInfo {
  id: string;
  label: string;
  status: StageStatus;
  detail?: string | null;
  progress?: number | null;
}

export interface ApiError {
  code: string;
  title: string;
  message: string;
  hint?: string | null;
}

export interface AnalysisJob {
  id: string;
  status: "queued" | "processing" | "done" | "error";
  progress: number;
  stages: StageInfo[];
  result: AnalysisResult | null;
  error: ApiError | null;
  created_at: string;
  finished_at?: string | null;
}

export type CharacterState =
  | "waiting"
  | "curious"
  | "enjoying"
  | "laughing"
  | "neutral"
  | "bored"
  | "confused"
  | "angry"
  | "swiping";

export type IssueCategory =
  | "hook"
  | "audio"
  | "subtitle"
  | "visual"
  | "pacing"
  | "content"
  | "ai";

export type Severity = "critical" | "high" | "medium" | "low";

export interface VideoMeta {
  duration: number;
  width: number;
  height: number;
  fps: number | null;
  aspect_ratio: number | null;
  is_vertical: boolean;
  has_audio: boolean;
  video_codec: string | null;
  audio_codec: string | null;
  size_bytes: number;
  bitrate_kbps: number | null;
}

export interface WordTimestamp {
  text: string;
  start: number;
  end: number;
  probability: number | null;
}

export interface TranscriptSegment {
  start: number;
  end: number;
  text: string;
}

export interface Transcript {
  status: "ok" | "unavailable" | "error";
  language: string | null;
  language_probability: number | null;
  text: string;
  words: WordTimestamp[];
  segments: TranscriptSegment[];
  detail: string | null;
}

export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface SpellingHit {
  wrong: string;
  suggestion: string;
}

export interface OcrLine {
  id: string;
  kind: "caption" | "text";
  text: string;
  start: number;
  end: number;
  duration: number;
  chars: number;
  cps: number;
  confidence: number | null;
  box: Box | null;
  flags: string[];
  matched_words: number;
  spelling: SpellingHit[];
}

export interface OcrResult {
  status: "ok" | "unavailable" | "error";
  lines: OcrLine[];
  frames_analyzed: number;
  sample_fps: number;
  detail: string | null;
}

export interface LatencySample {
  word: string;
  spoken_at: number;
  shown_at: number;
  lag_ms: number;
  line_id: string;
}

export interface LatencyMetrics {
  status: "ok" | "unavailable";
  mean_ms: number | null;
  median_ms: number | null;
  mean_abs_ms: number | null;
  late_ratio: number | null;
  resolution_ms: number;
  matched_words: number;
  total_words: number;
  samples: LatencySample[];
  detail: string | null;
}

export interface SpellingIssue {
  line_id: string;
  text: string;
  wrong: string;
  suggestion: string;
}

export interface SubtitleMetrics {
  status: "ok" | "unavailable" | "error";
  line_count: number;
  caption_count: number;
  max_chars: number | null;
  avg_cps: number | null;
  max_cps: number | null;
  avg_duration: number | null;
  min_duration: number | null;
  latency: LatencyMetrics;
  spelling: {
    status: "checked" | "unavailable";
    issues: SpellingIssue[];
  };
  flagged: {
    too_long: number;
    too_fast: number;
    too_short: number;
    edge_overflow: number;
    under_ui: number;
    low_confidence: number;
  };
  detail: string | null;
}

export interface SilenceSegment {
  start: number;
  end: number;
  duration: number;
}

export interface FillerCount {
  word: string;
  count: number;
  seconds: number[];
}

export interface MusicBalance {
  status: "estimated" | "not_detected" | "unavailable";
  music_ratio_db: number | null;
  music_rms_db: number | null;
  speech_rms_db: number | null;
  verdict: "balanced" | "too_loud" | "too_quiet" | "unknown";
  detail: string | null;
}

export interface AudioMetrics {
  status: "ok" | "unavailable" | "error";
  integrated_lufs: number | null;
  true_peak_db: number | null;
  loudness_range_lu: number | null;
  mean_volume_db: number | null;
  max_volume_db: number | null;
  speech_rate_wpm: number | null;
  pace_including_pauses_wpm: number | null;
  word_count: number;
  active_speech_seconds: number | null;
  total_speech_span_seconds: number | null;
  silence_segments: SilenceSegment[];
  silence_total_seconds: number | null;
  longest_silence_seconds: number | null;
  fillers: FillerCount[];
  filler_count: number;
  filler_ratio: number | null;
  music_balance: MusicBalance;
  detail: string | null;
}

export interface SceneMetrics {
  status: "ok" | "unavailable" | "error";
  cuts: number[];
  cut_count: number;
  cuts_per_second: number | null;
  avg_scene_duration: number | null;
  longest_scene_seconds: number | null;
  static_segments: SilenceSegment[];
  longest_static_seconds: number | null;
  detail: string | null;
}

export interface FrameMetric {
  second: number;
  brightness: number | null;
  sharpness: number | null;
  motion: number | null;
  subject_x: number | null;
  subject_y: number | null;
  subject_method: "face" | "saliency" | null;
  faces: number | null;
  framing_ok: boolean | null;
  dark: boolean;
  overexposed: boolean;
  blurry: boolean;
  static: boolean;
}

export interface VisualMetrics {
  status: "ok" | "unavailable" | "error";
  sampled_frames: number;
  brightness_avg: number | null;
  sharpness_avg: number | null;
  blurry_seconds: number[];
  dark_seconds: number[];
  overexposed_seconds: number[];
  framing_unsafe_seconds: number[];
  blur_threshold: number;
  dark_threshold: number;
  overexposed_threshold: number;
  frames: FrameMetric[];
  detail: string | null;
}

export interface Factor {
  label: string;
  delta: number;
}

export interface HookMetrics {
  status: "ok" | "unavailable";
  score: number;
  speech_onset: number | null;
  first_words: string;
  word_count: number;
  has_question: boolean;
  has_number: boolean;
  text_overlays: { start: number; end: number; text: string }[];
  cuts_in_first_3s: number;
  mean_motion: number | null;
  factors: Factor[];
  detail: string | null;
}

export interface RepeatedPhrase {
  phrase: string;
  count: number;
  seconds: number[];
}

export interface EndingMetrics {
  status: "ok" | "unavailable";
  cta_detected: boolean;
  cta_phrases: string[];
  last_words: string;
  mean_interest: number | null;
  trailing_silence_seconds: number;
  detail: string | null;
}

export interface ContentMetrics {
  status: "ok" | "unavailable";
  word_count: number;
  repeated_phrases: RepeatedPhrase[];
  ending: EndingMetrics;
  detail: string | null;
}

export interface InterestPoint {
  second: number;
  start: number;
  end: number;
  score: number;
  state: CharacterState;
  flags: ("confusion" | "anger")[];
  factors: Factor[];
  reasons: string[];
}

export interface Issue {
  id: string;
  category: IssueCategory;
  title: string;
  start: number;
  end: number;
  severity: Severity;
  severity_label: string;
  what: string;
  why: string;
  how_to_fix: string;
  evidence: string;
  source: "measurement" | "ai";
}

export interface SubScore {
  key: string;
  label: string;
  score: number | null;
  detail: string;
}

export interface OverallScore {
  value: number | null;
  label: string;
  subscores: SubScore[];
  method: string;
}

export interface PriorityFix {
  rank: number;
  title: string;
  detail: string;
  issue_ids: string[];
  start: number | null;
  end: number | null;
  source: "measurement" | "ai";
}

export interface AiCommentary {
  status: "ok" | "skipped" | "error";
  provider: string | null;
  model: string | null;
  input_mode: string | null;
  summary: string;
  strengths: string[];
  caveats: string[];
  detail: string | null;
  generated_at: string | null;
  latency_ms: number | null;
  fallback_note: string | null;
}

export interface AnalysisResult {
  id: string;
  demo: boolean;
  created_at: string;
  duration: number;
  threshold: number;
  video: VideoMeta;
  transcript: Transcript;
  ocr: OcrResult;
  audio: AudioMetrics;
  subtitles: SubtitleMetrics;
  scenes: SceneMetrics;
  visual: VisualMetrics;
  hook: HookMetrics;
  content: ContentMetrics;
  interest_curve: InterestPoint[];
  skip_second: number | null;
  predicted_retention: number | null;
  issues: Issue[];
  score: OverallScore;
  priority_fixes: PriorityFix[];
  ai: AiCommentary;
  notes: string[];
}

export interface ViewerPhase {
  mode: "idle" | "playing" | "paused" | "skipped" | "ended";
  rewatched: boolean;
  liked: boolean;
}
