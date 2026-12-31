import { DEFAULT_THRESHOLD, deriveState, computeSkipSecond, predictedRetention } from "./interest";
import type {
  AnalysisResult,
  AudioMetrics,
  CharacterState,
  ContentMetrics,
  Factor,
  FrameMetric,
  HookMetrics,
  InterestPoint,
  Issue,
  OcrLine,
  PriorityFix,
  SceneMetrics,
  SubtitleMetrics,
  Transcript,
  VideoMeta,
  VisualMetrics,
} from "./types";

export const DEMO_VIDEO_URL = "/demo.mp4";
export const DEMO_DURATION = 22;

export type DemoVariant = "skip" | "strong";

function makeCurve(
  rows: Array<{ second: number; score: number; factors: Factor[]; flags?: ("confusion" | "anger")[] }>,
): InterestPoint[] {
  return rows.map(({ second, score, factors, flags = [] }) => ({
    second,
    start: second,
    end: second + 1,
    score,
    state: deriveState(score, second, flags, DEFAULT_THRESHOLD),
    flags,
    factors,
    reasons: factors.map((factor) =>
      factor.delta >= 0 ? `${factor.label} (+${factor.delta})` : `${factor.label} (${factor.delta})`,
    ),
  }));
}

const skipCurve = makeCurve([
  {
    second: 0,
    score: 64,
    factors: [
      { label: "İlk saniyede konuşma başlıyor", delta: 8 },
      { label: "Görsel kanca henüz zayıf", delta: -6 },
    ],
  },
  {
    second: 1,
    score: 79,
    factors: [
      { label: "Net soru cümlesi merak uyandırıyor", delta: 12 },
      { label: "Altyazı okunaklı", delta: 5 },
    ],
  },
  {
    second: 2,
    score: 88,
    factors: [
      { label: "Beklenmedik görsel kesme", delta: 24 },
      { label: "Konuşma temposu akıcı", delta: 2 },
    ],
  },
  {
    second: 3,
    score: 75,
    factors: [{ label: "Çözüme dair ipucu veriliyor", delta: 13 }],
  },
  { second: 4, score: 66, factors: [{ label: "Akıcı anlatım", delta: 4 }] },
  {
    second: 5,
    score: 58,
    factors: [{ label: "Uzun cümle altyazıda sıkışıyor", delta: -4 }],
  },
  {
    second: 6,
    score: 49,
    factors: [
      { label: "Gereksiz duraksama başlıyor", delta: -9 },
      { label: "Görüntü değişmiyor", delta: -4 },
    ],
  },
  {
    second: 7,
    score: 37,
    flags: ["confusion"],
    factors: [
      { label: "Altyazı arayüz alanına taşıyor", delta: -12 },
      { label: "Okuma hızı 26 karakter/sn", delta: -7 },
      { label: "Duraksama uzuyor", delta: -6 },
    ],
  },
  {
    second: 8,
    score: 34,
    flags: ["confusion"],
    factors: [
      { label: "Duraksama 2 saniyeyi aştı", delta: -14 },
      { label: "Altyazı alt butonların altında", delta: -6 },
      { label: "Yeni bilgi verilmiyor", delta: -8 },
    ],
  },
  {
    second: 9,
    score: 53,
    flags: ["anger"],
    factors: [
      { label: "Müzik yatağı konuşmayla yarışıyor", delta: -6 },
      { label: "Ses tepeye yaklaşıyor", delta: -3 },
    ],
  },
  {
    second: 10,
    score: 72,
    factors: [{ label: "Yeni sahnede tempo yeniden açılıyor", delta: 10 }],
  },
  {
    second: 11,
    score: 90,
    factors: [
      { label: "Beklenmeyen sonuç görseli", delta: 18 },
      { label: "Kısa ve vurucu cümle", delta: 10 },
    ],
  },
  {
    second: 12,
    score: 81,
    factors: [
      { label: "Kısa ve net anlatım", delta: 12 },
      { label: "Sahne geçişi zamanında", delta: 7 },
    ],
  },
  {
    second: 13,
    score: 68,
    factors: [{ label: "Örnek açıklaması net", delta: 6 }],
  },
  {
    second: 14,
    score: 55,
    factors: [{ label: "Görüntü 1,8 saniyedir değişmiyor", delta: -7 }],
  },
  {
    second: 15,
    score: 47,
    flags: ["confusion"],
    factors: [
      { label: "Altyazı sağdaki buton alanında", delta: -10 },
      { label: "Okuma hızı sınırda", delta: -5 },
    ],
  },
  {
    second: 16,
    score: 39,
    flags: ["anger"],
    factors: [
      { label: "Ses tepe seviyesi sınırı aşıyor", delta: -15 },
      { label: "Uzun duraksama", delta: -8 },
    ],
  },
  { second: 17, score: 62, factors: [{ label: "Yeni sahneyle tempo toparlanıyor", delta: 0 }] },
  {
    second: 18,
    score: 76,
    factors: [{ label: "Somut örnek ve net cümle", delta: 14 }],
  },
  {
    second: 19,
    score: 84,
    factors: [
      { label: "Kısa vurucu cümle", delta: 16 },
      { label: "Görsel destek", delta: 6 },
    ],
  },
  { second: 20, score: 70, factors: [{ label: "Net kapanış cümlesi", delta: 8 }] },
  {
    second: 21,
    score: 72,
    factors: [{ label: "Çağrı cümlesi zamanında", delta: 10 }],
  },
]);

