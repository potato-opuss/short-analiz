"use client";

import { motion, useReducedMotion } from "motion/react";
import {
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  AudioLines,
  Captions,
  Check,
  CheckCircle2,
  ChevronDown,
  Circle,
  CircleAlert,
  Clock3,
  Eye,
  FileText,
  Film,
  Gauge,
  Heart,
  Info,
  KeyRound,
  Lightbulb,
  LoaderCircle,
  MinusCircle,
  Play,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Target,
  Timer,
  Wrench,
  XCircle,
  Zap,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  CATEGORY_COLORS,
  CATEGORY_LABELS,
  OCR_FLAG_LABELS,
  SEVERITY_LABELS,
  SEVERITY_ORDER,
  STAGE_STATUS_LABELS,
  scoreTone,
} from "@/lib/interest";
import { formatFileSize, formatNumber, formatTimecode } from "@/lib/format";
import type { DemoVariant } from "@/lib/demo";
import type {
  AnalysisResult,
  ApiError,
  AppScreen,
  Issue,
  IssueCategory,
  StageInfo,
  StageStatus,
  SubScore,
} from "@/lib/types";

interface ReportPanelProps {
  screen: AppScreen;
  result: AnalysisResult | null;
  stages: StageInfo[];
  progress: number;
  error: ApiError | null;
  file: File | null;
  selectedIssueId: string | null;
  onSelectIssue: (issue: Issue) => void;
  onRetryUpload: () => void;
  onChooseAnother: () => void;
  onStartDemo: (variant: DemoVariant) => void;
  onOpenSettings: () => void;
  hasCredentials: boolean;
  aiRetrying: boolean;
  aiRequestError: ApiError | null;
  onRequestAi: () => void;
  demoVariant: DemoVariant;
  onSwitchDemo: (variant: DemoVariant) => void;
  threshold: number;
  skipSecond: number | null;
  retention: number;
}

const PROVIDER_LABELS: Record<string, string> = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  google: "Google",
};

const FEATURE_PILLS = [
  { label: "Ses ve sessizlik", icon: AudioLines },
  { label: "Altyazı ve gecikme", icon: Captions },
  { label: "Netlik, ışık, kadraj", icon: Eye },
  { label: "Kanca ve tempo", icon: Gauge },
  { label: "Tekrar ve kapanış", icon: FileText },
];

function scoreLabel(value: number | null): string {
  if (value === null) return "Ölçülemedi";
  if (value >= 88) return "Çok güçlü";
  if (value >= 75) return "Güçlü";
  if (value >= 60) return "İyi";
  if (value >= 40) return "Geliştirilmeli";
  return "Zayıf";
}

function unavailable(value: number | null | undefined, unit = "", digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "tespit edilemedi";
  return `${formatNumber(value, digits)}${unit ? ` ${unit}` : ""}`;
}

function ScoreRing({ value }: { value: number | null }) {
  const reduce = useReducedMotion() ?? false;
  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  const fraction = value === null ? 0 : Math.max(0, Math.min(1, value / 100));
  const tone = scoreTone(value);
  return (
    <div className="relative grid h-[124px] w-[124px] shrink-0 place-items-center">
      <svg viewBox="0 0 112 112" className="absolute inset-0 h-full w-full -rotate-90" aria-hidden>
        <defs>
          <linearGradient id="score-ring-gradient" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor={tone} />
            <stop offset="100%" stopColor="#ff9a5c" />
          </linearGradient>
        </defs>
        <circle cx="56" cy="56" r={radius} fill="none" stroke="rgba(255,255,255,0.07)" strokeWidth="6.5" />
        <motion.circle
          cx="56"
          cy="56"
          r={radius}
          fill="none"
          stroke="url(#score-ring-gradient)"
          strokeWidth="6.5"
          strokeLinecap="round"
          strokeDasharray={circumference}
          initial={reduce ? false : { strokeDashoffset: circumference }}
          animate={{ strokeDashoffset: circumference * (1 - fraction) }}
          transition={reduce ? { duration: 0 } : { duration: 1.15, ease: [0.22, 1, 0.36, 1] }}
        />
        <circle cx="56" cy="56" r="50" fill="none" stroke="rgba(255,255,255,0.045)" strokeWidth="1" strokeDasharray="1 5" />
      </svg>
      <div className="relative flex flex-col items-center">
        <span className="font-display text-[40px] leading-none text-white tabular-nums">
          {value ?? "—"}
        </span>
        <span className="mt-1 text-[9.5px] font-bold uppercase tracking-[0.16em] text-white/42">
          {value === null ? "puan yok" : "/ 100"}
        </span>
      </div>
    </div>
  );
}

function SubScoreBar({ sub }: { sub: SubScore }) {
  const tone = scoreTone(sub.score);
  const reduce = useReducedMotion() ?? false;
  return (
    <div title={sub.detail}>
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[11px] font-bold text-white/72">{sub.label}</span>
        <span className="text-[11px] font-extrabold tabular-nums" style={{ color: sub.score === null ? "#8f8b84" : tone }}>
          {sub.score === null ? "tespit edilemedi" : sub.score}
        </span>
      </div>
      <div className="mt-1.5 h-[4px] overflow-hidden rounded-full bg-white/[0.07]">
        {sub.score !== null && (
          <motion.div
            className="h-full rounded-full"
            style={{ background: tone }}
            initial={reduce ? false : { width: 0 }}
            animate={{ width: `${Math.max(2, Math.min(100, sub.score))}%` }}
            transition={reduce ? { duration: 0 } : { duration: 0.9, ease: [0.22, 1, 0.36, 1], delay: 0.15 }}
          />
        )}
      </div>
      <p className="mt-1 line-clamp-2 text-[9.5px] leading-snug text-white/36">{sub.detail}</p>
    </div>
  );
}

function StageIcon({ status }: { status: StageStatus }) {
  if (status === "running") {
    return <LoaderCircle size={15} strokeWidth={2.4} className="animate-spin text-[#f5b942]" />;
  }
  if (status === "done") return <Check size={14} strokeWidth={3} />;
  if (status === "skipped") return <MinusCircle size={14} strokeWidth={2} />;
  if (status === "warning") return <AlertTriangle size={14} strokeWidth={2.2} />;
  if (status === "error") return <XCircle size={14} strokeWidth={2.2} />;
  return <Circle size={11} strokeWidth={2} />;
}

const STAGE_ICON_STYLE: Record<StageStatus, string> = {
  pending: "border-white/10 bg-white/[0.03] text-white/28",
  running: "border-[#f5b942]/35 bg-[#f5b942]/12 text-[#f5b942]",
  done: "border-[#63d8b6]/30 bg-[#63d8b6]/12 text-[#63d8b6]",
  skipped: "border-white/10 bg-white/[0.04] text-white/38",
  warning: "border-[#f5b942]/30 bg-[#f5b942]/10 text-[#f5c66c]",
  error: "border-[#ff7a6d]/35 bg-[#ff7a6d]/12 text-[#ff9a8f]",
};

