"use client";

import { AnimatePresence, motion } from "motion/react";
import { Eye, Info } from "lucide-react";
import { memo } from "react";
import { ViewerCharacter } from "@/components/viewer-character";
import {
  DEFAULT_THRESHOLD,
  STATE_LABELS,
  STATE_TONE,
  scoreTone,
} from "@/lib/interest";
import type { AppScreen, CharacterState, InterestPoint } from "@/lib/types";
import type { ViewerPhase } from "@/lib/viewer-machine";

interface ViewerPanelProps {
  characterState: CharacterState;
  screen: AppScreen;
  phase: ViewerPhase;
  liked: boolean;
  point: InterestPoint | null;
  threshold: number;
  skipSecond: number | null;
  isDemo: boolean;
}

const TONE_LEGEND: Array<{ range: string; label: string; tone: string }> = [
  { range: "86+", label: "gülüyor", tone: "#ff9a5c" },
  { range: "70+", label: "keyifli", tone: "#f5b942" },
  { range: "58+", label: "nötr", tone: "#63d8b6" },
  { range: "<58", label: "sıkılmış", tone: "#ff6d6d" },
];

function explain(
  screen: AppScreen,
  phase: ViewerPhase,
  liked: boolean,
  characterState: CharacterState,
  point: InterestPoint | null,
  threshold: number,
): { title: string; body: string } {
  if (screen === "uploading") {
    return {
      title: "Video yükleniyor",
      body: "İzleyici video gelene kadar telefonunda bekliyor. Yükleme bitince ölçümler sırayla başlar.",
    };
  }
  if (screen === "analyzing") {
    return {
      title: "Ölçümler yapılıyor",
      body: "Ses, konuşma, altyazı, sahneler ve kareler ölçülüyor. İzleyicinin tepkileri bu ölçümlerden tahmin edilecek.",
    };
  }
  if (screen === "error") {
    return {
      title: "İzleyici sahnede yok",
      body: "Analiz tamamlanamadığı için izleyiciye verecek bir ilgi eğrisi yok.",
    };
  }
  if (screen === "idle" || !point) {
    return {
      title: "İzleyici bekliyor",
      body: "Video yüklenince ya da örnek senaryoyu başlatınca izleyici telefonuyla izlemeye başlar. Sıkılırsa kaydırır.",
    };
  }
  if (phase === "idle") {
    return {
      title: "İzlemeye hazır",
      body: "İzleyici başlat düğmesini bekliyor. Başlattığında videoyu baştan sona izler ve her saniye tepki verir.",
    };
  }
  if (phase === "skipped") {
    const score = point.score;
    return {
      title: "Kaydırıp geçti",
      body:
        point.reasons[0] ??
        `İlgi ${score}/100 ile eşiğin (${threshold}) altında iki saniye üst üste kaldı; izleyici ${point.second}. saniyede kaydırdı.`,
    };
  }
  if (phase === "ended") {
    return liked
      ? {
          title: "Beğendi",
          body: "İzleyici videoyu sonuna kadar izledi ve beğendi; hiçbir saniyede kaydırma eşiğinin altına iki saniye üst üste inmedi.",
        }
      : {
          title: "Yine de izledi",
          body: "Kaydırdıktan sonra “yine de izle” dedin. Video sona ulaştı ama bu izlemede beğeni oluşmadı.",
        };
  }
  if (phase === "paused") {
    return {
      title: "Duraklatıldı",
      body: point.reasons[0] ?? "İzleyici duraklatıldığı yerde bekliyor; devam ettiğinde kaldığı saniyeden izlemeye döner.",
    };
  }
  const body =
    point.reasons[0] ??
    (characterState === "bored"
      ? "İlgi puanı eşiğin altında; iki saniye üst üste böyle kalırsa izleyici kaydırır."
      : "İzleyici videoyu izliyor ve saniyelik ilgi tahminine göre tepki veriyor.");
  return { title: `${STATE_LABELS[characterState]}`, body };
}