const strongScores = [70, 86, 92, 84, 78, 75, 73, 70, 74, 79, 87, 93, 88, 80, 76, 74, 77, 83, 89, 86, 82, 88];
const strongCurve = makeCurve(
  strongScores.map((score, second) => ({
    second,
    score,
    factors: [
      {
        label:
          score >= 86
            ? "Kanca ve görsel ritim izleyiciyi yakalıyor"
            : score >= 75
              ? "Tempo ve anlatım dengesi korunuyor"
              : "Akış stabil; küçük bir tempo düşüşü var",
        delta: Math.min(24, Math.max(1, score - 62)),
      },
    ],
  })),
);

const video: VideoMeta = {
  duration: DEMO_DURATION,
  width: 1080,
  height: 1920,
  fps: 30,
  aspect_ratio: 0.5625,
  is_vertical: true,
  has_audio: true,
  video_codec: "h264",
  audio_codec: "aac",
  size_bytes: 2_400_000,
  bitrate_kbps: 872,
};

const transcript: Transcript = {
  status: "ok",
  language: "tr",
  language_probability: 0.98,
  text:
    "Kahvenin acı olmasının tek sebebi pahalı çekirdekler değil. Yanlış sıcaklıkla demliyorsun. Su 96 dereceye geldiğinde çekirdeği yakmaya başlıyorsun. 92 dereceye düştüğünde ne oluyor biliyor musun? Acılık kayboluyor, tatlılık ortaya çıkıyor. Şimdi bir dakika bekle. Sabırlı olan kazanıyor. Üçüncü adımda sonucu göreceksin. Kaydet, yarın dene.",
  words: [],
  segments: [
    { start: 0.15, end: 3.4, text: "Kahvenin acı olmasının tek sebebi pahalı çekirdekler değil." },
    { start: 3.6, end: 6.4, text: "Yanlış sıcaklıkla demliyorsun." },
    { start: 6.5, end: 9.8, text: "Su 96 dereceye geldiğinde çekirdeği yakmaya başlıyorsun." },
    { start: 10.2, end: 13.2, text: "92 dereceye düştüğünde ne oluyor biliyor musun?" },
    { start: 13.4, end: 16.0, text: "Acılık kayboluyor, tatlılık ortaya çıkıyor." },
    { start: 16.4, end: 18.6, text: "Şimdi bir dakika bekle. Sabırlı olan kazanıyor." },
    { start: 18.8, end: 21.8, text: "Üçüncü adımda sonucu göreceksin. Kaydet, yarın dene." },
  ],
  detail: null,
};

const skippingLines: OcrLine[] = [
  {
    id: "ocr-1",
    kind: "caption",
    text: "Kahvenin acı olmasının tek sebebi pahalı çekirdekler değil",
    start: 0.3,
    end: 3.2,
    duration: 2.9,
    chars: 58,
    cps: 20,
    confidence: 0.94,
    box: { x: 0.09, y: 0.71, w: 0.82, h: 0.09 },
    flags: ["too_long"],
    matched_words: 8,
    spelling: [],
  },
  {
    id: "ocr-2",
    kind: "caption",
    text: "Yanlış sıcaklıkla demliyorsun",
    start: 3.6,
    end: 5.2,
    duration: 1.6,
    chars: 27,
    cps: 16.9,
    confidence: 0.96,
    box: { x: 0.18, y: 0.7, w: 0.64, h: 0.08 },
    flags: [],
    matched_words: 3,
    spelling: [],
  },
  {
    id: "ocr-3",
    kind: "caption",
    text: "Su 96 dereceye geldiğinde çekirdeği yakmaya başlıyorsun",
    start: 6.4,
    end: 8.3,
    duration: 1.9,
    chars: 52,
    cps: 27.4,
    confidence: 0.91,
    box: { x: 0.06, y: 0.79, w: 0.88, h: 0.1 },
    flags: ["edge_overflow", "under_ui", "too_fast", "low_confidence"],
    matched_words: 6,
    spelling: [],
  },
  {
    id: "ocr-4",
    kind: "caption",
    text: "92 dereceye düştüğünde ne oluyor biliyor musun",
    start: 10.1,
    end: 12.0,
    duration: 1.9,
    chars: 44,
    cps: 23.2,
    confidence: 0.95,
    box: { x: 0.1, y: 0.72, w: 0.8, h: 0.09 },
    flags: ["too_fast"],
    matched_words: 6,
    spelling: [],
  },
  {
    id: "ocr-5",
    kind: "caption",
    text: "Acılık kayboluyor tatlılık ortaya çıkıyor",
    start: 13.2,
    end: 15.4,
    duration: 2.2,
    chars: 39,
    cps: 17.7,
    confidence: 0.96,
    box: { x: 0.13, y: 0.78, w: 0.76, h: 0.09 },
    flags: ["under_ui"],
    matched_words: 5,
    spelling: [],
  },
  {
    id: "ocr-6",
    kind: "caption",
    text: "Şimdi bir dakika bekle Sabırlı olan kazanıyor",
    start: 16.3,
    end: 18.4,
    duration: 2.1,
    chars: 42,
    cps: 20,
    confidence: 0.93,
    box: { x: 0.11, y: 0.72, w: 0.72, h: 0.09 },
    flags: ["too_short"],
    matched_words: 6,
    spelling: [],
  },
  {
    id: "ocr-7",
    kind: "caption",
    text: "Kaydet yarın dene",
    start: 19.5,
    end: 21.7,
    duration: 2.2,
    chars: 16,
    cps: 7.3,
    confidence: 0.97,
    box: { x: 0.32, y: 0.73, w: 0.36, h: 0.08 },
    flags: [],
    matched_words: 3,
    spelling: [],
  },
];

