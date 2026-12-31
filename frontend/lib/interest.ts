import type {
  CharacterState,
  InterestPoint,
  IssueCategory,
  Severity,
  StageStatus,
} from "./types";

export const DEFAULT_THRESHOLD = 42;
export const THRESHOLD_MIN = 30;
export const THRESHOLD_MAX = 60;

/**
 * İlgi puanı bir tahmindir; gerçek izleyici telemetrisi değildir.
 * Eşik altı üst üste iki saniye kalırsa izleyici o ikinci saniyede kaydırır.
 */
export function computeSkipSecond(
  curve: InterestPoint[],
  threshold: number,
): number | null {
  const bySecond = [...curve].sort((a, b) => a.second - b.second);
  for (let i = 1; i < bySecond.length; i += 1) {
    const previous = bySecond[i - 1];
    const current = bySecond[i];
    if (previous.second + 1 !== current.second) continue;
    if (current.score < threshold && previous.score < threshold) {
      return current.second;
    }
  }
  return null;
}

export function predictedRetention(
  skipSecond: number | null,
  duration: number,
): number {
  if (skipSecond === null || duration <= 0) return 100;
  return Math.max(0, Math.min(100, Math.round((skipSecond / duration) * 100)));
}

export function interestPointAt(
  curve: InterestPoint[],
  time: number,
): InterestPoint | null {
  if (curve.length === 0) return null;
  const second = Math.max(
    0,
    Math.min(curve.length - 1, Math.floor(time)),
  );
  return curve[second] ?? curve[curve.length - 1];
}

/**
 * Backend'deki `derive_state` ile aynı kuralı uygular.
 * Eşik değiştirildiğinde ilk iki saniyenin "meraklı" durumu da yeniden hesaplanır.
 */
export function deriveState(
  score: number,
  second: number,
  flags: ("confusion" | "anger")[],
  threshold: number,
): CharacterState {
  if (second <= 1 && score >= threshold) return "curious";
  if (score >= 86) return "laughing";
  if (score >= 70) return "enjoying";
  if (score >= 58) return "neutral";
  if (flags.includes("confusion")) return "confused";
  if (flags.includes("anger")) return "angry";
  return "bored";
}

export const STATE_LABELS: Record<CharacterState, string> = {
  waiting: "Bekliyor",
  curious: "Meraklı",
  enjoying: "Keyifli",
  laughing: "Gülüyor",
  neutral: "Nötr",
  bored: "Sıkılmış",
  confused: "Kafası karışmış",
  angry: "Sinirli",
  swiping: "Kaydırıp geçiyor",
};

export const STATE_TONE: Record<CharacterState, string> = {
  waiting: "#8f8b84",
  curious: "#63d8b6",
  enjoying: "#f5b942",
  laughing: "#ff9a5c",
  neutral: "#c9c2b4",
  bored: "#9b9488",
  confused: "#b39bff",
  angry: "#ff6d6d",
  swiping: "#ff6d6d",
};

export const CATEGORY_LABELS: Record<IssueCategory, string> = {
  hook: "Kanca",
  audio: "Ses",
  subtitle: "Altyazı",
  visual: "Görüntü",
  pacing: "Tempo",
  content: "İçerik",
  ai: "AI yorumu",
};

export const CATEGORY_COLORS: Record<IssueCategory, string> = {
  hook: "#ffd166",
  audio: "#63d8b6",
  subtitle: "#b39bff",
  visual: "#6db5ff",
  pacing: "#ff9a5c",
  content: "#f28fbd",
  ai: "#ff7a59",
};

export const SEVERITY_LABELS: Record<Severity, string> = {
  critical: "Kritik",
  high: "Yüksek",
  medium: "Orta",
  low: "Düşük",
};

export const SEVERITY_ORDER: Record<Severity, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
};

export const STAGE_STATUS_LABELS: Record<StageStatus, string> = {
  pending: "Sırada",
  running: "Sürüyor",
  done: "Tamamlandı",
  skipped: "Atlandı",
  warning: "Uyarı",
  error: "Hata",
};

export const ISSUE_FLAGS = [
  "too_long",
  "too_fast",
  "too_short",
  "edge_overflow",
  "under_ui",
  "low_confidence",
  "spelling",
] as const;

export const OCR_FLAG_LABELS: Record<string, string> = {
  too_long: "Uzun satır",
  too_fast: "Hızlı okuma",
  too_short: "Kısa ekran süresi",
  edge_overflow: "Kenara taşıyor",
  under_ui: "Arayüz altında",
  low_confidence: "Düşük OCR güveni",
  spelling: "Yazım hatası",
};

export function scoreTone(score: number | null): string {
  if (score === null) return "#8f8b84";
  if (score >= 86) return "#ff9a5c";
  if (score >= 70) return "#f5b942";
  if (score >= 58) return "#63d8b6";
  if (score >= 42) return "#d8b48a";
  return "#ff6d6d";
}