function StageList({ stages, progress }: { stages: StageInfo[]; progress: number }) {
  const reduce = useReducedMotion() ?? false;
  const doneCount = stages.filter((stage) => stage.status === "done" || stage.status === "skipped" || stage.status === "warning").length;
  return (
    <div>
      <div className="mt-5 flex items-end justify-between gap-4">
        <div>
          <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-[#f5b942]">Analiz sürüyor</p>
          <h2 className="mt-1.5 font-display text-[30px] leading-none text-white">
            Ölçümler sırayla<span className="italic text-[#f5b942]"> işleniyor</span>
          </h2>
        </div>
        <div className="text-right">
          <p className="font-display text-[38px] leading-none text-white tabular-nums">{Math.round(progress)}%</p>
          <p className="mt-1 text-[9.5px] font-semibold uppercase tracking-[0.12em] text-white/36 tabular-nums">
            {doneCount}/{stages.length} aşama
          </p>
        </div>
      </div>
      <div className="mt-4 h-[5px] overflow-hidden rounded-full bg-white/[0.07]">
        <motion.div
          className="h-full rounded-full bg-gradient-to-r from-[#63d8b6] via-[#f5b942] to-[#ff9a5c]"
          animate={{ width: `${Math.max(2, Math.min(100, progress))}%` }}
          transition={reduce ? { duration: 0 } : { duration: 0.55, ease: "easeOut" }}
        />
      </div>
      <p className="mt-2.5 text-[11px] leading-relaxed text-white/45">
        Ölçümleri kod yapar; yapay zeka yalnızca en sonda ölçümleri yorumlar. Anahtar yoksa yorum adımı atlanır, ölçüm raporu yine tamamlanır.
      </p>

      <ol className="mt-5 space-y-1.5">
        {stages.map((stage, index) => {
          const running = stage.status === "running";
          const muted = stage.status === "pending";
          return (
            <motion.li
              key={stage.id}
              layout
              className={`flex items-start gap-3 rounded-2xl border px-3 py-2.5 transition-colors ${
                running
                  ? "border-[#f5b942]/22 bg-[#f5b942]/[0.055]"
                  : "border-transparent"
              }`}
            >
              <span className={`mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-full border ${STAGE_ICON_STYLE[stage.status]}`}>
                <StageIcon status={stage.status} />
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-start justify-between gap-3">
                  <p className={`text-[12px] font-bold leading-snug ${muted ? "text-white/34" : running ? "text-white" : "text-white/74"}`}>
                    <span className="mr-1.5 hidden text-[9px] font-extrabold tracking-wider text-white/24 tabular-nums sm:inline">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    {stage.label}
                  </p>
                  <span className={`shrink-0 pt-0.5 text-[9px] font-bold uppercase tracking-[0.1em] ${
                    running ? "text-[#f5c66c]" : stage.status === "error" ? "text-[#ff9a8f]" : stage.status === "warning" ? "text-[#f5c66c]" : stage.status === "done" ? "text-[#63d8b6]" : "text-white/28"
                  }`}>
                    {STAGE_STATUS_LABELS[stage.status]}
                  </span>
                </div>
                {(stage.detail || running) && (
                  <p className={`mt-0.5 truncate text-[10.5px] leading-relaxed ${stage.status === "error" ? "whitespace-normal text-[#ff9a8f]/80" : "text-white/40"}`}>
                    {stage.detail}
                  </p>
                )}
                {running && stage.progress !== null && stage.progress !== undefined && (
                  <div className="mt-1.5 h-[2px] w-full overflow-hidden rounded-full bg-white/10">
                    <div className="h-full rounded-full bg-[#f5b942]" style={{ width: `${Math.min(100, Math.max(0, stage.progress))}%` }} />
                  </div>
                )}
              </div>
            </motion.li>
          );
        })}
      </ol>
    </div>
  );
}

function Onboarding({
  onStartDemo,
  onOpenSettings,
  hasCredentials,
}: {
  onStartDemo: (variant: DemoVariant) => void;
  onOpenSettings: () => void;
  hasCredentials: boolean;
}) {
  const steps = [
    {
      n: "01",
      title: "Videonu yükle",
      text: "Dikey kısa videonu bırak. Ses, konuşma, kareler ve ekrandaki yazılar ayrı ayrı ölçülür.",
      icon: Film,
    },
    {
      n: "02",
      title: "İzleyici izlesin",
      text: "Saniyelik ilgi tahminine göre tepki verir. Eşiğin altında iki saniye üst üste kalırsa kaydırıp geçer.",
      icon: Eye,
    },
    {
      n: "03",
      title: "Nedenini gör",
      text: "Her sorun için saniye aralığı, ne yanlış olduğu, neden sıktığı ve nasıl düzeleceği; sonda öncelikli 5 adım.",
      icon: Target,
    },
  ];
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: "easeOut" }}
      className="flex flex-col"
    >
      <p className="text-[10px] font-bold uppercase tracking-[0.22em] text-[#f5b942]">İzleyici gözlemi</p>
      <h2 className="mt-2.5 font-display text-[34px] leading-[1.03] text-white sm:text-[38px]">
        İzleyici sıkılınca
        <br />
        <span className="italic text-[#f5b942]">neden</span> sıkıldığını gör.
      </h2>
      <p className="mt-3 max-w-[400px] text-[12.5px] leading-relaxed text-white/55">
        Video yükle; kodla çizilmiş sanal izleyici videonu izlesin. Sıkılırsa kaydırır. Ardından nerede, neden koptuğunu saniye saniye gör.
      </p>

      <div className="mt-6 space-y-3.5">
        {steps.map((step) => (
          <div key={step.n} className="flex items-start gap-3.5">
            <span className="font-display text-[24px] leading-none text-white/26 tabular-nums">{step.n}</span>
            <div className="min-w-0 flex-1 border-b border-white/[0.06] pb-3.5">
              <div className="flex items-center gap-2">
                <step.icon size={13} strokeWidth={2.2} className="text-[#f5b942]" />
                <h3 className="text-[12.5px] font-extrabold text-white">{step.title}</h3>
              </div>
              <p className="mt-1 text-[11.5px] leading-relaxed text-white/48">{step.text}</p>
            </div>
          </div>
        ))}
      </div>

      <div className="mt-6">
        <div className="flex items-center justify-between">
          <p className="text-[10px] font-bold uppercase tracking-[0.18em] text-white/42">Örneklerle dene</p>
          <span className="text-[10px] text-white/32">sahte veri · API çağrısı yok</span>
        </div>
        <div className="mt-3 grid gap-2.5 sm:grid-cols-2">
          <button
            type="button"
            onClick={() => onStartDemo("skip")}
            className="group relative overflow-hidden rounded-2xl border border-[#ff7a6d]/22 bg-gradient-to-br from-[#251417] to-[#121216] p-4 text-left transition hover:border-[#ff7a6d]/45 hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#ff9a8f]"
          >
            <div className="flex items-center justify-between">
              <span className="grid h-8 w-8 place-items-center rounded-full border border-[#ff7a6d]/25 bg-[#ff7a6d]/10 text-[#ff9a8f]">
                <Zap size={14} strokeWidth={2.2} />
              </span>
              <ArrowUpRight size={16} className="text-white/32 transition group-hover:text-white/80" />
            </div>
            <p className="mt-3.5 text-[13px] font-extrabold text-white">İlgi düşüşü</p>
            <p className="mt-1 text-[10.5px] leading-relaxed text-white/48">
              İzleyici 8. saniyede kaydırır. “Yine de izle” ile devam edebilirsin.
            </p>
          </button>
          <button
            type="button"
            onClick={() => onStartDemo("strong")}
            className="group relative overflow-hidden rounded-2xl border border-[#63d8b6]/22 bg-gradient-to-br from-[#0f2523] to-[#121216] p-4 text-left transition hover:border-[#63d8b6]/45 hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#63d8b6]"
          >
            <div className="flex items-center justify-between">
              <span className="grid h-8 w-8 place-items-center rounded-full border border-[#63d8b6]/25 bg-[#63d8b6]/10 text-[#63d8b6]">
                <Heart size={14} strokeWidth={2.2} />
              </span>
              <ArrowUpRight size={16} className="text-white/32 transition group-hover:text-white/80" />
            </div>
            <p className="mt-3.5 text-[13px] font-extrabold text-white">Güçlü video</p>
            <p className="mt-1 text-[10.5px] leading-relaxed text-white/48">
              İzleyici sonuna kadar izler ve beğenir. Beğeni akışını gör.
            </p>
          </button>
        </div>
      </div>

      <div className="mt-5 rounded-2xl border border-white/[0.08] bg-white/[0.025] p-4">
        <div className="flex items-start gap-3">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-xl border border-white/10 bg-white/[0.04] text-[#f5b942]">
            <KeyRound size={14} strokeWidth={2.1} />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-[12px] font-extrabold text-white">
              {hasCredentials ? "Yapay zeka anahtarın hazır" : "Yapay zeka anahtarın sende kalır"}
            </p>
            <p className="mt-1 text-[11px] leading-relaxed text-white/46">
              OpenAI, Anthropic veya Google anahtarını sen eklersin. Anahtar yalnızca bu tarayıcı sekmesinde tutulur; sunucuda saklanmaz, loglanmaz.
              Anahtar olmadan da ölçüm raporu çıkar; yorum adımı atlanır.
            </p>
            <button
              type="button"
              onClick={onOpenSettings}
              className="mt-3 inline-flex items-center gap-1.5 rounded-full border border-white/12 bg-white/[0.05] px-3.5 py-1.5 text-[11px] font-bold text-white transition hover:bg-white/10"
            >
              {hasCredentials ? "Anahtarları düzenle" : "Anahtar ekle"}
              <ArrowRight size={12} strokeWidth={2.4} />
            </button>
          </div>
        </div>
      </div>

      <div className="mt-5 flex flex-wrap gap-1.5">
        {FEATURE_PILLS.map((pill) => (
          <span key={pill.label} className="inline-flex items-center gap-1.5 rounded-full border border-white/[0.07] bg-white/[0.025] px-2.5 py-1.5 text-[10px] text-white/45">
            <pill.icon size={11} strokeWidth={2} className="text-white/34" />
            {pill.label}
          </span>
        ))}
      </div>
      <p className="mt-4 text-[10px] leading-relaxed text-white/30">
        Ölçülemeyen bir şey raporlanmaz; o alanlar “tespit edilemedi” olarak görünür. İlgi puanı gerçek izleyici verisi değil, tahmindir.
      </p>
    </motion.div>
  );
}