const subtitles: SubtitleMetrics = {
  status: "ok",
  line_count: 7,
  caption_count: 7,
  max_chars: 58,
  avg_cps: 21.9,
  max_cps: 27.4,
  avg_duration: 2.1,
  min_duration: 1.6,
  latency: {
    status: "ok",
    mean_ms: 286,
    median_ms: 200,
    mean_abs_ms: 312,
    late_ratio: 0.66,
    resolution_ms: 333,
    matched_words: 22,
    total_words: 37,
    samples: [
      { word: "Kahvenin", spoken_at: 0.34, shown_at: 0.3, lag_ms: -40, line_id: "ocr-1" },
      { word: "acı", spoken_at: 0.78, shown_at: 0.3, lag_ms: -480, line_id: "ocr-1" },
      { word: "Yanlış", spoken_at: 3.44, shown_at: 3.67, lag_ms: 233, line_id: "ocr-2" },
      { word: "sıcaklıkla", spoken_at: 3.88, shown_at: 3.67, lag_ms: -213, line_id: "ocr-2" },
      { word: "Su", spoken_at: 6.26, shown_at: 6.67, lag_ms: 406, line_id: "ocr-3" },
      { word: "dereceye", spoken_at: 6.7, shown_at: 6.67, lag_ms: -33, line_id: "ocr-3" },
      { word: "çekirdeği", spoken_at: 7.34, shown_at: 6.67, lag_ms: -673, line_id: "ocr-3" },
      { word: "başlıyorsun", spoken_at: 8.28, shown_at: 6.67, lag_ms: -1613, line_id: "ocr-3" },
      { word: "dereceye", spoken_at: 10.38, shown_at: 10.0, lag_ms: -380, line_id: "ocr-4" },
      { word: "düştüğünde", spoken_at: 10.86, shown_at: 10.0, lag_ms: -860, line_id: "ocr-4" },
      { word: "biliyor", spoken_at: 12.02, shown_at: 10.0, lag_ms: -2020, line_id: "ocr-4" },
      { word: "Acılık", spoken_at: 13.42, shown_at: 13.33, lag_ms: -87, line_id: "ocr-5" },
      { word: "tatlılık", spoken_at: 14.28, shown_at: 13.33, lag_ms: -947, line_id: "ocr-5" },
      { word: "Şimdi", spoken_at: 16.42, shown_at: 16.33, lag_ms: -87, line_id: "ocr-6" },
      { word: "Kaydet", spoken_at: 20.18, shown_at: 20.0, lag_ms: -180, line_id: "ocr-7" },
      { word: "dene", spoken_at: 21.42, shown_at: 20.0, lag_ms: -1420, line_id: "ocr-7" },
    ],
    detail: "Gecikme, 333 ms OCR örnekleme çözünürlüğündedir; pozitif değer altyazının seslendirmeden sonra göründüğünü gösterir.",
  },
  spelling: { status: "checked", issues: [] },
  flagged: { too_long: 1, too_fast: 2, too_short: 1, edge_overflow: 1, under_ui: 2, low_confidence: 1 },
  detail: null,
};

const audio: AudioMetrics = {
  status: "ok",
  integrated_lufs: -15.2,
  true_peak_db: -0.6,
  loudness_range_lu: 7.4,
  mean_volume_db: -18.9,
  max_volume_db: -0.4,
  speech_rate_wpm: 171,
  pace_including_pauses_wpm: 156,
  word_count: 66,
  active_speech_seconds: 23.2,
  total_speech_span_seconds: 25.4,
  silence_segments: [
    { start: 5.6, end: 7.5, duration: 1.9 },
    { start: 8.9, end: 10.0, duration: 1.1 },
    { start: 16.9, end: 18.8, duration: 1.9 },
  ],
  silence_total_seconds: 4.9,
  longest_silence_seconds: 1.9,
  fillers: [
    { word: "şey", count: 2, seconds: [7.2, 16.1] },
    { word: "yani", count: 1, seconds: [15.4] },
  ],
  filler_count: 3,
  filler_ratio: 0.045,
  music_balance: {
    status: "estimated",
    music_ratio_db: -4.8,
    music_rms_db: -21.4,
    speech_rms_db: -16.6,
    verdict: "too_loud",
    detail: "Konuşma dışı bölgelerde sürekli enerji tespit edildi; müzik yatağı konuşmaya göre yalnızca 4,8 dB altta. Bu bir tahmindir.",
  },
  detail: null,
};

