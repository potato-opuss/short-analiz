"use client";

import { AnimatePresence, motion } from "motion/react";
import {
  Activity,
  AlertTriangle,
  Flag,
  SkipForward,
  Sparkles,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
} from "react";
import {
  CATEGORY_COLORS,
  CATEGORY_LABELS,
  DEFAULT_THRESHOLD,
  SEVERITY_LABELS,
  STATE_LABELS,
  STATE_TONE,
  THRESHOLD_MAX,
  THRESHOLD_MIN,
  deriveState,
  interestPointAt,
  scoreTone,
} from "@/lib/interest";
import { clamp, formatTimecode } from "@/lib/format";
import type { AnalysisResult, AppScreen, Issue, IssueCategory } from "@/lib/types";

interface TimelineProps {
  screen: AppScreen;
  result: AnalysisResult | null;
  currentTime: number;
  threshold: number;
  skipSecond: number | null;
  selectedIssueId: string | null;
  skipBypassed: boolean;
  onSeek: (time: number) => void;
  onIssueClick: (issue: Issue) => void;
  onThresholdChange: (value: number) => void;
}

function niceTickStep(duration: number): number {
  const options = [1, 2, 3, 5, 10, 15, 20, 30, 60, 90, 120];
  for (const step of options) {
    if (duration / step <= 6) return step;
  }
  return 180;
}

function buildTicks(duration: number): number[] {
  const step = niceTickStep(duration);
  const ticks: number[] = [];
  for (let t = 0; t < duration - 0.25; t += step) ticks.push(t);
  if (ticks.length < 2 || duration - ticks[ticks.length - 1] > step * 0.45) {
    ticks.push(duration);
  }
  return ticks;
}

function LegendItem({
  color,
  label,
  dashed,
}: {
  color: string;
  label: string;
  dashed?: boolean;
}) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-[10.5px] text-white/50">
      {dashed ? (
        <span className="h-0 w-4 border-t border-dashed" style={{ borderColor: color }} />
      ) : (
        <span className="h-2 w-2 rounded-full" style={{ background: color }} />
      )}
      {label}
    </span>
  );
}