function ErrorPanel({
  error,
  file,
  onRetryUpload,
  onChooseAnother,
}: {
  error: ApiError | null;
  file: File | null;
  onRetryUpload: () => void;
  onChooseAnother: () => void;
}) {
  return (
    <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="flex flex-col">
      <div className="grid h-12 w-12 place-items-center rounded-2xl border border-[#ff7a6d]/25 bg-[#ff7a6d]/10 text-[#ff9a8f]">
        <CircleAlert size={22} strokeWidth={1.9} />
      </div>
      <p className="mt-5 text-[10px] font-bold uppercase tracking-[0.2em] text-[#ff9a8f]">Analiz tamamlanamadı</p>
      <h2 className="mt-2 font-display text-[31px] leading-[1.04] text-white">
        {error?.title ?? "Beklenmeyen bir sorun oluştu"}
      </h2>
      <p className="mt-3 text-[12.5px] leading-relaxed text-white/60">
        {error?.message ?? "Video işlenirken bir hata oluştu. Lütfen tekrar dene."}
      </p>
      {error?.hint && (
        <div className="mt-4 flex items-start gap-2.5 rounded-2xl border border-[#f5b942]/18 bg-[#f5b942]/[0.055] px-3.5 py-3 text-[11.5px] leading-relaxed text-[#f2d495]">
          <Lightbulb size={15} strokeWidth={2} className="mt-0.5 shrink-0" />
          <span>{error.hint}</span>
        </div>
      )}
      {file && (
        <div className="mt-4 flex items-center gap-2.5 rounded-xl border border-white/[0.07] bg-white/[0.025] px-3 py-2.5 text-[11px] text-white/48">
          <Film size={13} strokeWidth={2} className="shrink-0 text-white/35" />
          <span className="truncate">{file.name}</span>
          <span className="ml-auto shrink-0 tabular-nums text-white/30">{formatFileSize(file.size)}</span>
        </div>
      )}
      <div className="mt-5 flex flex-wrap gap-2.5">
        {file && (
          <button
            type="button"
            onClick={onRetryUpload}
            className="inline-flex items-center gap-2 rounded-full bg-[#f5b942] px-4.5 py-2.5 text-[12px] font-extrabold text-[#1b140c] transition hover:bg-[#ffcb68] active:scale-[0.98]"
            style={{ paddingInline: "18px" }}
          >
            <RefreshCw size={14} strokeWidth={2.4} />
            Tekrar dene
          </button>
        )}
        <button
          type="button"
          onClick={onChooseAnother}
          className="inline-flex items-center gap-2 rounded-full border border-white/12 bg-white/[0.04] px-4.5 py-2.5 text-[12px] font-bold text-white transition hover:bg-white/10"
          style={{ paddingInline: "18px" }}
        >
          Başka video seç
          <ArrowUpRight size={14} strokeWidth={2.4} />
        </button>
      </div>
      {error?.code && (
        <p className="mt-5 text-[10px] text-white/28">
          Hata kodu: <span className="font-mono text-white/40">{error.code}</span>
        </p>
      )}
    </motion.div>
  );
}

function MetricGroup({
  title,
  icon: Icon,
  rows,
  note,
}: {
  title: string;
  icon: typeof AudioLines;
  rows: Array<{ label: string; value: string }>;
  note?: string | null;
}) {
  return (
    <div className="rounded-2xl border border-white/[0.07] bg-white/[0.022] p-3.5">
      <div className="flex items-center gap-2">
        <Icon size={13} strokeWidth={2.1} className="text-[#f5b942]" />
        <h4 className="text-[11px] font-extrabold uppercase tracking-[0.12em] text-white/72">{title}</h4>
      </div>
      <dl className="mt-2.5 space-y-1.5">
        {rows.map((row) => (
          <div key={row.label} className="flex items-start justify-between gap-3 text-[11px] leading-relaxed">
            <dt className="shrink-0 text-white/40">{row.label}</dt>
            <dd className="text-right font-semibold text-white/74">{row.value}</dd>
          </div>
        ))}
      </dl>
      {note && <p className="mt-2.5 border-t border-white/[0.06] pt-2 text-[10px] leading-relaxed text-white/34">{note}</p>}
    </div>
  );
}