const scenes: SceneMetrics = {
  status: "ok",
  cuts: [2.1, 4.8, 10.2, 12.9, 17.8, 20.4],
  cut_count: 6,
  cuts_per_second: 0.27,
  avg_scene_duration: 3.67,
  longest_scene_seconds: 5.4,
  static_segments: [
    { start: 5.2, end: 7.8, duration: 2.6 },
    { start: 13.2, end: 15.6, duration: 2.4 },
  ],
  longest_static_seconds: 2.6,
  detail: null,
};

const frameScores: Array<[number, number, number, number | null, number | null, boolean]> = [
  [0, 122, 220, 0.48, 0.42, true],
  [1, 119, 218, 0.49, 0.42, true],
  [2, 135, 310, 0.54, 0.46, true],
  [3, 128, 295, 0.52, 0.45, true],
  [4, 124, 260, 0.5, 0.44, true],
  [5, 117, 235, 0.5, 0.46, true],
  [6, 112, 225, 0.51, 0.46, true],
  [7, 146, 290, 0.88, 0.68, false],
  [8, 142, 276, 0.87, 0.7, false],
  [9, 120, 215, 0.52, 0.45, true],
  [10, 131, 305, 0.5, 0.43, true],
  [11, 144, 342, 0.55, 0.47, true],
  [12, 126, 288, 0.52, 0.45, true],
  [13, 122, 250, 0.5, 0.45, true],
  [14, 115, 214, 0.5, 0.46, true],
  [15, 118, 220, 0.52, 0.46, true],
  [16, 150, 234, 0.53, 0.47, true],
  [17, 138, 300, 0.53, 0.45, true],
  [18, 128, 280, 0.5, 0.43, true],
  [19, 133, 296, 0.52, 0.45, true],
  [20, 126, 252, 0.5, 0.44, true],
  [21, 124, 248, 0.5, 0.44, true],
];

const frames: FrameMetric[] = frameScores.map(
  ([second, brightness, sharpness, subject_x, subject_y, framing_ok]) => ({
    second,
    brightness,
    sharpness,
    motion: second === 6 || second === 7 || second === 8 || second === 14 || second === 15 ? 1.1 : 9.4,
    subject_x,
    subject_y,
    subject_method: "face",
    faces: 1,
    framing_ok,
    dark: false,
    overexposed: false,
    blurry: false,
    static: second === 6 || second === 7 || second === 8 || second === 14 || second === 15,
  }),
);

const visual: VisualMetrics = {
  status: "ok",
  sampled_frames: 22,
  brightness_avg: 127,
  sharpness_avg: 262,
  blurry_seconds: [],
  dark_seconds: [],
  overexposed_seconds: [],
  framing_unsafe_seconds: [7, 8],
  blur_threshold: 55,
  dark_threshold: 38,
  overexposed_threshold: 205,
  frames,
  detail: null,
};

const hook: HookMetrics = {
  status: "ok",
  score: 72,
  speech_onset: 0.15,
  first_words: "Kahvenin acı olmasının tek sebebi pahalı çekirdekler değil",
  word_count: 9,
  has_question: false,
  has_number: false,
  text_overlays: [
    { start: 0.3, end: 3.2, text: "Kahvenin acı olmasının tek sebebi pahalı çekirdekler değil" },
  ],
  cuts_in_first_3s: 1,
  mean_motion: 8.7,
  factors: [
    { label: "Konuşma 0,15. saniyede başlıyor", delta: 15 },
    { label: "İlk 3 saniyede 9 kelime var", delta: 10 },
    { label: "İlk 3 saniyede 1 sahne kesmesi var", delta: 8 },
    { label: "Başlık metni ekranda", delta: 10 },
    { label: "Soru veya sayı kancası yok", delta: 0 },
  ],
  detail: null,
};

const content: ContentMetrics = {
  status: "ok",
  word_count: 66,
  repeated_phrases: [
    { phrase: "bir dakika bekle", count: 2, seconds: [16.4, 17.3] },
  ],
  ending: {
    status: "ok",
    cta_detected: true,
    cta_phrases: ["kaydet", "dene"],
    last_words: "Üçüncü adımda sonucu göreceksin. Kaydet, yarın dene.",
    mean_interest: 74.5,
    trailing_silence_seconds: 0,
    detail: null,
  },
  detail: null,
};