export const ViewerPanel = memo(function ViewerPanel({
  characterState,
  screen,
  phase,
  liked,
  point,
  threshold,
  skipSecond,
  isDemo,
}: ViewerPanelProps) {
  const tone = STATE_TONE[characterState];
  const score = point?.score ?? null;
  const info = explain(screen, phase, liked, characterState, point, threshold);
  const hasResult = screen === "ready" && point !== null;
  const safeThreshold = threshold || DEFAULT_THRESHOLD;
  const lowTwoSeconds =
    hasResult &&
    phase !== "skipped" &&
    phase !== "idle" &&
    skipSecond !== null &&
    point !== null &&
    point.second + 1 === skipSecond &&
    point.score < safeThreshold;

  return (
    <div className="relative overflow-hidden rounded-[28px] border border-white/[0.08] bg-[#0f1014]/78 backdrop-blur-xl">
      <div
        className="pointer-events-none absolute inset-x-0 top-0 h-56 opacity-70 transition-[background] duration-700"
        style={{
          background: `radial-gradient(60% 90% at 50% 0%, ${tone}2e, transparent 72%)`,
        }}
        aria-hidden
      />

      <div className="relative flex items-center justify-between gap-2 px-4 pt-4">
        <span className="inline-flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-[0.2em] text-white/46">
          <Eye size={12} strokeWidth={2.2} />
          İzleyici
        </span>
        <span className="text-[10px] font-semibold text-white/32">
          {isDemo ? "örnek senaryo" : "tahmini tepki"}
        </span>
      </div>

      <div className="relative mx-auto mt-1 flex h-[228px] w-full max-w-[250px] items-end justify-center">
        <div
          className="pointer-events-none absolute bottom-3 left-1/2 h-[150px] w-[180px] -translate-x-1/2 rounded-full blur-2xl transition-colors duration-700"
          style={{ background: `${tone}26` }}
          aria-hidden
        />
        <ViewerCharacter
          state={characterState}
          className="relative h-[224px] w-auto drop-shadow-[0_24px_36px_rgba(0,0,0,0.45)]"
          ariaLabel={`İzleyici karakteri: ${STATE_LABELS[characterState]}`}
        />
      </div>

      <div className="relative px-4 pb-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <AnimatePresence mode="wait" initial={false}>
            <motion.span
              key={characterState}
              initial={{ opacity: 0, y: 5 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -5 }}
              transition={{ duration: 0.18 }}
              className="inline-flex items-center gap-2 rounded-full border px-2.5 py-1.5 text-[11.5px] font-extrabold"
              style={{
                color: tone,
                borderColor: `${tone}44`,
                background: `${tone}12`,
              }}
            >
              <motion.span
                className="h-1.5 w-1.5 rounded-full"
                style={{ background: "currentColor" }}
                animate={{ scale: [1, 1.45, 1], opacity: [1, 0.55, 1] }}
                transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}
              />
              {STATE_LABELS[characterState]}
            </motion.span>
          </AnimatePresence>
          {hasResult && point && (
            <span className="text-[10.5px] font-semibold text-white/40 tabular-nums">
              {point.second}. saniye
            </span>
          )}
        </div>

        <div className="mt-3 min-h-[86px]">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={`${info.title}-${characterState}`}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.2 }}
            >
              <h3 className="text-[13px] font-extrabold leading-snug text-white">{info.title}</h3>
              <p className="mt-1 text-[11.5px] leading-relaxed text-white/52">{info.body}</p>
            </motion.div>
          </AnimatePresence>
        </div>

        {/* İlgi ölçer */}
        <div className="mt-3 rounded-2xl border border-white/[0.07] bg-black/22 px-3 py-3">
          <div className="flex items-end justify-between gap-3">
            <div>
              <p className="text-[9.5px] font-bold uppercase tracking-[0.16em] text-white/38">Tahmini ilgi</p>
              <p className="mt-0.5 flex items-baseline gap-1">
                <span
                  className="font-display text-[34px] leading-none tabular-nums transition-colors duration-500"
                  style={{ color: score === null ? "#8f8b84" : scoreTone(score) }}
                >
                  {score ?? "—"}
                </span>
                <span className="text-[11px] font-semibold text-white/34">/ 100</span>
              </p>
            </div>
            <div className="pb-1 text-right">
              <p className="text-[10px] font-semibold text-white/38 tabular-nums">eşik {safeThreshold}</p>
              <p className="mt-0.5 text-[9.5px] text-white/28">altı 2 sn → kaydırır</p>
            </div>
          </div>
          <div className="relative mt-2.5 h-[7px] rounded-full bg-white/[0.07]">
            <motion.div
              className="absolute inset-y-0 left-0 rounded-full"
              style={{ background: score === null ? "#4a4844" : scoreTone(score) }}
              animate={{ width: `${score === null ? 0 : Math.max(3, Math.min(100, score))}%` }}
              transition={{ duration: 0.25, ease: "easeOut" }}
            />
            <div
              className="absolute -top-[4px] bottom-[-4px] w-[2px] -translate-x-1/2 rounded-full bg-white/75"
              style={{ left: `${safeThreshold}%` }}
              aria-hidden
            />
            <div
              className="absolute -top-[7px] h-[5px] w-[10px] -translate-x-1/2 rounded-sm bg-white/60"
              style={{
                left: `${safeThreshold}%`,
                clipPath: "polygon(50% 100%, 0 0, 100% 0)",
              }}
              aria-hidden
            />
          </div>
          <div className="mt-1.5 flex justify-between text-[8.5px] font-semibold text-white/24 tabular-nums" aria-hidden>
            <span>0</span>
            <span>50</span>
            <span>100</span>
          </div>
        </div>

        {lowTwoSeconds && (
          <motion.p
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            className="mt-2.5 rounded-xl border border-[#ff7a6d]/22 bg-[#ff7a6d]/[0.07] px-3 py-2 text-[10.5px] leading-relaxed text-[#ffb4aa]"
          >
            İki saniye üst üste eşiğin altında: izleyici birazdan kaydıracak.
          </motion.p>
        )}

        <div className="mt-3.5 flex flex-wrap gap-x-3 gap-y-1.5 border-t border-white/[0.06] pt-3">
          {TONE_LEGEND.map((item) => (
            <span key={item.range} className="inline-flex items-center gap-1.5 text-[9.5px] font-semibold text-white/36">
              <span className="h-1.5 w-1.5 rounded-full" style={{ background: item.tone }} />
              <span className="tabular-nums text-white/52">{item.range}</span> {item.label}
            </span>
          ))}
        </div>
        <p className="mt-2.5 flex items-start gap-1.5 text-[9.5px] leading-relaxed text-white/28">
          <Info size={10} strokeWidth={2} className="mt-0.5 shrink-0" />
          Tepkiler saniyelik ilgi tahminine göre değişir; bu gerçek izleyici verisi değildir.
        </p>
      </div>
    </div>
  );
});