export function Timeline({
  screen,
  result,
  currentTime,
  threshold,
  skipSecond,
  selectedIssueId,
  skipBypassed,
  onSeek,
  onIssueClick,
  onThresholdChange,
}: TimelineProps) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const graphRef = useRef<HTMLDivElement | null>(null);
  const draggingRef = useRef(false);
  const [hover, setHover] = useState<{ second: number; ratio: number } | null>(null);
  const [hoveredMarker, setHoveredMarker] = useState<string | null>(null);

  useEffect(() => {
    setHover(null);
    setHoveredMarker(null);
  }, [result?.id]);

  const duration = result?.duration ?? 0;
  const curve = result?.interest_curve ?? [];
  const valid = Boolean(result && curve.length > 0 && duration > 0);

  const ticks = useMemo(() => (valid ? buildTicks(duration) : []), [valid, duration]);

  const geometry = useMemo(() => {
    if (!valid) return null;
    const points = curve.map((point) => ({
      x: ((point.start + 0.5) / duration) * 100,
      y: 100 - point.score,
      point,
    }));
    const line = points.map((p) => `${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(" ");
    const area = `M ${points[0].x.toFixed(2)},100 L ${line} L ${points[points.length - 1].x.toFixed(2)},100 Z`;
    return { points, line, area };
  }, [valid, curve, duration]);

  const markers = useMemo(() => {
    if (!valid || !result) return [];
    let lane0End = -Infinity;
    let lane1End = -Infinity;
    return [...result.issues]
      .sort((a, b) => a.start - b.start || a.end - b.end)
      .map((issue) => {
        const pct = clamp((issue.start / duration) * 100, 1.3, 98.7);
        let lane: 0 | 1;
        if (pct - lane0End >= 3.1) lane = 0;
        else if (pct - lane1End >= 3.1) lane = 1;
        else lane = pct > 50 ? 1 : 0;
        if (lane === 0) lane0End = Math.max(lane0End, pct + 3.1);
        else lane1End = Math.max(lane1End, pct + 3.1);
        return { issue, pct, lane };
      });
  }, [valid, result, duration]);

  const selectedIssue = useMemo(
    () => result?.issues.find((issue) => issue.id === selectedIssueId) ?? null,
    [result, selectedIssueId],
  );

  const hoverPoint = useMemo(() => {
    if (!valid || hover === null) return null;
    return interestPointAt(curve, hover.second + 0.02);
  }, [valid, curve, hover]);

  const safeDuration = duration > 0 ? duration : 1;

  const timeAtClientX = useCallback(
    (clientX: number) => {
      const rect = graphRef.current?.getBoundingClientRect();
      if (!rect || rect.width <= 0) return { time: 0, ratio: 0 };
      const ratio = clamp((clientX - rect.left) / rect.width, 0, 1);
      return { time: ratio * duration, ratio };
    },
    [duration],
  );

  const handlePointerDown = (event: PointerEvent<HTMLDivElement>) => {
    if (event.pointerType === "mouse" && event.button !== 0) return;
    draggingRef.current = true;
    try {
      event.currentTarget.setPointerCapture(event.pointerId);
    } catch {
      // yoksay
    }
    const { time, ratio } = timeAtClientX(event.clientX);
    setHover({ second: Math.min(curve.length - 1, Math.floor(time)), ratio });
    onSeek(time);
  };

  const handlePointerMove = (event: PointerEvent<HTMLDivElement>) => {
    const { time, ratio } = timeAtClientX(event.clientX);
    setHover({ second: Math.min(curve.length - 1, Math.floor(time)), ratio });
    if (draggingRef.current) onSeek(time);
  };

  const handlePointerUp = (event: PointerEvent<HTMLDivElement>) => {
    draggingRef.current = false;
    try {
      if (event.currentTarget.hasPointerCapture(event.pointerId)) {
        event.currentTarget.releasePointerCapture(event.pointerId);
      }
    } catch {
      // yoksay
    }
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    let next: number | null = null;
    if (event.key === "ArrowRight" || event.key === "ArrowUp") next = currentTime + 1;
    else if (event.key === "ArrowLeft" || event.key === "ArrowDown") next = currentTime - 1;
    else if (event.key === "PageUp") next = currentTime + 5;
    else if (event.key === "PageDown") next = currentTime - 5;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = duration - 0.2;
    if (next !== null) {
      event.preventDefault();
      onSeek(next);
    }
  };

  const currentPoint = valid ? interestPointAt(curve, currentTime) : null;
  const currentSecond = currentPoint?.second ?? 0;
  const stateAtTime = currentPoint
    ? skipSecond !== null && currentPoint.second === skipSecond && draggingRef.current === false && skipBypassed === false
      ? "swiping"
      : deriveState(currentPoint.score, currentPoint.second, currentPoint.flags, threshold)
    : null;
  const currentStateLabel = stateAtTime
    ? skipSecond !== null && currentPoint?.second === skipSecond && skipBypassed === false && currentPoint?.score < threshold
      ? STATE_LABELS.swiping
      : STATE_LABELS[stateAtTime]
    : null;

  const thresholdTop = clamp(100 - threshold, 0, 100);
  const playheadPct = clamp((currentTime / safeDuration) * 100, 0, 100);
  const currentScoreY = currentPoint ? clamp(100 - currentPoint.score, 0, 100) : 50;

  // ---------- Analiz öncesi / hata durumu ----------
  if (!result || !valid) {
    const isBusy = screen === "uploading" || screen === "analyzing";
    const message =
      screen === "error"
        ? "Bu analiz için zaman çizelgesi oluşturulamadı. Yeni bir video deneyebilirsin."
        : isBusy
          ? "İlgi eğrisi, eşik çizgisi ve hata işaretleri analiz tamamlanınca burada oluşur."
          : "Video yüklenince ilgi grafiği, eşik çizgisi ve tıklanabilir hata işaretleri burada belirir.";
    return (
      <section className="timeline-panel relative flex min-h-[236px] flex-col overflow-hidden rounded-[28px] border border-white/[0.08] bg-[#0f1014]/78">
        <div className="relative z-10 flex flex-wrap items-center justify-between gap-3 px-4 pb-0 pt-4 sm:px-5 sm:pt-5">
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="font-display text-[22px] leading-none text-white sm:text-[24px]">
              İlgi zaman çizelgesi
            </h2>
            <span className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 text-[9.5px] font-bold uppercase tracking-[0.16em] text-white/45">
              tahmini
            </span>
          </div>
          <span className="text-[10.5px] text-white/36">gerçek izleyici verisi değil</span>
        </div>
        <div className="relative flex flex-1 flex-col items-center justify-center px-6 py-7 text-center">
          <svg
            viewBox="0 0 1000 100"
            preserveAspectRatio="none"
            className="pointer-events-none absolute inset-x-5 top-[38%] h-[74px] w-[calc(100%-40px)] opacity-40"
            aria-hidden
          >
            <path
              d="M 0,72 C 80,40 120,28 190,46 C 260,64 300,80 380,62 C 450,46 500,22 580,34 C 650,45 700,72 780,68 C 850,64 900,38 1000,28"
              fill="none"
              stroke="url(#ghost-line-${uid})"
              strokeWidth="2"
              strokeDasharray="4 7"
              vectorEffect="non-scaling-stroke"
            />
            <defs>
              <linearGradient id={`ghost-line-${uid}`} x1="0" x2="1">
                <stop offset="0%" stopColor="#63d8b6" />
                <stop offset="55%" stopColor="#f5b942" />
                <stop offset="100%" stopColor="#ff7a59" />
              </linearGradient>
            </defs>
          </svg>
          <div className="relative z-10 flex max-w-md flex-col items-center gap-2">
            <span className="grid h-9 w-9 place-items-center rounded-full border border-white/10 bg-white/[0.04] text-white/55">
              <Activity size={16} strokeWidth={1.9} className={isBusy ? "animate-pulse" : ""} />
            </span>
            <p className="max-w-[410px] text-[12px] leading-relaxed text-white/48">{message}</p>
          </div>
        </div>
        <div className="relative z-10 flex flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-white/[0.06] px-4 py-3 sm:px-5">
          <LegendItem color="#f5b942" label="İlgi puanı (tahmini)" />
          <LegendItem color="#ff8a7a" label="Eşik altı" dashed />
          <LegendItem color="#ff7a6d" label="Kaydırma noktası" />
          <LegendItem color="#b39bff" label="Hata işareti" />
          <span className="ml-auto hidden text-[10px] text-white/30 sm:inline">
            Eşik altı 2 saniye üst üste → izleyici kaydırır
          </span>
        </div>
      </section>
    );
  }

  // ---------- Analiz sonrası ----------
  return (
    <section
      aria-label="İlgi zaman çizelgesi"
      className="timeline-panel relative overflow-hidden rounded-[28px] border border-white/[0.08] bg-[#0f1014]/86"
    >
      <div
        className="pointer-events-none absolute -right-24 top-0 h-56 w-56 rounded-full opacity-60 blur-3xl"
        style={{ background: "radial-gradient(circle, rgba(245,185,66,0.16), transparent 70%)" }}
        aria-hidden
      />
      <div className="relative z-10 flex flex-wrap items-start justify-between gap-x-5 gap-y-3 px-4 pt-4 sm:px-5 sm:pt-5">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="font-display text-[22px] leading-none text-white sm:text-[24px]">
              İlgi zaman çizelgesi
            </h2>
            <span
              className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 text-[9.5px] font-bold uppercase tracking-[0.16em] text-white/50"
              title="İlgi puanı gerçek izleyici verisi değil, ölçümlerden türetilen bir tahmindir."
            >
              tahmini
            </span>
            {result.demo && (
              <span className="rounded-full border border-[#f5b942]/25 bg-[#f5b942]/10 px-2.5 py-1 text-[9.5px] font-bold uppercase tracking-[0.14em] text-[#f5c66c]">
                örnek veri
              </span>
            )}
          </div>
          <p className="mt-1.5 max-w-[470px] text-[10.5px] leading-relaxed text-white/42">
            İlgi puanı ölçümlerden türetilen bir tahmindir; gerçek izleyici verisi değildir. Grafiğe tıkla veya sürükle, işaretlere tıklayarak soruna atla.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-x-5 gap-y-2.5">
          <div className="flex items-center gap-2.5">
            <label htmlFor={`threshold-${uid}`} className="text-[10px] font-bold uppercase tracking-[0.14em] text-white/45">
              İlgi eşiği
            </label>
            <div className="flex items-center gap-2">
              <span className="text-[9.5px] text-white/30 tabular-nums">{THRESHOLD_MIN}</span>
              <input
                id={`threshold-${uid}`}
                type="range"
                min={THRESHOLD_MIN}
                max={THRESHOLD_MAX}
                step={1}
                value={Math.min(THRESHOLD_MAX, Math.max(THRESHOLD_MIN, threshold || DEFAULT_THRESHOLD))}
                onChange={(event) => onThresholdChange(Number(event.target.value))}
                className="range-mini w-24 sm:w-28"
                aria-valuetext={`İlgi eşiği ${threshold}`}
              />
              <span className="text-[9.5px] text-white/30 tabular-nums">{THRESHOLD_MAX}</span>
              <span className="ml-0.5 grid min-w-[30px] place-items-center rounded-lg border border-[#f5b942]/25 bg-[#f5b942]/10 px-1.5 py-0.5 text-[11px] font-extrabold text-[#f5c66c] tabular-nums">
                {threshold}
              </span>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="text-right">
              <p className="text-[17px] font-bold leading-none tracking-tight text-white tabular-nums">
                {formatTimecode(currentTime, true)}
                <span className="ml-1.5 text-[11px] font-medium text-white/34">
                  / {formatTimecode(duration, true)}
                </span>
              </p>
              <p className="mt-1 text-[10px] text-white/40">şu anki saniye: {currentSecond + 1}. saniye</p>
            </div>
            {currentPoint && stateAtTime && (
              <span
                className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1.5 text-[10.5px] font-bold"
                style={{
                  color: currentStateLabel === STATE_LABELS.swiping ? "#ff9a8f" : STATE_TONE[stateAtTime],
                  borderColor: `${currentStateLabel === STATE_LABELS.swiping ? "#ff9a8f" : STATE_TONE[stateAtTime]}44`,
                  background: `${currentStateLabel === STATE_LABELS.swiping ? "#ff9a8f" : STATE_TONE[stateAtTime]}12`,
                }}
              >
                <span
                  className="h-1.5 w-1.5 rounded-full"
                  style={{ background: "currentColor" }}
                />
                {currentStateLabel}
                <span className="tabular-nums text-white/65">ilgi {currentPoint.score}</span>
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Grafik alanı */}
      <div className="relative z-10 mt-3 px-4 pb-2 sm:px-5">
        <div className="flex gap-2.5">
          <div className="hidden w-7 shrink-0 select-none flex-col justify-between pb-[22px] pt-[46px] text-right text-[9px] font-semibold text-white/26 tabular-nums sm:flex" aria-hidden>
            <span>100</span>
            <span>50</span>
            <span>0</span>
          </div>

          <div className="min-w-0 flex-1">
            {/* İşaret rayı */}
            <div className="relative h-[40px]" role="group" aria-label="Hata işaretleri">
              <AnimatePresence>
                {hoveredMarker && (() => {
                  const marker = markers.find((m) => m.issue.id === hoveredMarker);
                  if (!marker) return null;
                  return (
                    <motion.div
                      key={marker.issue.id}
                      initial={{ opacity: 0, y: 4, scale: 0.96 }}
                      animate={{ opacity: 1, y: 0, scale: 1 }}
                      exit={{ opacity: 0, y: 4, scale: 0.96 }}
                      transition={{ duration: 0.14 }}
                      className="pointer-events-none absolute z-40 max-w-[240px] rounded-xl border border-white/12 bg-[#191a20]/96 px-2.5 py-2 shadow-[0_14px_36px_rgba(0,0,0,0.48)] backdrop-blur-lg"
                      style={{
                        left: `${marker.pct}%`,
                        top: marker.lane === 0 ? 21 : 38,
                        transform: marker.pct > 62 ? "translateX(-82%)" : "translateX(-18%)",
                      }}
                    >
                      <p className="text-[10.5px] font-bold leading-snug text-white">
                        {marker.issue.title}
                      </p>
                      <p className="mt-1 flex items-center gap-1.5 text-[9.5px] text-white/48 tabular-nums">
                        {formatTimecode(marker.issue.start)}–{formatTimecode(marker.issue.end)}
                        <span>·</span>
                        <span style={{ color: CATEGORY_COLORS[marker.issue.category] }}>
                          {CATEGORY_LABELS[marker.issue.category]}
                        </span>
                        <span>·</span>
                        <span>{SEVERITY_LABELS[marker.issue.severity]}</span>
                      </p>
                    </motion.div>
                  );
                })()}
              </AnimatePresence>

              {markers.map(({ issue, pct, lane }) => {
                const selected = selectedIssueId === issue.id;
                const color = CATEGORY_COLORS[issue.category];
                const severe = issue.severity === "critical" || issue.severity === "high";
                return (
                  <button
                    key={issue.id}
                    type="button"
                    aria-label={`${issue.title}. ${formatTimecode(issue.start)} ile ${formatTimecode(issue.end)} arası. ${SEVERITY_LABELS[issue.severity]} önem. ${CATEGORY_LABELS[issue.category]}.`}
                    aria-pressed={selected}
                    title={`${issue.title} · ${formatTimecode(issue.start)}–${formatTimecode(issue.end)}`}
                    onClick={() => onIssueClick(issue)}
                    onMouseEnter={() => setHoveredMarker(issue.id)}
                    onMouseLeave={() => setHoveredMarker((current) => (current === issue.id ? null : current))}
                    onFocus={() => setHoveredMarker(issue.id)}
                    onBlur={() => setHoveredMarker((current) => (current === issue.id ? null : current))}
                    className="group absolute z-20 grid h-[21px] w-[21px] -translate-x-1/2 place-items-center rounded-full border transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/70"
                    style={{
                      left: `${pct}%`,
                      top: lane === 0 ? 1 : 18,
                      borderColor: selected ? "#fff" : `${color}bb`,
                      background: selected ? color : `${color}22`,
                      color: selected ? "#141116" : color,
                      boxShadow: selected ? `0 0 0 3px ${color}33, 0 6px 18px ${color}33` : "0 4px 12px rgba(0,0,0,0.28)",
                      zIndex: selected || hoveredMarker === issue.id ? 30 : 20,
                      transform: `translateX(-50%) scale(${selected ? 1.12 : 1})`,
                    }}
                  >
                    {severe ? (
                      <AlertTriangle size={10.5} strokeWidth={2.5} />
                    ) : (
                      <Flag size={10} strokeWidth={2.5} />
                    )}
                    {issue.source === "ai" && (
                      <span
                        className="absolute -right-1 -top-1 h-2 w-2 rounded-full border border-[#17181d]"
                        style={{ background: "#fff" }}
                        aria-hidden
                      />
                    )}
                  </button>
                );
              })}
            </div>

            {/* Çizilen alan */}
            <div
              ref={graphRef}
              role="slider"
              tabIndex={0}
              aria-label="Video zamanı"
              aria-valuemin={0}
              aria-valuemax={duration}
              aria-valuenow={Number(currentTime.toFixed(2))}
              aria-valuetext={`${formatTimecode(currentTime)} — ${currentPoint ? `ilgi ${currentPoint.score}` : ""}`}
              onPointerDown={handlePointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              onPointerCancel={handlePointerUp}
              onPointerLeave={() => {
                if (!draggingRef.current) setHover(null);
              }}
              onKeyDown={handleKeyDown}
              className="relative h-[112px] cursor-crosshair touch-pan-y select-none rounded-xl border border-white/[0.07] bg-[#0a0b0f]/72 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#f5b942]/70 sm:h-[124px]"
            >
              {/* Eşik altı bölge */}
              <div
                className="pointer-events-none absolute inset-x-0 bottom-0 rounded-b-xl"
                style={{
                  top: `${thresholdTop}%`,
                  background:
                    "linear-gradient(to bottom, rgba(255,109,109,0.035), rgba(255,109,109,0.1))",
                }}
                aria-hidden
              />
              {/* Yatay kılavuzlar */}
              <div className="pointer-events-none absolute inset-x-0 top-1/4 h-px bg-white/[0.045]" aria-hidden />
              <div className="pointer-events-none absolute inset-x-0 top-1/2 h-px bg-white/[0.045]" aria-hidden />
              <div className="pointer-events-none absolute inset-x-0 top-3/4 h-px bg-white/[0.045]" aria-hidden />

              {/* Eşik çizgisi */}
              <div
                className="pointer-events-none absolute inset-x-0 z-[2] border-t border-dashed border-[#ff8a7a]/60"
                style={{ top: `${thresholdTop}%` }}
                aria-hidden
              >
                <span className="absolute right-1.5 -top-[9px] rounded-md border border-[#ff8a7a]/25 bg-[#1a1114]/90 px-1.5 py-[2px] text-[8.5px] font-bold uppercase tracking-[0.1em] text-[#ffab9f] tabular-nums">
                  eşik {threshold}
                </span>
              </div>

              <svg
                viewBox="0 0 1000 100"
                preserveAspectRatio="none"
                className="pointer-events-none absolute inset-0 h-full w-full"
                aria-hidden
              >
                <defs>
                  <linearGradient id={`line-${uid}`} x1="0" y1="0" x2="0" y2="1" gradientUnits="userSpaceOnUse">
                    <stop offset="0%" stopColor="#63d8b6" />
                    <stop offset={`${Math.max(0, thresholdTop - 12)}%`} stopColor="#f5b942" />
                    <stop offset={`${thresholdTop}%`} stopColor="#ff9a5c" />
                    <stop offset={`${Math.min(100, thresholdTop + 8)}%`} stopColor="#ff6d6d" />
                    <stop offset="100%" stopColor="#e45555" />
                  </linearGradient>
                  <linearGradient id={`area-${uid}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#f5b942" stopOpacity="0.24" />
                    <stop offset="100%" stopColor="#f5b942" stopOpacity="0.015" />
                  </linearGradient>
                </defs>
                <path d={geometry?.area} fill={`url(#area-${uid})`} />
                <path
                  d={`M ${geometry?.line.replace(/ /g, " L ")}`}
                  fill="none"
                  stroke={`url(#line-${uid})`}
                  strokeWidth="2.6"
                  strokeLinejoin="round"
                  strokeLinecap="round"
                  vectorEffect="non-scaling-stroke"
                />
              </svg>

              {/* Seçili sorunun saniye aralığı */}
              {selectedIssue && (
                <div
                  className="pointer-events-none absolute inset-y-0 z-[3] border-x border-dashed"
                  style={{
                    left: `${clamp((selectedIssue.start / safeDuration) * 100, 0, 100)}%`,
                    width: `${Math.max(1, ((Math.max(selectedIssue.end, selectedIssue.start + 0.35)) / safeDuration) * 100 - (selectedIssue.start / safeDuration) * 100)}%`,
                    borderColor: `${CATEGORY_COLORS[selectedIssue.category]}80`,
                    background: `${CATEGORY_COLORS[selectedIssue.category]}14`,
                  }}
                  aria-hidden
                />
              )}

              {/* Kaydırma noktası */}
              {skipSecond !== null && (
                <>
                  <div
                    className="pointer-events-none absolute inset-y-0 z-[4] w-px border-l border-dashed border-[#ff7a6d]"
                    style={{ left: `${(skipSecond / safeDuration) * 100}%`, opacity: skipBypassed ? 0.42 : 1 }}
                    aria-hidden
                  />
                  <div
                    className="pointer-events-none absolute bottom-2 z-[5] -translate-x-1/2"
                    style={{
                      left: `${clamp((skipSecond / safeDuration) * 100, 7, 93)}%`,
                      opacity: skipBypassed ? 0.55 : 1,
                    }}
                    aria-hidden
                  >
                    <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-[#ff7a6d]/35 bg-[#251316]/94 px-2 py-1 text-[9px] font-extrabold uppercase tracking-[0.08em] text-[#ffab9f] shadow-lg">
                      <SkipForward size={10} strokeWidth={2.6} />
                      {skipBypassed ? `${skipSecond}. sn · yine de izlendi` : `${skipSecond}. sn · kaydırır`}
                    </span>
                  </div>
                </>
              )}

              {/* Saniye noktaları */}
              {geometry?.points.map(({ x, y, point }) => {
                const below = point.score < threshold;
                const color = below ? "#ff6d6d" : scoreTone(point.score);
                return (
                  <span
                    key={point.second}
                    className="pointer-events-none absolute z-[5] hidden h-[6px] w-[6px] -translate-x-1/2 -translate-y-1/2 rounded-full border sm:block"
                    style={{
                      left: `${x}%`,
                      top: `${y}%`,
                      background: "#0b0c10",
                      borderColor: color,
                      borderWidth: 1.6,
                    }}
                    aria-hidden
                  />
                );
              })}

              {/* Oynatma başlığı */}
              <div
                className="pointer-events-none absolute inset-y-0 z-[8] w-[1.5px] -translate-x-1/2 bg-white/85 shadow-[0_0_12px_rgba(255,255,255,0.35)]"
                style={{ left: `${playheadPct}%` }}
                aria-hidden
              >
                <span
                  className="absolute -top-[5px] left-1/2 h-[9px] w-[9px] -translate-x-1/2 rounded-full border-2 border-[#0b0c10]"
                  style={{ background: currentPoint ? scoreTone(currentPoint.score) : "#fff" }}
                />
              </div>
              <span
                className="pointer-events-none absolute z-[7] h-[9px] w-[9px] -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-[#fff] shadow-[0_0_16px_rgba(255,255,255,0.45)]"
                style={{
                  left: `${playheadPct}%`,
                  top: `${currentScoreY}%`,
                  background: currentPoint ? scoreTone(currentPoint.score) : "#f5b942",
                }}
                aria-hidden
              />

              {/* Grafik hover bilgisi */}
              <AnimatePresence>
                {hoverPoint && hover && !draggingRef.current && (
                  <motion.div
                    key="graph-tooltip"
                    initial={{ opacity: 0, y: 4 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: 4 }}
                    transition={{ duration: 0.12 }}
                    className="pointer-events-none absolute top-2 z-30 w-max max-w-[220px] -translate-x-1/2 rounded-xl border border-white/12 bg-[#181920]/95 px-2.5 py-2 shadow-[0_14px_34px_rgba(0,0,0,0.46)] backdrop-blur-lg"
                    style={{ left: `${clamp(hover.ratio * 100, 15, 85)}%` }}
                  >
                    <div className="flex items-center gap-2">
                      <span
                        className="text-[11px] font-extrabold tabular-nums"
                        style={{ color: scoreTone(hoverPoint.score) }}
                      >
                        {hoverPoint.score}/100
                      </span>
                      <span className="text-[10px] text-white/45 tabular-nums">
                        {hoverPoint.second}. saniye
                      </span>
                      <span
                        className="text-[10px] font-semibold"
                        style={{
                          color:
                            deriveState(hoverPoint.score, hoverPoint.second, hoverPoint.flags, threshold) === "bored" ||
                            deriveState(hoverPoint.score, hoverPoint.second, hoverPoint.flags, threshold) === "confused" ||
                            deriveState(hoverPoint.score, hoverPoint.second, hoverPoint.flags, threshold) === "angry"
                              ? "#ff9a8f"
                              : "#c9c2b4",
                        }}
                      >
                        {STATE_LABELS[deriveState(hoverPoint.score, hoverPoint.second, hoverPoint.flags, threshold)]}
                      </span>
                    </div>
                    {hoverPoint.reasons[0] && (
                      <p className="mt-1 max-w-[200px] text-[10px] leading-snug text-white/62">
                        {hoverPoint.reasons[0]}
                      </p>
                    )}
                  </motion.div>
                )}
              </AnimatePresence>
            </div>

            {/* X ekseni */}
            <div className="relative mt-1.5 h-4" aria-hidden>
              {ticks.map((tick, index) => {
                const pct = clamp((tick / safeDuration) * 100, 0, 100);
                const align = index === 0 ? "translateX(0)" : pct > 94 ? "translateX(-100%)" : "translateX(-50%)";
                return (
                  <span
                    key={`${tick}-${index}`}
                    className="absolute top-0 text-[9.5px] font-semibold text-white/32 tabular-nums"
                    style={{ left: `${pct}%`, transform: align }}
                  >
                    {formatTimecode(tick)}
                  </span>
                );
              })}
            </div>
          </div>
        </div>
      </div>

      <div className="relative z-10 flex flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-white/[0.06] px-4 py-3 sm:px-5">
        <LegendItem color="#f5b942" label="İlgi puanı (tahmini)" />
        <LegendItem color="#ff8a7a" label="Eşik altı" dashed />
        <LegendItem color="#ff7a6d" label={`Kaydırma noktası${skipSecond !== null ? ` · ${skipSecond}. sn` : " yok"}`} />
        <LegendItem color="#b39bff" label="Hata işareti" />
        <span className="inline-flex items-center gap-1.5 text-[10.5px] text-white/40">
          <Sparkles size={11} strokeWidth={2} /> beyaz noktalı işaretler AI yorumundan
        </span>
        <span className="ml-auto hidden items-center gap-2 text-[10px] text-white/30 md:inline-flex">
          <span className="rounded border border-white/12 px-1 py-px font-mono text-[9px]">←</span>
          <span className="rounded border border-white/12 px-1 py-px font-mono text-[9px]">→</span>
          1 saniye
        </span>
      </div>
    </section>
  );
}