const skipIssues: Issue[] = [
  {
    id: "m-pacing-pause",
    category: "pacing",
    title: "Duraksama ve durgun görüntü aynı ana denk geliyor",
    start: 5.6,
    end: 8.3,
    severity: "high",
    severity_label: "Yüksek",
    what: "5,6–8,3 saniyeleri arasında konuşma neredeyse duruyor, görüntü değişmiyor ve yeni bilgi gelmiyor.",
    why: "İzleyici kısa videoda boşluğu hemen fark eder; iki saniyeyi aşan duraksama ilgiyi düşürür ve kaydırma isteğini artırır.",
    how_to_fix: "6–8. saniyelerdeki cümleyi kısaltın veya kesin; aradaki boşluğa yeni bir sahne, yakın plan ya da sonucu gösteren bir görsel ekleyin.",
    evidence: "En uzun sessizlik 1,9 sn · görüntü 2,6 sn boyunca durgun · saniyelik ilgi 58 → 49 → 37 → 34",
    source: "measurement",
  },
  {
    id: "m-subtitle-overflow",
    category: "subtitle",
    title: "Altyazı alt arayüz alanına taşıyor",
    start: 6.4,
    end: 9.0,
    severity: "critical",
    severity_label: "Kritik",
    what: "6,4–8,3 saniyeleri arasındaki altyazının alt kenarı ekranın %79'una iniyor ve sağdaki buton alanına giriyor.",
    why: "Altyazı, açıklama ve buton katmanının altında kalınca okunmuyor; izleyici cümleyi yakalayamadan sonraki sahneye geçiyor.",
    how_to_fix: "Altyazı bloğunu alt %20'lik güvenli alandan yukarı çekin, sağdaki %18'lik buton şeridinden uzak tutun ve satırı iki kısa satıra bölün.",
    evidence: "OCR kutusu x=%6, y=%79, genişlik=%88 · alt arayüz ve sağ buton şeridiyle kesişim",
    source: "measurement",
  },
  {
    id: "m-subtitle-fast",
    category: "subtitle",
    title: "Altyazı okuma hızı sınırın üzerinde",
    start: 6.4,
    end: 8.3,
    severity: "high",
    severity_label: "Yüksek",
    what: "52 karakterlik satır 1,9 saniyede ekranda kalıyor; okuma hızı 27,4 karakter/saniyeye çıkıyor.",
    why: "Okuma hızı 20 karakter/saniyeyi aştığında izleyici metni bitiremeden sahne değişir; bu da ‘kaçırdım’ hissi ve bilişsel yük yaratır.",
    how_to_fix: "Satırı en fazla 38–40 karakterlik iki parçaya bölün veya ekranda kalma süresini en az 2,5 saniyeye çıkarın. Konuşmayla aynı anda bir fikir gösterin.",
    evidence: "52 karakter / 1,9 sn = 27,4 karakter/sn · öneri ≤ 20 karakter/sn",
    source: "measurement",
  },
  {
    id: "m-audio-music",
    category: "audio",
    title: "Müzik yatağı konuşmayla yarışıyor",
    start: 8.8,
    end: 10.2,
    severity: "high",
    severity_label: "Yüksek",
    what: "Konuşma dışı bölgelerde müzik enerjisi -21,4 dBFS; konuşma seviyesinden yalnızca 4,8 dB altta.",
    why: "Müzik konuşmaya yaklaşınca kelimelerin seçilmesi zorlaşır, izleyici anlatımdan kopar. Kısa videoda bu özellikle kulaklıkta yorucu olur.",
    how_to_fix: "Müziği konuşmanın en az 12–15 dB altına düşürün; konuşma sırasında otomatik ‘ducking’ uygulayın ve 8–10. saniyelerdeki vurguyu artırın.",
    evidence: "Tahmini müzik/konuşma oranı -4,8 dB · entegre ses -15,2 LUFS · tepe -0,6 dBTP",
    source: "measurement",
  },
  {
    id: "m-visual-static",
    category: "visual",
    title: "Uzun süre değişmeyen görüntü",
    start: 13.2,
    end: 15.6,
    severity: "medium",
    severity_label: "Orta",
    what: "13,2–15,6 saniyeleri arasında kadraj neredeyse hiç değişmiyor; hareket skoru 1,2 seviyesinde kalıyor.",
    why: "Hareketin durduğu yerde izleyicinin gözü sabitlenir ve tempo algısı düşer; ekranda yeni bir uyaran olmadığı için dikkat dağılır.",
    how_to_fix: "Bu aralığa yakın plan, ürün detayı veya önce/sonra karşılaştırması ekleyin; en az 2 saniyede bir kadraj veya ölçek değişimi kullanın.",
    evidence: "Durgun segment 13,2–15,6 sn (2,4 sn) · hareket skoru < 2,0",
    source: "measurement",
  },
  {
    id: "m-subtitle-ui-right",
    category: "subtitle",
    title: "Metin sağdaki buton alanının altında kalıyor",
    start: 14.6,
    end: 16.2,
    severity: "medium",
    severity_label: "Orta",
    what: "14,6–16,0 saniyeleri arasında altyazı, sağdaki dikey buton şeridinin (ekranın son %18'i) içine giriyor.",
    why: "Beğeni ve kaydetme butonları metnin bir kısmını kapatır; izleyici özellikle satır sonlarındaki kelimeleri okuyamaz.",
    how_to_fix: "Metin kutusunun sağ kenarını ekran genişliğinin %78'inde bitirin; uzun satırları sola hizalı iki satıra bölün.",
    evidence: "OCR kutusu x=%13, genişlik=%76 → sağ kenar %89 · sağ arayüz şeridi x ≥ %82",
    source: "measurement",
  },
  {
    id: "m-audio-peak",
    category: "audio",
    title: "Ses tepe seviyesi sınırı aşıyor",
    start: 15.8,
    end: 16.8,
    severity: "medium",
    severity_label: "Orta",
    what: "15,8–16,7 saniyeleri arasında ses tepe değeri -0,6 dBTP; kırpılma sınırı olan -1 dBTP'nin üzerinde.",
    why: "Tepeye yakın sesler hoparlörde bozulma ve ani yükselme olarak algılanır; bu da izleyicide rahatsızlık ve kopma yaratır.",
    how_to_fix: "Ana sesi -1 dBTP, entegre sesi -14 LUFS civarına çekin; vurgulu kelimelerde limiter kullanın ve müziği aynı anda kısın.",
    evidence: "True peak -0,6 dBTP · öneri ≤ -1 dBTP",
    source: "measurement",
  },
  {
    id: "ai-1",
    category: "ai",
    title: "Çözüm ipucu 10. saniyeye kadar erteleniyor",
    start: 6.0,
    end: 10.0,
    severity: "medium",
    severity_label: "Orta",
    what: "Yorum: Video, ‘neden acı oluyor’ sorusunu 3–5. saniyede bırakıp asıl çözümü 10. saniyede veriyor; aradaki boşluk merakı canlı tutmuyor.",
    why: "Merak boşluğu yeni bilgiyle beslenmezse izleyici çözümü beklemek yerine kaydırmayı seçer. Özellikle 6–8. saniyedeki duraksama bu etkiyi büyütüyor.",
    how_to_fix: "Çözümün ilk parçasını 6. saniyeye taşıyın (‘Sıcaklığı 4 derece düşürünce…’ gibi) veya 6–8 arasına sonucun kısa bir görselini koyun.",
    evidence: "Ölçülen ilgi eğrisi 6–8. saniyelerde eşiğin altına iniyor; transkriptte çözüm ifadesi 10,2. saniyede başlıyor.",
    source: "ai",
  },
  {
    id: "ai-2",
    category: "ai",
    title: "Kanca iyi, ama ikinci cümle tempoyu düşürüyor",
    start: 3.4,
    end: 5.8,
    severity: "medium",
    severity_label: "Orta",
    what: "Yorum: İlk cümle güçlü bir iddiayla açılıyor; hemen ardından gelen kısa açıklama tempoyu düşürüyor ve kancanın vaat ettiği enerjiyi geri çekiyor.",
    why: "İzleyici ilk saniyede verilen vaadi hemen bir sonraki adımda görmek ister. Araya yavaş bir açıklama girince ‘bu video böyle devam edecek’ beklentisi oluşur.",
    how_to_fix: "İlk iddiadan sonra doğrudan görsel kanıta geçin; ‘yanlış sıcaklık’ cümlesini bir önceki cümleyle birleştirip 3–4. saniyeleri kısaltın.",
    evidence: "İlk 3 saniye kanca puanı 72; 4–5. saniyelerde ilgi 66 → 58’e geriliyor.",
    source: "ai",
  },
];