function MeasurementDetails({ result }: { result: AnalysisResult }) {
  const { audio, subtitles, visual, scenes, hook, content, transcript, ocr, video } = result;
  const verdictLabels = { balanced: "dengeli", too_loud: "fazla yüksek", too_quiet: "fazla kısık", unknown: "belirsiz" } as const;
  const musicValue =
    audio.music_balance.status === "estimated"
      ? `${unavailable(audio.music_balance.music_ratio_db, "dB")} · ${verdictLabels[audio.music_balance.verdict]}`
      : audio.music_balance.status === "not_detected"
        ? "belirgin müzik yatağı tespit edilemedi"
        : "tespit edilemedi";

  const audioRows = [
    { label: "Entegre ses", value: unavailable(audio.integrated_lufs, "LUFS") },
    { label: "Tepe seviyesi", value: unavailable(audio.true_peak_db, "dBTP") },
    { label: "Konuşma hızı", value: unavailable(audio.speech_rate_wpm, "kelime/dk", 0) },
    { label: "Duraksama dahil hız", value: unavailable(audio.pace_including_pauses_wpm, "kelime/dk", 0) },
    { label: "En uzun sessizlik", value: unavailable(audio.longest_silence_seconds, "sn") },
    { label: "Dolgu sözcükleri", value: audio.status === "ok" ? `${audio.filler_count} adet${audio.fillers.length ? ` (${audio.fillers.map((f) => `${f.word} ×${f.count}`).join(", ")})` : ""}` : "tespit edilemedi" },
    { label: "Müzik dengesi (tahmini)", value: musicValue },
  ];
  const subtitleRows = [
    { label: "OCR satırı / altyazı", value: subtitles.status === "ok" ? `${subtitles.line_count} / ${subtitles.caption_count}` : "tespit edilemedi" },
    { label: "Ortalama okuma hızı", value: unavailable(subtitles.avg_cps, "karakter/sn") },
    { label: "En yüksek okuma hızı", value: unavailable(subtitles.max_cps, "karakter/sn") },
    { label: "En uzun satır", value: unavailable(subtitles.max_chars, "karakter", 0) },
    { label: "Ortalama ekran süresi", value: unavailable(subtitles.avg_duration, "sn") },
    {
      label: "Gecikme (ort. / medyan)",
      value: subtitles.latency.status === "ok" ? `${unavailable(subtitles.latency.mean_ms, "ms", 0)} / ${unavailable(subtitles.latency.median_ms, "ms", 0)}` : "tespit edilemedi",
    },
    { label: "Gecikme çözünürlüğü", value: `${subtitles.latency.resolution_ms} ms · ${subtitles.latency.matched_words}/${subtitles.latency.total_words} kelime eşleşti` },
    { label: "Yazım denetimi", value: subtitles.spelling.status === "checked" ? `${subtitles.spelling.issues.length} bulgu` : "tespit edilemedi" },
    {
      label: "Okunabilirlik bayrakları",
      value: `hızlı ${subtitles.flagged.too_fast} · taşma ${subtitles.flagged.edge_overflow + subtitles.flagged.under_ui} · uzun ${subtitles.flagged.too_long} · kısa ${subtitles.flagged.too_short}`,
    },
  ];
  const sceneRows = [
    { label: "Sahne kesmesi", value: scenes.status === "ok" ? `${scenes.cut_count} adet · ${unavailable(scenes.cuts_per_second, "/sn", 2)}` : "tespit edilemedi" },
    { label: "Ortalama sahne süresi", value: unavailable(scenes.avg_scene_duration, "sn") },
    { label: "En uzun sahne", value: unavailable(scenes.longest_scene_seconds, "sn") },
    { label: "En uzun durgun görüntü", value: unavailable(scenes.longest_static_seconds, "sn") },
  ];
  const hookRows = [
    { label: "Kanca puanı", value: hook.status === "ok" ? `${hook.score}/100` : "tespit edilemedi" },
    { label: "İlk konuşma", value: unavailable(hook.speech_onset, "sn", 2) },
    { label: "İlk 3 saniyedeki kelime", value: unavailable(hook.word_count, "", 0) },
    { label: "Soru / sayı kancası", value: hook.status === "ok" ? `${hook.has_question ? "soru var" : "soru yok"} · ${hook.has_number ? "sayı var" : "sayı yok"}` : "tespit edilemedi" },
    { label: "İlk 3 saniyede kesme", value: unavailable(hook.cuts_in_first_3s, "adet", 0) },
    { label: "İlk 3 saniyede ekran yazısı", value: `${hook.text_overlays.length} metin` },
  ];
  const contentRows = [
    { label: "Kelime sayısı", value: unavailable(content.word_count, "", 0) },
    { label: "Tekrar eden ifade", value: content.status !== "ok" ? "tespit edilemedi" : content.repeated_phrases.length ? content.repeated_phrases.map((p) => `“${p.phrase}” ×${p.count}`).join(", ") : "tespit edilmedi" },
    { label: "Kapanış çağrısı", value: content.ending.status === "ok" ? (content.ending.cta_detected ? `var (${content.ending.cta_phrases.map((p) => `“${p}”`).join(", ")})` : "tespit edilmedi") : "tespit edilemedi" },
    { label: "Son bölüm ilgi ortalaması", value: unavailable(content.ending.mean_interest, "/100", 0) },
  ];
  const formatRows = [
    { label: "Çözünürlük", value: `${video.width}×${video.height}${video.fps ? ` · ${formatNumber(video.fps, 0)} fps` : ""}` },
    { label: "Süre", value: `${formatNumber(video.duration, 1)} sn` },
    { label: "Dikey mi?", value: video.is_vertical ? "evet (9:16'ya yakın)" : "hayır" },
    { label: "Ses parçası", value: video.has_audio ? `var (${video.audio_codec ?? "bilinmiyor"})` : "yok" },
    { label: "Dosya boyutu", value: formatFileSize(video.size_bytes) },
  ];

  return (
    <details className="group rounded-[24px] border border-white/[0.08] bg-white/[0.02]">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#f5b942]/60 rounded-[24px]">
        <span>
          <span className="block text-[12px] font-extrabold text-white/85">Ölçüm ayrıntıları ve ham veriler</span>
          <span className="mt-0.5 block text-[10.5px] text-white/38">Hangi değer ölçüldü, hangi alan tespit edilemedi?</span>
        </span>
        <ChevronDown size={16} className="shrink-0 text-white/38 transition group-open:rotate-180" />
      </summary>
      <div className="space-y-3 border-t border-white/[0.06] p-3.5 sm:p-4">
        <MetricGroup title="Video biçimi" icon={Film} rows={formatRows} note={transcript.status === "ok" ? `Whisper dili: ${transcript.language ?? "bilinmiyor"} (güven ${transcript.language_probability !== null ? formatNumber(transcript.language_probability, 2) : "—"})` : transcript.detail} />
        <MetricGroup title="Ses ve konuşma" icon={AudioLines} rows={audioRows} note={audio.detail ?? audio.music_balance.detail} />
        <MetricGroup title="Altyazı ve okunabilirlik" icon={Captions} rows={subtitleRows} note={subtitles.detail ?? subtitles.latency.detail} />
        <MetricGroup title="Görüntü netliği, ışık, kadraj" icon={Eye} rows={[
          { label: "Ortalama parlaklık", value: unavailable(visual.brightness_avg, "/255", 0) },
          { label: "Ortalama netlik (Laplacian)", value: unavailable(visual.sharpness_avg, "", 0) },
          { label: "Bulanık saniyeler", value: visual.status === "ok" ? (visual.blurry_seconds.length ? visual.blurry_seconds.map((s) => `${s}. sn`).join(", ") : "tespit edilmedi") : "tespit edilemedi" },
          { label: "Karanlık / aşırı parlak", value: visual.status === "ok" ? (visual.dark_seconds.length || visual.overexposed_seconds.length ? `${visual.dark_seconds.length} / ${visual.overexposed_seconds.length} saniye` : "tespit edilmedi") : "tespit edilemedi" },
          { label: "Güvensiz kadraj", value: visual.status === "ok" ? (visual.framing_unsafe_seconds.length ? visual.framing_unsafe_seconds.map((s) => `${s}. sn`).join(", ") : "tespit edilmedi") : "tespit edilemedi" },
        ]} note={visual.detail ?? `Eşikler: netlik < ${visual.blur_threshold} · karanlık < ${visual.dark_threshold} · aşırı parlak > ${visual.overexposed_threshold}. Kadraj, yüz veya dikkat merkezinin güvenli alanda olup olmadığına bakar.`} />
        <MetricGroup title="Sahne ve tempo" icon={Timer} rows={sceneRows} note={scenes.detail} />
        <MetricGroup title="İlk 3 saniye: kanca" icon={Zap} rows={hookRows} note={hook.detail} />
        <MetricGroup title="Tekrar, son ve çağrı" icon={Target} rows={contentRows} note={content.detail ?? content.ending.detail} />
        {(subtitles.latency.samples.length > 0 || subtitles.spelling.issues.length > 0) && (
          <div className="rounded-2xl border border-white/[0.07] bg-white/[0.022] p-3.5">
            <h4 className="text-[11px] font-extrabold uppercase tracking-[0.12em] text-white/72">Kelime bazlı altyazı gecikmesi</h4>
            <p className="mt-1 text-[10px] leading-relaxed text-white/36">
              Pozitif değer altyazının kelimeden sonra göründüğünü, negatif değer önce göründüğünü gösterir. Çözünürlük {subtitles.latency.resolution_ms} ms.
            </p>
            {subtitles.latency.samples.length > 0 ? (
              <div className="mt-2.5 max-h-44 overflow-y-auto pr-1">
                <table className="w-full text-left text-[10.5px]">
                  <thead className="text-white/32">
                    <tr>
                      <th className="pb-1.5 font-semibold">Kelime</th>
                      <th className="pb-1.5 font-semibold">Söylenme</th>
                      <th className="pb-1.5 text-right font-semibold">Görünme</th>
                      <th className="pb-1.5 text-right font-semibold">Gecikme</th>
                    </tr>
                  </thead>
                  <tbody className="text-white/62">
                    {subtitles.latency.samples.slice(0, 40).map((sample, index) => (
                      <tr key={`${sample.word}-${sample.spoken_at}-${index}`} className="border-t border-white/[0.045]">
                        <td className="py-1.5 pr-2 font-semibold text-white/80">{sample.word}</td>
                        <td className="py-1.5 tabular-nums">{formatNumber(sample.spoken_at, 2)} sn</td>
                        <td className="py-1.5 text-right tabular-nums">{formatNumber(sample.shown_at, 2)} sn</td>
                        <td className="py-1.5 text-right font-bold tabular-nums" style={{ color: sample.lag_ms > 250 ? "#ff9a8f" : sample.lag_ms < -350 ? "#f5c66c" : "#63d8b6" }}>
                          {sample.lag_ms > 0 ? "+" : ""}{sample.lag_ms} ms
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="mt-2 text-[11px] text-white/40">Gecikme için eşleşen kelime bulunamadı.</p>
            )}
            {subtitles.spelling.issues.length > 0 && (
              <div className="mt-3 border-t border-white/[0.06] pt-2.5">
                <h5 className="text-[10px] font-bold uppercase tracking-[0.12em] text-white/45">Yazım bulguları</h5>
                <ul className="mt-1.5 space-y-1 text-[11px] text-white/62">
                  {subtitles.spelling.issues.map((issue, index) => (
                    <li key={`${issue.line_id}-${index}`}>
                      <span className="text-[#ff9a8f] line-through">{issue.wrong}</span>
                      <span className="mx-1.5 text-white/30">→</span>
                      <span className="font-semibold text-[#63d8b6]">{issue.suggestion}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
        {ocr.status === "ok" && ocr.lines.length > 0 && (
          <div className="rounded-2xl border border-white/[0.07] bg-white/[0.022] p-3.5">
            <h4 className="text-[11px] font-extrabold uppercase tracking-[0.12em] text-white/72">Ekranda okunan metinler</h4>
            <div className="mt-2 max-h-52 space-y-1.5 overflow-y-auto pr-1">
              {ocr.lines.map((line) => (
                <div key={line.id} className="flex items-start justify-between gap-3 border-t border-white/[0.045] pt-1.5 first:border-t-0 first:pt-0">
                  <div className="min-w-0">
                    <p className="text-[11px] font-semibold leading-snug text-white/76">{line.text}</p>
                    <p className="mt-0.5 text-[9.5px] text-white/34 tabular-nums">
                      {formatTimecode(line.start)}–{formatTimecode(line.end)} · {line.chars} karakter · {formatNumber(line.cps, 1)} kr/sn · güven {line.confidence !== null ? formatNumber(line.confidence, 2) : "—"}
                    </p>
                  </div>
                  <div className="flex shrink-0 flex-wrap justify-end gap-1">
                    {line.flags.map((flag) => (
                      <span key={flag} className="rounded-md border border-[#ff9a8f]/25 bg-[#ff9a8f]/[0.07] px-1.5 py-0.5 text-[9px] font-semibold text-[#ffb4aa]">
                        {OCR_FLAG_LABELS[flag] ?? flag}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
            <p className="mt-2.5 border-t border-white/[0.06] pt-2 text-[10px] leading-relaxed text-white/34">
              {ocr.frames_analyzed} kare, {formatNumber(ocr.sample_fps, 1)} fps ile PaddleOCR üzerinden okundu. Konuşma metni yerel faster-whisper ile yazıya döküldü.
            </p>
          </div>
        )}
        {transcript.status === "ok" && transcript.text && (
          <div className="rounded-2xl border border-white/[0.07] bg-white/[0.022] p-3.5">
            <h4 className="text-[11px] font-extrabold uppercase tracking-[0.12em] text-white/72">Konuşma dökümü</h4>
            <p className="mt-2 max-h-36 overflow-y-auto pr-1 text-[11px] leading-relaxed text-white/56">{transcript.text}</p>
          </div>
        )}
      </div>
    </details>
  );
}

function IssueCard({
  issue,
  selected,
  onSelect,
  cardRef,
}: {
  issue: Issue;
  selected: boolean;
  onSelect: (issue: Issue) => void;
  cardRef?: (node: HTMLElement | null) => void;
}) {
  const color = CATEGORY_COLORS[issue.category];
  return (
    <article
      ref={cardRef}
      id={`issue-${issue.id}`}
      className={`overflow-hidden rounded-[20px] border transition-colors ${
        selected ? "border-white/16 bg-white/[0.055]" : "border-white/[0.07] bg-white/[0.022] hover:border-white/12 hover:bg-white/[0.035]"
      }`}
      style={selected ? { borderColor: `${color}55`, boxShadow: `inset 3px 0 0 ${color}` } : undefined}
    >
      <button
        type="button"
        aria-expanded={selected}
        onClick={() => onSelect(issue)}
        className="flex w-full items-start gap-3 px-3.5 py-3.5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#f5b942]/60"
      >
        <span
          className="mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-full border text-[10px] font-extrabold"
          style={{ borderColor: `${color}55`, background: `${color}18`, color }}
        >
          {issue.severity === "critical" || issue.severity === "high" ? "!" : "·"}
        </span>
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[9.5px] font-bold uppercase tracking-[0.09em]">
            <span style={{ color }}>{SEVERITY_LABELS[issue.severity]}</span>
            <span className="text-white/20">·</span>
            <span className="text-white/42">{CATEGORY_LABELS[issue.category]}</span>
            <span className="text-white/20">·</span>
            <span className="text-white/50 tabular-nums">
              {formatTimecode(issue.start)}–{formatTimecode(issue.end)}
            </span>
            <span className="text-white/20">·</span>
            <span className="text-white/32">{issue.source === "ai" ? "AI yorumu" : "ölçüm"}</span>
          </span>
          <span className="mt-1.5 block text-[13px] font-extrabold leading-snug text-white">
            {issue.title}
          </span>
          {!selected && (
            <span className="mt-1 line-clamp-2 block text-[11px] leading-relaxed text-white/44">{issue.what}</span>
          )}
        </span>
        <ChevronDown
          size={15}
          strokeWidth={2.2}
          className={`mt-1 shrink-0 text-white/32 transition-transform ${selected ? "rotate-180" : ""}`}
        />
      </button>
      {selected && (
        <div className="border-t border-white/[0.06] px-3.5 pb-4 pt-3.5">
          <div className="space-y-3">
            <div>
              <p className="text-[9.5px] font-extrabold uppercase tracking-[0.14em] text-white/36">Ne yanlış?</p>
              <p className="mt-1 text-[11.5px] leading-relaxed text-white/72">{issue.what}</p>
            </div>
            <div>
              <p className="text-[9.5px] font-extrabold uppercase tracking-[0.14em] text-white/36">Neden sıkıyor?</p>
              <p className="mt-1 text-[11.5px] leading-relaxed text-white/72">{issue.why}</p>
            </div>
            <div className="rounded-2xl border border-[#63d8b6]/16 bg-[#63d8b6]/[0.055] p-3">
              <p className="flex items-center gap-1.5 text-[9.5px] font-extrabold uppercase tracking-[0.14em] text-[#7be2c5]">
                <Wrench size={11} strokeWidth={2.4} />
                Nasıl düzelir?
              </p>
              <p className="mt-1.5 text-[11.5px] leading-relaxed text-white/82">{issue.how_to_fix}</p>
            </div>
            <div className="flex items-start justify-between gap-3 border-t border-white/[0.06] pt-2.5">
              <p className="text-[10px] leading-relaxed text-white/36">
                <span className="font-semibold text-white/48">Kanıt:</span> {issue.evidence}
              </p>
              <span className="inline-flex shrink-0 items-center gap-1 text-[9.5px] font-bold uppercase tracking-[0.08em] text-white/32">
                <Play size={10} fill="currentColor" strokeWidth={0} />
                {formatTimecode(issue.start)}
              </span>
            </div>
          </div>
        </div>
      )}
    </article>
  );
}

function AiSection({
  result,
  hasCredentials,
  aiRetrying,
  aiRequestError,
  onRequestAi,
  onOpenSettings,
}: {
  result: AnalysisResult;
  hasCredentials: boolean;
  aiRetrying: boolean;
  aiRequestError: ApiError | null;
  onRequestAi: () => void;
  onOpenSettings: () => void;
}) {
  const ai = result.ai;
  const canRetry = !result.demo;

  if (ai.status === "ok") {
    return (
      <div className="ai-card relative overflow-hidden rounded-[24px] border border-[#ff9a5c]/20 bg-gradient-to-br from-[#241a15]/90 via-[#15131a]/92 to-[#101216]/90 p-4">
        <div className="pointer-events-none absolute -right-16 -top-20 h-44 w-44 rounded-full bg-[#ff9a5c]/12 blur-3xl" aria-hidden />
        <div className="relative flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="grid h-7 w-7 place-items-center rounded-full border border-[#ff9a5c]/28 bg-[#ff9a5c]/12 text-[#ffb37d]">
              <Sparkles size={13} strokeWidth={2.2} />
            </span>
            <h3 className="text-[11px] font-extrabold uppercase tracking-[0.16em] text-[#ffc08f]">Yapay zeka yorumu</h3>
          </div>
          <span className="rounded-full border border-white/10 bg-black/25 px-2.5 py-1 text-[9.5px] font-semibold text-white/48">
            {result.demo
              ? "örnek veri"
              : `${PROVIDER_LABELS[ai.provider ?? ""] ?? ai.provider ?? "AI"} · ${ai.model ?? "—"}`}
          </span>
        </div>
        <p className="relative mt-3.5 text-[12.5px] leading-[1.72] text-white/82">{ai.summary}</p>

        {ai.strengths.length > 0 && (
          <div className="relative mt-4">
            <p className="text-[9.5px] font-extrabold uppercase tracking-[0.14em] text-[#7be2c5]">İşleyen şeyler</p>
            <ul className="mt-2 space-y-1.5">
              {ai.strengths.map((item, index) => (
                <li key={index} className="flex items-start gap-2 text-[11.5px] leading-relaxed text-white/70">
                  <Check size={13} strokeWidth={2.6} className="mt-0.5 shrink-0 text-[#63d8b6]" />
                  {item}
                </li>
              ))}
            </ul>
          </div>
        )}

        {ai.caveats.length > 0 && (
          <div className="relative mt-3.5 rounded-xl border border-white/[0.06] bg-black/18 px-3 py-2.5">
            <ul className="space-y-1">
              {ai.caveats.map((item, index) => (
                <li key={index} className="flex items-start gap-2 text-[10.5px] leading-relaxed text-white/44">
                  <Info size={11} strokeWidth={2.2} className="mt-0.5 shrink-0 text-white/32" />
                  {item}
                </li>
              ))}
            </ul>
          </div>
        )}

        {ai.fallback_note && (
          <p className="relative mt-2.5 text-[10px] leading-relaxed text-[#f5c66c]/80">{ai.fallback_note}</p>
        )}

        <div className="relative mt-3.5 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.07] pt-3 text-[9.5px] text-white/34">
          <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-1">
            <span>Girdi: {ai.input_mode ?? "—"}</span>
            {ai.latency_ms !== null && (
              <>
                <span className="text-white/16">·</span>
                <span>{formatNumber(ai.latency_ms / 1000, 1)} sn</span>
              </>
            )}
            <span className="text-white/16">·</span>
            <span>Ölçümler kodla yapıldı; AI yalnızca yorumladı.</span>
          </span>
          {canRetry && ai.detail && <span className="text-white/26">{ai.detail}</span>}
        </div>
      </div>
    );
  }

  const isError = ai.status === "error";
  return (
    <div className={`rounded-[24px] border p-4 ${isError ? "border-[#ff7a6d]/22 bg-[#ff7a6d]/[0.045]" : "border-white/[0.08] bg-white/[0.025]"}`}>
      <div className="flex items-start gap-3">
        <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-xl border ${isError ? "border-[#ff7a6d]/25 bg-[#ff7a6d]/10 text-[#ff9a8f]" : "border-white/10 bg-white/[0.04] text-[#f5b942]"}`}>
          {isError ? <AlertTriangle size={15} strokeWidth={2.1} /> : <Sparkles size={14} strokeWidth={2.1} />}
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="text-[12px] font-extrabold text-white">
            {isError ? "Yapay zeka yorumu oluşturulamadı" : "Yapay zeka yorumu eklenmedi"}
          </h3>
          <p className="mt-1 text-[11px] leading-relaxed text-white/50">
            {isError
              ? ai.detail ?? "Sağlayıcı isteği başarısız oldu."
              : result.demo
                ? "Örnek senaryoda API çağrısı yapılmaz."
                : hasCredentials
                  ? "Bu analizde yorum adımı atlandı. Ölçümler hazır; yorumu şimdi oluşturabilirsin."
                  : "Ölçümler tamamlandı. AI yorumu için OpenAI, Anthropic veya Google anahtarını eklemen yeterli. Anahtar sunucuda saklanmaz."}
          </p>
          {aiRequestError && (
            <div className="mt-2.5 rounded-xl border border-[#ff7a6d]/22 bg-[#ff7a6d]/[0.07] px-3 py-2 text-[10.5px] leading-relaxed text-[#ffb4aa]">
              <span className="font-bold">{aiRequestError.title}:</span> {aiRequestError.message}
              {aiRequestError.hint ? ` ${aiRequestError.hint}` : ""}
            </div>
          )}
          {canRetry && !result.demo && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={aiRetrying}
                onClick={hasCredentials ? onRequestAi : onOpenSettings}
                className="inline-flex items-center gap-2 rounded-full bg-[#f5b942] px-4 py-2 text-[11.5px] font-extrabold text-[#1b140c] transition hover:bg-[#ffcb68] active:scale-[0.98] disabled:cursor-wait disabled:opacity-60"
              >
                {aiRetrying ? (
                  <>
                    <LoaderCircle size={13} className="animate-spin" /> Yorum hazırlanıyor…
                  </>
                ) : (
                  <>
                    {hasCredentials ? (isError ? <RefreshCw size={13} strokeWidth={2.4} /> : <Sparkles size={13} strokeWidth={2.2} />) : <KeyRound size={13} strokeWidth={2.3} />}
                    {hasCredentials ? (isError ? "Tekrar dene" : "AI yorumunu oluştur") : "Anahtar ekle"}
                  </>
                )}
              </button>
              {hasCredentials && (
                <button
                  type="button"
                  disabled={aiRetrying}
                  onClick={onOpenSettings}
                  className="text-[10.5px] font-semibold text-white/42 underline decoration-white/15 underline-offset-4 transition hover:text-white/75 disabled:opacity-50"
                >
                  Sağlayıcıyı değiştir
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function ReportPanel({
  screen,
  result,
  stages,
  progress,
  error,
  file,
  selectedIssueId,
  onSelectIssue,
  onRetryUpload,
  onChooseAnother,
  onStartDemo,
  onOpenSettings,
  hasCredentials,
  aiRetrying,
  aiRequestError,
  onRequestAi,
  demoVariant,
  onSwitchDemo,
  threshold,
  skipSecond,
  retention,
}: ReportPanelProps) {
  const [category, setCategory] = useState<IssueCategory | "all">("all");
  const cardRefs = useRef<Record<string, HTMLElement | null>>({});
  const reduce = useReducedMotion() ?? false;

  useEffect(() => {
    setCategory("all");
  }, [result?.id, demoVariant, result?.ai.status]);

  useEffect(() => {
    if (!selectedIssueId) return;
    const node = cardRefs.current[selectedIssueId];
    if (node && typeof node.scrollIntoView === "function") {
      node.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "nearest" });
    }
  }, [selectedIssueId, category, reduce]);

  const sortedIssues = useMemo(() => {
    if (!result) return [];
    return [...result.issues].sort(
      (a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity] || a.start - b.start,
    );
  }, [result]);

  const counts = useMemo(() => {
    const map: Record<string, number> = { all: sortedIssues.length };
    for (const issue of sortedIssues) map[issue.category] = (map[issue.category] ?? 0) + 1;
    return map;
  }, [sortedIssues]);

  const visibleIssues = category === "all" ? sortedIssues : sortedIssues.filter((issue) => issue.category === category);
  const presentCategories = (Object.keys(counts) as Array<IssueCategory | "all">).filter(
    (key): key is IssueCategory | "all" => key === "all" || (counts[key] ?? 0) > 0,
  );

  return (
    <aside
      aria-label="Analiz raporu"
      className="report-panel relative rounded-[30px] border border-white/[0.08] bg-[#0f1014]/76 p-4 backdrop-blur-xl sm:p-5 xl:max-h-[712px] xl:overflow-y-auto"
    >
      {screen === "idle" && (
        <Onboarding onStartDemo={onStartDemo} onOpenSettings={onOpenSettings} hasCredentials={hasCredentials} />
      )}

      {(screen === "uploading" || screen === "analyzing") && (
        <StageList stages={stages} progress={progress} />
      )}

      {screen === "error" && (
        <ErrorPanel error={error} file={file} onRetryUpload={onRetryUpload} onChooseAnother={onChooseAnother} />
      )}

      {screen === "ready" && result && (
        <motion.div
          key={`${result.id}-${demoVariant}`}
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, ease: "easeOut" }}
          className="space-y-5"
        >
          {/* Rapor başlığı ve puan */}
          <div>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex items-start gap-3.5">
                <ScoreRing value={result.score.value} />
                <div className="min-w-0 pt-1">
                  <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-[#f5b942]">
                    {result.demo ? "Örnek rapor" : "Video teşhisi"}
                  </p>
                  <h2 className="mt-1.5 font-display text-[30px] leading-[1.02] text-white">
                    {result.score.label}
                  </h2>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[10px] font-semibold text-white/46">
                    <span className="rounded-full border border-white/[0.08] bg-white/[0.03] px-2 py-1 tabular-nums">
                      {formatTimecode(result.duration)}
                    </span>
                    <span className="rounded-full border border-white/[0.08] bg-white/[0.03] px-2 py-1 tabular-nums">
                      {result.video.width}×{result.video.height}
                    </span>
                    <span className={`rounded-full border px-2 py-1 tabular-nums ${
                      skipSecond === null
                        ? "border-[#63d8b6]/22 bg-[#63d8b6]/[0.07] text-[#83e4c8]"
                        : "border-[#ff7a6d]/22 bg-[#ff7a6d]/[0.07] text-[#ffab9f]"
                    }`}>
                      {skipSecond === null ? "tahmini izlenme %100" : `tahmini izlenme %${retention} · ${skipSecond}. sn'de kaydırır`}
                    </span>
                  </div>
                </div>
              </div>
            </div>

            <p className="mt-3 text-[11px] leading-relaxed text-white/45">
              {result.score.method} Genel puan ölçümlerden hesaplanır; yapay zeka yalnızca yorumlar. İlgi ve izlenme oranı tahminidir, gerçek izleyici verisi değildir.
            </p>

            <div className="mt-4 grid gap-x-5 gap-y-3 sm:grid-cols-2">
              {result.score.subscores.map((sub) => (
                <SubScoreBar key={sub.key} sub={sub} />
              ))}
            </div>

            {result.demo && (
              <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#f5b942]/16 bg-[#f5b942]/[0.045] px-3 py-2.5">
                <span className="text-[10.5px] font-semibold text-[#f2d495]">
                  Örnek senaryo · API çağrısı yapılmaz, gerçek ölçüm değildir
                </span>
                <div className="flex rounded-full border border-white/[0.08] bg-black/25 p-0.5">
                  <button
                    type="button"
                    onClick={() => onSwitchDemo("skip")}
                    aria-pressed={demoVariant === "skip"}
                    className={`rounded-full px-2.5 py-1 text-[10px] font-bold transition ${demoVariant === "skip" ? "bg-[#ff9a8f] text-[#1c1113]" : "text-white/50 hover:text-white/85"}`}
                  >
                    İlgi düşüşü
                  </button>
                  <button
                    type="button"
                    onClick={() => onSwitchDemo("strong")}
                    aria-pressed={demoVariant === "strong"}
                    className={`rounded-full px-2.5 py-1 text-[10px] font-bold transition ${demoVariant === "strong" ? "bg-[#63d8b6] text-[#0f1d19]" : "text-white/50 hover:text-white/85"}`}
                  >
                    Güçlü video
                  </button>
                </div>
              </div>
            )}
            {!result.video.is_vertical && (
              <div className="mt-3 flex items-start gap-2 rounded-xl border border-[#f5b942]/18 bg-[#f5b942]/[0.05] px-3 py-2.5 text-[10.5px] leading-relaxed text-[#f2d495]">
                <AlertTriangle size={13} strokeWidth={2.2} className="mt-0.5 shrink-0" />
                Video dikey (9:16) değil. Güvenli alan ve arayüz ölçümleri dikey kısa video düzenine göre yorumlanır.
              </div>
            )}
          </div>

          {/* Yapay zeka yorumu */}
          <AiSection
            result={result}
            hasCredentials={hasCredentials}
            aiRetrying={aiRetrying}
            aiRequestError={aiRequestError}
            onRequestAi={onRequestAi}
            onOpenSettings={onOpenSettings}
          />

          {/* Öncelikli düzeltmeler */}
          {result.priority_fixes.length > 0 && (
            <div>
              <div className="flex items-end justify-between gap-3">
                <div>
                  <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-[#f5b942]">Önce bunları düzelt</p>
                  <h3 className="mt-1 font-display text-[25px] leading-none text-white">Öncelikli 5 adım</h3>
                </div>
                <span className="pb-0.5 text-[9.5px] font-semibold uppercase tracking-[0.1em] text-white/30">
                  {result.priority_fixes[0]?.source === "ai" ? "AI önceliklendirmesi" : "ölçüm ağırlığına göre"}
                </span>
              </div>
              <ol className="mt-3 space-y-2">
                {result.priority_fixes.slice(0, 5).map((fix) => {
                  const targetIssue = fix.issue_ids
                    .map((id) => result.issues.find((issue) => issue.id === id))
                    .find(Boolean);
                  return (
                    <li key={fix.rank}>
                      <button
                        type="button"
                        disabled={!targetIssue}
                        onClick={() => targetIssue && onSelectIssue(targetIssue)}
                        className="group flex w-full items-start gap-3 rounded-2xl border border-white/[0.07] bg-white/[0.025] px-3.5 py-3 text-left transition hover:border-white/14 hover:bg-white/[0.045] disabled:cursor-default disabled:hover:border-white/[0.07] disabled:hover:bg-white/[0.025]"
                      >
                        <span className="font-display text-[26px] leading-none text-[#f5b942] tabular-nums">
                          {fix.rank}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                            <span className="text-[12px] font-extrabold leading-snug text-white">{fix.title}</span>
                            {fix.start !== null && (
                              <span className="rounded-full border border-white/[0.08] px-1.5 py-0.5 text-[9px] font-semibold text-white/38 tabular-nums">
                                {formatTimecode(fix.start)}
                              </span>
                            )}
                          </span>
                          <span className="mt-1 block text-[11px] leading-relaxed text-white/48">{fix.detail}</span>
                        </span>
                        {targetIssue && (
                          <ArrowUpRight size={14} className="mt-1 shrink-0 text-white/22 transition group-hover:text-white/70" />
                        )}
                      </button>
                    </li>
                  );
                })}
              </ol>
            </div>
          )}

          {/* Sorunlar */}
          <div>
            <div className="flex items-end justify-between gap-3">
              <div>
                <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-[#f5b942]">Saniye saniye</p>
                <h3 className="mt-1 font-display text-[25px] leading-none text-white">Bulunan sorunlar</h3>
              </div>
              <span className="pb-0.5 text-[10px] font-semibold text-white/34 tabular-nums">
                {sortedIssues.length} bulgu
              </span>
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5" role="group" aria-label="Kategoriye göre süz">
              {presentCategories.map((key) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setCategory(key)}
                  aria-pressed={category === key}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1.5 text-[10px] font-bold transition ${
                    category === key
                      ? "border-white/20 bg-white/10 text-white"
                      : "border-white/[0.07] bg-white/[0.02] text-white/42 hover:border-white/14 hover:text-white/76"
                  }`}
                >
                  {key !== "all" && (
                    <span className="h-1.5 w-1.5 rounded-full" style={{ background: CATEGORY_COLORS[key] }} />
                  )}
                  {key === "all" ? "Tümü" : CATEGORY_LABELS[key]}
                  <span className="text-white/28 tabular-nums">{counts[key] ?? 0}</span>
                </button>
              ))}
            </div>
            <div className="mt-3 space-y-2">
              {visibleIssues.map((issue) => (
                <IssueCard
                  key={issue.id}
                  issue={issue}
                  selected={selectedIssueId === issue.id}
                  onSelect={onSelectIssue}
                  cardRef={(node) => {
                    cardRefs.current[issue.id] = node;
                  }}
                />
              ))}
              {visibleIssues.length === 0 && (
                <p className="rounded-2xl border border-white/[0.07] bg-white/[0.02] px-4 py-5 text-center text-[11.5px] text-white/42">
                  Bu kategoride sorun bulunamadı.
                </p>
              )}
            </div>
          </div>

          {/* Ham ölçümler */}
          <MeasurementDetails result={result} />

          {/* Notlar */}
          <div className="space-y-1.5 border-t border-white/[0.07] pt-4">
            {result.notes.map((note, index) => (
              <p key={index} className="flex items-start gap-2 text-[10px] leading-relaxed text-white/32">
                <Info size={11} strokeWidth={2} className="mt-0.5 shrink-0 text-white/24" />
                {note}
              </p>
            ))}
          </div>
        </motion.div>
      )}
    </aside>
  );
}