const skipFixes: PriorityFix[] = [
  {
    rank: 1,
    title: "Altyazıyı güvenli alana taşı ve iki satıra böl",
    detail:
      "6–9. saniyeler arasındaki alt arayüz ve sağ buton çakışmasını kaldırın. Satırları en fazla 38–40 karakter yapın, okuma hızını 20 karakter/sn altına indirin.",
    issue_ids: ["m-subtitle-overflow", "m-subtitle-fast", "m-subtitle-ui-right"],
    start: 6.4,
    end: 9.0,
    source: "ai",
  },
  {
    rank: 2,
    title: "6–8. saniyelerdeki duraksamayı kes",
    detail:
      "Konuşmanın durduğu 1,9 saniyelik boşluğu ve durgun görüntüyü kaldırın; araya sonucu gösteren kısa bir görsel veya yeni bir cümle koyun.",
    issue_ids: ["m-pacing-pause", "ai-1"],
    start: 5.6,
    end: 8.3,
    source: "ai",
  },
  {
    rank: 3,
    title: "Müziği konuşmanın altına çek, tepeyi sınırla",
    detail:
      "Müzik yatağını konuşmadan 12–15 dB aşağı alın; 15,8–16,7 arasındaki -0,6 dBTP tepeyi -1 dBTP altına indirin.",
    issue_ids: ["m-audio-music", "m-audio-peak"],
    start: 8.8,
    end: 16.8,
    source: "ai",
  },
  {
    rank: 4,
    title: "Durgun kadrajı 2 saniyede bir kır",
    detail:
      "13–16. saniyeler arasına yakın plan veya önce/sonra karşılaştırması ekleyin. Sağ buton şeridini boş bırakacak şekilde metni yeniden konumlandırın.",
    issue_ids: ["m-visual-static", "m-subtitle-ui-right"],
    start: 13.2,
    end: 16.2,
    source: "ai",
  },
  {
    rank: 5,
    title: "Çözümü 6. saniyeye öne al",
    detail:
      "İlk iddiadan sonra doğrudan görsel kanıta geçin; çözümün ilk parçasını 10. saniyeden 6. saniyeye taşıyıp ikinci cümleyi kısaltın.",
    issue_ids: ["ai-2", "ai-1"],
    start: 3.4,
    end: 10.0,
    source: "ai",
  },
];

const skipResultBase: AnalysisResult = {
  id: "demo",
  demo: true,
  created_at: "2026-01-01T00:00:00.000Z",
  duration: DEMO_DURATION,
  threshold: DEFAULT_THRESHOLD,
  video,
  transcript,
  ocr: {
    status: "ok",
    lines: skippingLines,
    frames_analyzed: 66,
    sample_fps: 3,
    detail: null,
  },
  audio,
  subtitles,
  scenes,
  visual,
  hook,
  content,
  interest_curve: skipCurve,
  skip_second: computeSkipSecond(skipCurve, DEFAULT_THRESHOLD),
  predicted_retention: predictedRetention(
    computeSkipSecond(skipCurve, DEFAULT_THRESHOLD),
    DEMO_DURATION,
  ),
  issues: skipIssues,
  score: {
    value: 64,
    label: "İyi",
    method:
      "Ölçülen alt puanların ağırlıklı ortalaması: kanca %25, tempo %20, ses %15, altyazı %15, görüntü %10, içerik %15.",
    subscores: [
      { key: "hook", label: "Kanca", score: 72, detail: "Konuşma 0,15 sn’de başlıyor; soru/sayı kancası yok." },
      { key: "pacing", label: "Tempo", score: 54, detail: "1,9 sn’lik iki duraksama ve 2,6 sn’lik durgun görüntü tempoyu düşürüyor." },
      { key: "audio", label: "Ses", score: 58, detail: "Müzik konuşmaya çok yakın; tepe seviyesi -0,6 dBTP." },
      { key: "subtitle", label: "Altyazı", score: 52, detail: "Okuma hızı 27,4 karakter/sn’ye çıkıyor; iki yerde arayüz alanına taşıyor." },
      { key: "visual", label: "Görüntü", score: 66, detail: "Netlik ve ışık iyi; iki durgun segment ve iki güvensiz kadraj var." },
      { key: "content", label: "İçerik", score: 74, detail: "Çağrı cümlesi var; bir ifade tekrar ediyor." },
    ],
  },
  priority_fixes: skipFixes,
  ai: {
    status: "ok",
    provider: "google",
    model: "ornek-model",
    input_mode: "video+kareler+metin",
    summary:
      "Kanca ilk üç saniyede işini yapıyor: net bir iddia ve hızlı bir giriş var. Video 5–9. saniyeler arasında aynı anda üç şeyi kaybediyor — konuşma duruyor, görüntü değişmiyor ve altyazı arayüzün altına kayıyor. İzleyici tam burada kaydırıyor. 10. saniyeden sonra tempo yeniden açılıyor ve final güçlü; asıl kazanç, çözümü 6. saniyeye öne almak ve altyazıyı güvenli alana taşımak.",
    strengths: [
      "İlk cümle net bir iddia kuruyor; konuşma 0,15. saniyede başlıyor.",
      "10–13. saniyeler arasındaki görsel kesme ve kısa cümle ritmi ilgiyi yeniden yükseltiyor.",
      "Kapanışta ‘Kaydet, yarın dene’ çağrısı zamanında ve kısa.",
    ],
    caveats: [
      "Bu bir örnek analizdir; gerçek ölçüm değildir.",
      "İlgi puanı gerçek izleyici verisinden değil, ölçülen özelliklerden türetilen bir tahmindir.",
    ],
    detail: "Örnek veri — API çağrısı yapılmadı.",
    generated_at: "2026-01-01T00:00:00.000Z",
    latency_ms: 4200,
    fallback_note: null,
  },
  notes: [
    "Bu ekran örnek veriyle çalışır; gerçek bir video analizi veya yapay zeka çağrısı yapılmaz.",
    "İlgi puanı gerçek izleyici davranışı değil, ölçülebilir ipuçlarından üretilen bir tahmindir.",
    "Eşik altı iki saniye üst üste gelirse izleyici ikinci saniyede kaydırır.",
  ],
};

const strongIssues: Issue[] = [
  {
    id: "ai-s1",
    category: "ai",
    title: "Orta bölüm tek cümleyle daha da sıkışabilir",
    start: 4.0,
    end: 6.5,
    severity: "low",
    severity_label: "Düşük",
    what: "Yorum: 4–6. saniyeler arasındaki açıklama doğru ama biraz uzun; aynı bilgi tek cümlede verilebilir.",
    why: "Kanca sonrası ilk nefes alanı kısaldıkça izleyici ana fikri daha erken kavrar; bu, videoyu tamamen izleme olasılığını yükseltir.",
    how_to_fix: "İki cümleyi birleştirin ve gereksiz sıfatları çıkarın; tempoyu ilk 10 saniye boyunca sabit tutun.",
    evidence: "Yorum: ilgi eğrisi 4–6. saniyelerde 78–75 bandında yatay seyrediyor.",
    source: "ai",
  },
  {
    id: "ai-s2",
    category: "ai",
    title: "Görsel çeşitlilik finalde artırılabilir",
    start: 12.0,
    end: 15.0,
    severity: "low",
    severity_label: "Düşük",
    what: "Yorum: 12–15. saniyeler arasındaki kadraj aynı kaldığı için finalde küçük bir görsel sürpriz eklenebilir.",
    why: "Son üçte birde tanıdık kadrajın devam etmesi, izleyicinin ‘gerisini biliyorum’ hissini güçlendirebilir.",
    how_to_fix: "Final cümlesinden önce kısa bir yakın plan veya önce/sonra kıyası ekleyin; toplam süreyi değiştirmeyin.",
    evidence: "Yorum: ölçülen 1 fps karelerinde 12–15. saniyeler arasında kesme yok.",
    source: "ai",
  },
];

const strongFixes: PriorityFix[] = [
  {
    rank: 1,
    title: "Orta bölümdeki iki cümleyi tek cümleye indir",
    detail: "4–6. saniyelerdeki açıklamayı sıkıştırın; ilk 10 saniyedeki ritmi sabit tutun.",
    issue_ids: ["ai-s1"],
    start: 4.0,
    end: 6.5,
    source: "ai",
  },
  {
    rank: 2,
    title: "Finale küçük bir görsel sürpriz ekle",
    detail: "12–15. saniyelerdeki sabit kadrajı yakın plan veya önce/sonra kıyasıyla bölün.",
    issue_ids: ["ai-s2"],
    start: 12.0,
    end: 15.0,
    source: "ai",
  },
];

const strongResultBase: AnalysisResult = {
  ...skipResultBase,
  interest_curve: strongCurve,
  skip_second: null,
  predicted_retention: 100,
  issues: strongIssues,
  priority_fixes: strongFixes,
  score: {
    value: 88,
    label: "Çok güçlü",
    method: skipResultBase.score.method,
    subscores: [
      { key: "hook", label: "Kanca", score: 90, detail: "İlk saniyede net iddia, ikinci saniyede görsel kesme." },
      { key: "pacing", label: "Tempo", score: 86, detail: "Kesme aralıkları dengeli; uzun duraksama yok." },
      { key: "audio", label: "Ses", score: 84, detail: "Konuşma anlaşılır; müzik yatağı dengeli." },
      { key: "subtitle", label: "Altyazı", score: 88, detail: "Okuma hızı 17,8 karakter/sn; güvenli alan içinde." },
      { key: "visual", label: "Görüntü", score: 88, detail: "Net, iyi ışıklı ve merkezî kadraj." },
      { key: "content", label: "İçerik", score: 86, detail: "Kanca–gelişme–final akışı net; çağrı cümlesi var." },
    ],
  },
  ai: {
    status: "ok",
    provider: "google",
    model: "ornek-model",
    input_mode: "video+kareler+metin",
    summary:
      "Bu örnekte kanca, tempo ve final birlikte çalışıyor. İlk saniyede net bir iddia kuruluyor, ikinci saniyede görsel kesme merakı besliyor ve sona kadar yeni bilgi gelmeye devam ediyor. İzleyici videoyu sonuna kadar izleyip beğeniyor. Yalnızca iki küçük iyileştirme kaldı: orta bölümde bir cümleyi kısaltmak ve finale küçük bir görsel çeşitlilik eklemek.",
    strengths: [
      "İlk 3 saniye güçlü: net iddia, hızlı giriş ve görsel kesme bir arada.",
      "İlgi eğrisi 70’in altına inmiyor; hiçbir saniye kaydırma eşiğine yaklaşmıyor.",
      "Finalde çağrı cümlesi net ve zamanında.",
    ],
    caveats: [
      "Bu bir örnek analizdir; gerçek ölçüm değildir.",
      "İlgi puanı ve ‘beğenir’ sonucu tahmindir; gerçek izleyici verisi değildir.",
    ],
    detail: "Örnek veri — API çağrısı yapılmadı.",
    generated_at: "2026-01-01T00:00:00.000Z",
    latency_ms: 3900,
    fallback_note: null,
  },
  notes: [
    "Bu ekran örnek veriyle çalışır; gerçek bir video analizi veya yapay zeka çağrısı yapılmaz.",
    "İlgi puanı gerçek izleyici davranışı değil, ölçülebilir ipuçlarından üretilen bir tahmindir.",
    "Örnekte hiçbir saniye eşiğin altında kalmadığı için izleyici videoyu sonuna kadar izleyip beğenir.",
  ],
};

export function buildDemoResult(variant: DemoVariant = "skip"): AnalysisResult {
  return variant === "strong" ? strongResultBase : skipResultBase;
}

/** Testlerde ve hikâye anlatımında kullanılan güvenli kopya. */
export function cloneDemoResult(variant: DemoVariant = "skip"): AnalysisResult {
  return structuredClone(buildDemoResult(variant));
}

export const DEMO_STATE_TOUR: CharacterState[] = [
  "waiting",
  "curious",
  "enjoying",
  "laughing",
  "neutral",
  "bored",
  "confused",
  "angry",
  "swiping",
];
