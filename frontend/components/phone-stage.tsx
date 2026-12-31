"use client";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  AlertTriangle,
  ArrowUpRight,
  Bookmark,
  Heart,
  MoreHorizontal,
  Pause,
  Play,
  RotateCcw,
  SkipForward,
  Upload,
} from "lucide-react";
import { useRef, type DragEvent, type RefObject } from "react";
import {
  STATE_LABELS,
  STATE_TONE,
  scoreTone,
} from "@/lib/interest";
import { formatFileSize, formatTimecode } from "@/lib/format";
import type {
  AnalysisResult,
  ApiError,
  AppScreen,
  CharacterState,
  InterestPoint,
  StageInfo,
} from "@/lib/types";
import type { ViewerMachineState } from "@/lib/viewer-machine";

interface PhoneStageProps {
  screen: AppScreen;
  videoUrl: string | null;
  videoRef: RefObject<HTMLVideoElement | null>;
  file: File | null;
  result: AnalysisResult | null;
  currentTime: number;
  interestPoint: InterestPoint | null;
  characterState: CharacterState;
  playback: ViewerMachineState;
  skipSecond: number | null;
  skipPoint: InterestPoint | null;
  threshold: number;
  activeStage: StageInfo | null;
  analysisProgress: number;
  uploadProgress: number;
  notice: string | null;
  error: ApiError | null;
  onFile: (file: File) => void;
  onTogglePlay: () => void;
  onRewatch: () => void;
  onRestart: () => void;
  fileInputRef: RefObject<HTMLInputElement | null>;
}

const ACCEPTED_EXTENSIONS = [".mp4", ".mov", ".m4v", ".webm", ".mkv"];

function LikeBurst({ reduce }: { reduce: boolean }) {
  const particles = [
    { x: -46, y: -22, delay: 0.0, size: 13, color: "#ff7a70" },
    { x: 42, y: -34, delay: 0.08, size: 10, color: "#ffb05c" },
    { x: -22, y: -52, delay: 0.16, size: 9, color: "#ff7a70" },
    { x: 62, y: -4, delay: 0.06, size: 8, color: "#f5b942" },
    { x: -66, y: 10, delay: 0.12, size: 8, color: "#63d8b6" },
    { x: 18, y: -64, delay: 0.22, size: 12, color: "#ff9a5c" },
  ];
  return (
    <div className="pointer-events-none absolute left-1/2 top-6 h-1 w-1" aria-hidden>
      {particles.map((p, index) => (
        <motion.span
          key={index}
          className="absolute"
          style={{ color: p.color }}
          initial={reduce ? { opacity: 0 } : { opacity: 0, x: 0, y: 0, scale: 0.4 }}
          animate={
            reduce
              ? { opacity: 1 }
              : { opacity: [0, 1, 0], x: p.x, y: p.y, scale: [0.4, 1.1, 0.7] }
          }
          transition={
            reduce
              ? { duration: 0.2 }
              : { duration: 1.25, delay: p.delay, repeat: Infinity, repeatDelay: 1.4, ease: "easeOut" }
          }
        >
          <Heart size={p.size} fill="currentColor" strokeWidth={0} />
        </motion.span>
      ))}
    </div>
  );
}

export function PhoneStage({
  screen,
  videoUrl,
  videoRef,
  file,
  result,
  currentTime,
  interestPoint,
  characterState,
  playback,
  skipSecond,
  skipPoint,
  threshold,
  activeStage,
  analysisProgress,
  uploadProgress,
  notice,
  error,
  onFile,
  onTogglePlay,
  onRewatch,
  onRestart,
  fileInputRef,
}: PhoneStageProps) {
  const reduce = useReducedMotion() ?? false;
  const dragDepth = useRef(0);
  const inputId = "short-analiz-file";

  const duration = result?.duration ?? 0;
  const progress = duration > 0 ? Math.min(1, currentTime / duration) : 0;
  const isReady = screen === "ready" && result !== null;
  const activeScore = interestPoint?.score ?? null;
  const displayedScore = playback.phase === "ended" ? interestPoint?.score ?? result?.interest_curve.at(-1)?.score ?? null : activeScore;
  const statusLabel = !isReady
    ? screen === "idle"
      ? "Video bekliyor"
      : screen === "uploading"
        ? "Yükleniyor"
        : screen === "analyzing"
          ? "İnceleniyor"
          : "Hata"
    : playback.phase === "idle"
      ? "İzlemeye hazır"
      : playback.phase === "skipped"
        ? "Kaydırdı"
        : playback.phase === "ended"
          ? playback.liked
            ? "Beğendi"
            : "Tamamlandı"
          : playback.phase === "playing"
            ? "İzliyor"
            : "Duraklatıldı";

  const handleOpenDialog = () => fileInputRef.current?.click();

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    dragDepth.current = 0;
    const dropped = event.dataTransfer.files?.[0];
    if (dropped) onFile(dropped);
  };

  const handleDragEnter = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    dragDepth.current += 1;
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    dragDepth.current = Math.max(0, dragDepth.current - 1);
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
  };

  const showSimUi = isReady && playback.phase !== "skipped" && playback.phase !== "ended";
  const skipReason =
    skipPoint && skipPoint.reasons.length > 0
      ? skipPoint.reasons.slice(0, 2).join(" · ")
      : "İlgi puanı eşiğin altında kaldı.";

  return (
    <section
      aria-label="Dikey video akışı"
      className="relative flex flex-col items-center"
      onDragEnter={handleDragEnter}
      onDragLeave={handleDragLeave}
      onDragOver={handleDragOver}
      onDrop={handleDrop}
    >
      <div className="mb-3 flex w-full max-w-[360px] items-center justify-between px-1">
        <span className="flex items-center gap-2 text-[10.5px] font-bold uppercase tracking-[0.2em] text-white/42">
          <span
            className="h-1.5 w-1.5 rounded-full"
            style={{
              background: STATE_TONE[characterState],
              boxShadow: `0 0 12px ${STATE_TONE[characterState]}`,
            }}
          />
          İzleyici görünümü
        </span>
        <AnimatePresence mode="wait" initial={false}>
          <motion.span
            key={statusLabel}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.18 }}
            className="text-[11px] font-medium text-white/48"
          >
            {statusLabel}
          </motion.span>
        </AnimatePresence>
      </div>

      <div className="relative">
        {/* Telefon gövdesi: marka logosu yok, özgün endüstriyel form */}
        <div className="phone-shell">
          <span className="phone-button phone-button--silent" aria-hidden />
          <span className="phone-button phone-button--volup" aria-hidden />
          <span className="phone-button phone-button--voldown" aria-hidden />
          <span className="phone-button phone-button--power" aria-hidden />

          <div className="phone-screen">
            <div className="phone-island" aria-hidden>
              <span className="phone-lens" />
            </div>

            {videoUrl ? (
              <video
                ref={videoRef}
                src={videoUrl}
                playsInline
                preload="metadata"
                className="absolute inset-0 h-full w-full object-cover"
                aria-label={file ? `Video önizleme: ${file.name}` : "Örnek video önizleme"}
              />
            ) : (
              <div className="absolute inset-0 bg-[radial-gradient(120%_90%_at_20%_10%,#173c3a_0%,#0d1118_52%,#1b1210_100%)]" />
            )}

            {/* Dekoratif arka plan (video yokken) */}
            {!videoUrl && screen === "idle" && (
              <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
                <div className="absolute -left-10 top-24 h-44 w-44 rounded-full bg-[#63d8b6]/14 blur-3xl" />
                <div className="absolute -right-14 bottom-28 h-52 w-52 rounded-full bg-[#ff9a5c]/18 blur-3xl" />
                <div className="phone-grid" />
              </div>
            )}

            {/* Simüle edilmiş kısa video arayüzü: sağ buton şeridi + alt bilgi alanı */}
            {showSimUi && result && (
              <div className="pointer-events-none absolute inset-0 z-10" aria-hidden>
                <div className="absolute inset-x-0 top-[50px] flex items-center justify-between px-3.5 text-[10px] font-semibold text-white/78">
                  <span className="rounded-full border border-white/10 bg-black/38 px-2.5 py-1 tracking-[0.12em] backdrop-blur-md">
                    {playback.phase === "skipped" ? "KAYDIRDI" : playback.phase === "ended" ? (playback.liked ? "BEĞENDİ" : "TAMAMLADI") : result.demo ? "ÖRNEK" : "TAHMİN"}
                  </span>
                  <span className="rounded-full border border-white/10 bg-black/38 px-2.5 py-1 tabular-nums tracking-wide backdrop-blur-md">
                    {formatTimecode(currentTime, true)} / {formatTimecode(duration, true)}
                  </span>
                </div>

                {/* Sağ aksiyon şeridi */}
                <div className="absolute right-2.5 top-[47%] flex -translate-y-1/2 flex-col items-center gap-2.5">
                  <span className="grid h-10 w-10 place-items-center rounded-full border border-white/14 bg-black/36 text-white backdrop-blur-md">
                    <motion.span
                      animate={playback.liked ? { scale: [1, 1.38, 1] } : { scale: 1 }}
                      transition={playback.liked ? { duration: 0.55, times: [0, 0.35, 1] } : { duration: 0.2 }}
                      className="grid place-items-center"
                    >
                      <Heart
                        size={18}
                        strokeWidth={2}
                        fill={playback.liked ? "#ff7a70" : "transparent"}
                        color={playback.liked ? "#ff7a70" : "currentColor"}
                      />
                    </motion.span>
                  </span>
                  <span className="grid h-10 w-10 place-items-center rounded-full border border-white/14 bg-black/36 text-white/90 backdrop-blur-md">
                    <Bookmark size={17} strokeWidth={2} />
                  </span>
                  <span className="grid h-10 w-10 place-items-center rounded-full border border-white/14 bg-black/36 text-white/90 backdrop-blur-md">
                    <MoreHorizontal size={19} strokeWidth={2} />
                  </span>
                </div>

                {/* Alt bilgi alanı */}
                <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/85 via-black/45 to-transparent px-3 pb-4 pt-12">
                  <div className="flex items-center gap-2 pr-11">
                    <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-gradient-to-br from-[#f5b942] to-[#ff7a59] text-[10px] font-extrabold text-[#1a1410]">
                      i
                    </span>
                    <span className="truncate text-[10.5px] font-bold text-white/90">
                      {result.demo ? "örnek izleyici akışı" : "izleyici gözlemi"}
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-center gap-1.5 pr-10 text-[10px] text-white/66">
                    <span
                      className="rounded-full border px-2 py-0.5 font-bold"
                      style={{
                        borderColor: `${STATE_TONE[characterState]}55`,
                        color: STATE_TONE[characterState],
                        background: `${STATE_TONE[characterState]}14`,
                      }}
                    >
                      {STATE_LABELS[characterState]}
                    </span>
                    <span className="tabular-nums">tahmini ilgi {displayedScore ?? "—"}/100</span>
                  </div>
                  <div className="mt-4 h-[3px] w-full overflow-hidden rounded-full bg-white/16">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-[#f5b942] via-[#ff9a5c] to-[#ff6d6d] transition-[width] duration-100"
                      style={{ width: `${Math.max(0, Math.min(100, progress * 100))}%` }}
                    />
                  </div>
                </div>
              </div>
            )}

            {/* İzleme başlamadan önce: videoya tıklayınca başlar */}
            {isReady && (playback.phase === "playing" || playback.phase === "paused") && (
              <button
                type="button"
                onClick={onTogglePlay}
                aria-label={playback.phase === "playing" ? "Duraklat" : "Devam et"}
                className="absolute inset-0 z-[8] cursor-pointer focus-visible:outline-none"
              />
            )}

            {(screen === "uploading" || screen === "analyzing") && (
              <div className="absolute inset-0 z-20 bg-[#08090b]/58 backdrop-blur-[2px]" aria-hidden />
            )}

            <AnimatePresence mode="wait" initial={false}>
              {/* BOŞ DURUM: yükleme alanı */}
              {screen === "idle" && (
                <motion.div
                  key="idle"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0, transition: { duration: 0.18 } }}
                  transition={{ duration: 0.3 }}
                  className="absolute inset-0 z-20 flex flex-col items-center justify-center px-5 text-center"
                >
                  <div className="mb-5 grid h-16 w-16 place-items-center rounded-[22px] border border-white/12 bg-white/[0.06] text-[#f5b942] shadow-[0_0_40px_rgba(245,185,66,0.12)] backdrop-blur-md">
                    <Upload size={24} strokeWidth={1.8} />
                  </div>
                  <p className="text-[10px] font-bold uppercase tracking-[0.22em] text-white/40">
                    Dikey video
                  </p>
                  <h2 className="mt-2.5 font-display text-[29px] leading-[1.04] text-white">
                    Videonu buraya bırak
                  </h2>
                  <p className="mt-3 max-w-[220px] text-[12px] leading-relaxed text-white/56">
                    İzleyici videoyu baştan sona izler; sıkılırsa kaydırır. Biz de nedenini saniye saniye çıkarırız.
                  </p>
                  <button
                    type="button"
                    onClick={handleOpenDialog}
                    className="group mt-6 inline-flex items-center gap-2 rounded-full bg-[#f5b942] px-5 py-2.5 text-[12.5px] font-extrabold text-[#1b140c] transition hover:bg-[#ffcb68] active:scale-[0.98]"
                  >
                    Video seç
                    <ArrowUpRight size={15} strokeWidth={2.4} className="transition group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
                  </button>
                  <p className="mt-3 text-[10.5px] text-white/36">MP4, MOV, WEBM · en fazla 250 MB</p>
                  {notice && (
                    <p role="alert" className="mt-3 max-w-[230px] rounded-xl border border-[#ff7a6d]/25 bg-[#ff7a6d]/10 px-3 py-2 text-[11px] leading-relaxed text-[#ffb4aa]">
                      {notice}
                    </p>
                  )}
                  <div className="mt-6 flex items-center gap-2 text-[10.5px] text-white/36">
                    <span className="h-px w-6 bg-white/12" />
                    veya
                    <span className="h-px w-6 bg-white/12" />
                  </div>
                  <p className="mt-2 text-[11px] text-white/45">Boş kalsın, sağdaki örneklerle deneyin.</p>
                </motion.div>
              )}

              {/* YÜKLENİYOR */}
              {screen === "uploading" && (
                <motion.div
                  key="uploading"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, transition: { duration: 0.18 } }}
                  className="absolute inset-0 z-30 flex flex-col items-center justify-center px-6 text-center"
                >
                  <div className="relative grid h-20 w-20 place-items-center">
                    <motion.span
                      className="absolute inset-0 rounded-full border border-[#f5b942]/20"
                      animate={reduce ? {} : { scale: [1, 1.35, 1], opacity: [0.8, 0.15, 0.8] }}
                      transition={reduce ? {} : { duration: 2.2, repeat: Infinity, ease: "easeInOut" }}
                    />
                    <div className="grid h-16 w-16 place-items-center rounded-full border border-white/12 bg-white/[0.06] font-display text-[24px] text-[#f5b942] backdrop-blur-md tabular-nums">
                      {Math.round(uploadProgress)}%
                    </div>
                  </div>
                  <p className="mt-4 text-[10px] font-bold uppercase tracking-[0.2em] text-[#f5b942]">Yükleniyor</p>
                  <h3 className="mt-1.5 max-w-[230px] truncate font-display text-[23px] text-white">
                    {file?.name ?? "Videon"}
                  </h3>
                  <p className="mt-1 text-[11.5px] text-white/48">
                    {file ? formatFileSize(file.size) : ""} · güvenli bağlantı
                  </p>
                  <div className="mt-5 h-1 w-40 overflow-hidden rounded-full bg-white/12">
                    <div
                      className="h-full rounded-full bg-[#f5b942] transition-[width] duration-200"
                      style={{ width: `${uploadProgress}%` }}
                    />
                  </div>
                  <button
                    type="button"
                    onClick={handleOpenDialog}
                    className="mt-6 text-[11px] font-semibold text-white/50 underline decoration-white/20 underline-offset-4 transition hover:text-white/80"
                  >
                    Başka bir video seç
                  </button>
                </motion.div>
              )}

              {/* ANALİZ SÜRÜYOR */}
              {screen === "analyzing" && (
                <motion.div
                  key="analyzing"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, transition: { duration: 0.18 } }}
                  className="absolute inset-0 z-30 flex flex-col items-center justify-between px-5 pb-7 pt-[88px] text-center"
                >
                  <div>
                    <p className="text-[10px] font-bold uppercase tracking-[0.22em] text-[#63d8b6]">Analiz sürüyor</p>
                    <h3 className="mt-2 font-display text-[25px] leading-tight text-white">
                      İzleyici videoyu{""}
                      <br />
                      inceliyor
                    </h3>
                  </div>
                  <div className="relative grid h-28 w-28 place-items-center">
                    <motion.span
                      className="absolute inset-0 rounded-full border border-[#63d8b6]/30"
                      animate={reduce ? {} : { rotate: 360 }}
                      transition={reduce ? {} : { duration: 6, repeat: Infinity, ease: "linear" }}
                      style={{ borderStyle: "dashed" }}
                    />
                    <motion.span
                      className="absolute inset-3 rounded-full border border-[#f5b942]/40 border-t-[#f5b942]"
                      animate={reduce ? {} : { rotate: 360 }}
                      transition={reduce ? {} : { duration: 1.5, repeat: Infinity, ease: "linear" }}
                    />
                    <span
                      className="grid h-16 w-16 place-items-center rounded-full bg-white/[0.06] font-display text-[22px] text-white backdrop-blur-md tabular-nums"
                    >
                      {Math.round(analysisProgress)}%
                    </span>
                  </div>
                  <div className="w-full">
                    <AnimatePresence mode="wait" initial={false}>
                      <motion.p
                        key={activeStage?.id ?? "stage"}
                        initial={{ opacity: 0, y: 5 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -5 }}
                        transition={{ duration: 0.18 }}
                        className="min-h-[34px] text-[12.5px] font-semibold leading-snug text-white/85"
                      >
                        {activeStage?.label ?? "Hazırlanıyor"}
                      </motion.p>
                    </AnimatePresence>
                    <p className="mt-1 text-[10.5px] leading-relaxed text-white/42">
                      Aşamaları sağdaki panelden takip edebilirsin.
                    </p>
                  </div>
                </motion.div>
              )}

              {/* HATA */}
              {screen === "error" && (
                <motion.div
                  key="error"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  className="absolute inset-0 z-30 flex flex-col items-center justify-center bg-[#0a090c]/86 px-6 text-center backdrop-blur-md"
                >
                  <div className="grid h-14 w-14 place-items-center rounded-2xl border border-[#ff7a6d]/25 bg-[#ff7a6d]/10 text-[#ff9a8f]">
                    <AlertTriangle size={24} strokeWidth={1.8} />
                  </div>
                  <h3 className="mt-4 font-display text-[25px] leading-tight text-white">Bu videoyu işleyemedik</h3>
                  <p className="mt-2 max-w-[230px] text-[12px] leading-relaxed text-white/55">
                    {error?.message ?? "Analiz sırasında beklenmeyen bir sorun oluştu."}
                  </p>
                  <button
                    type="button"
                    onClick={handleOpenDialog}
                    className="mt-5 inline-flex items-center gap-2 rounded-full bg-white px-5 py-2.5 text-[12px] font-extrabold text-[#14110f] transition hover:bg-[#f5efe4]"
                  >
                    Başka video dene
                    <ArrowUpRight size={14} strokeWidth={2.4} />
                  </button>
                </motion.div>
              )}

              {/* HAZIR: başlat */}
              {isReady && playback.phase === "idle" && (
                <motion.div
                  key="ready"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0, transition: { duration: 0.16 } }}
                  className="absolute inset-0 z-20 flex flex-col items-center justify-end bg-gradient-to-b from-[#08090b]/25 via-transparent to-[#08090b]/86 px-5 pb-10 text-center"
                >
                  <div className="mb-auto mt-[42%] flex flex-col items-center">
                    <motion.button
                      type="button"
                      onClick={onTogglePlay}
                      aria-label="İzleyiciyi başlat"
                      className="group relative grid h-[72px] w-[72px] place-items-center rounded-full border border-white/20 bg-[#f5b942] text-[#1b140c] shadow-[0_20px_60px_rgba(245,185,66,0.35)] transition hover:scale-[1.04] hover:bg-[#ffcb68] active:scale-[0.97]"
                      whileTap={{ scale: 0.95 }}
                    >
                      <motion.span
                        className="absolute inset-0 rounded-full border border-[#f5b942]/50"
                        animate={reduce ? {} : { scale: [1, 1.45], opacity: [0.7, 0] }}
                        transition={reduce ? {} : { duration: 2, repeat: Infinity, ease: "easeOut" }}
                      />
                      <Play size={26} fill="currentColor" strokeWidth={0} className="ml-1" />
                    </motion.button>
                    <p className="mt-4 text-[10px] font-bold uppercase tracking-[0.22em] text-white/46">
                      {result.demo ? "Örnek senaryo" : "Tahmini izleyici"}
                    </p>
                    <h3 className="mt-1.5 font-display text-[27px] leading-none text-white">İzleyiciyi başlat</h3>
                    <p className="mt-2 max-w-[224px] text-[11.5px] leading-relaxed text-white/55">
                      {result.demo
                        ? result.notes[0]
                        : "İzleyici videoyu baştan izler; ilgi eşiğin altına iki saniye üst üste düşerse kaydırır."}
                    </p>
                  </div>
                  <div className="pointer-events-none flex items-center gap-2 rounded-full border border-white/10 bg-black/35 px-3 py-1.5 text-[10.5px] text-white/60 backdrop-blur-md">
                    <span className="h-1.5 w-1.5 rounded-full" style={{ background: scoreTone(result.score.value) }} />
                    Genel puan {result.score.value ?? "—"} · {result.score.label}
                  </div>
                </motion.div>
              )}

              {/* KAYDIRDI */}
              {isReady && result && playback.phase === "skipped" && skipSecond !== null && (
                <motion.div
                  key="skipped"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0, transition: { duration: 0.16 } }}
                  className="absolute inset-0 z-30 flex items-end bg-gradient-to-b from-[#09090c]/20 via-[#09090c]/50 to-[#09090c]/94 px-3.5 pb-5"
                >
                  <motion.div
                    initial={{ y: 26, opacity: 0, scale: 0.97 }}
                    animate={{ y: 0, opacity: 1, scale: 1 }}
                    transition={{ type: "spring", stiffness: 250, damping: 24 }}
                    className="w-full rounded-[26px] border border-white/12 bg-[#121218]/94 p-4.5 shadow-[0_24px_70px_rgba(0,0,0,0.55)] backdrop-blur-2xl"
                    style={{ padding: "18px" }}
                    role="alert"
                  >
                    <div className="flex items-center gap-2 text-[10px] font-extrabold uppercase tracking-[0.18em] text-[#ff9a8f]">
                      <SkipForward size={14} strokeWidth={2.6} />
                      İzleyici kaydırdı
                    </div>
                    <h3 className="mt-2 font-display text-[27px] leading-none text-white">
                      {skipSecond}. saniyede geçti
                    </h3>
                    <p className="mt-2 text-[11.5px] leading-relaxed text-white/62">{skipReason}</p>
                    <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[10.5px]">
                      <span
                        className="rounded-full border px-2 py-1 font-bold tabular-nums"
                        style={{
                          borderColor: `${scoreTone(skipPoint?.score ?? null)}44`,
                          color: scoreTone(skipPoint?.score ?? null),
                          background: `${scoreTone(skipPoint?.score ?? null)}12`,
                        }}
                      >
                        {skipSecond}. saniye · ilgi {skipPoint?.score ?? "—"}/100
                      </span>
                      <span className="rounded-full border border-white/10 bg-white/[0.04] px-2 py-1 text-white/55 tabular-nums">
                        eşik {threshold} · 2 sn üst üste
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={onRewatch}
                      className="mt-4 flex w-full items-center justify-center gap-2 rounded-full bg-[#f5b942] px-4 py-3 text-[12.5px] font-extrabold text-[#1b140c] transition hover:bg-[#ffcb68] active:scale-[0.985]"
                    >
                      <RotateCcw size={15} strokeWidth={2.6} />
                      Yine de izle
                    </button>
                  </motion.div>
                </motion.div>
              )}

              {/* SON */}
              {isReady && result && playback.phase === "ended" && (
                <motion.div
                  key="ended"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0, transition: { duration: 0.16 } }}
                  className="absolute inset-0 z-30 flex items-end bg-gradient-to-b from-[#09090c]/25 via-[#09090c]/55 to-[#09090c]/94 px-3.5 pb-5"
                >
                  <motion.div
                    initial={{ y: 26, opacity: 0, scale: 0.97 }}
                    animate={{ y: 0, opacity: 1, scale: 1 }}
                    transition={{ type: "spring", stiffness: 240, damping: 24 }}
                    className="relative w-full rounded-[26px] border border-white/12 bg-[#121218]/94 shadow-[0_24px_70px_rgba(0,0,0,0.55)] backdrop-blur-2xl"
                    style={{ padding: "18px" }}
                    role="status"
                  >
                    {playback.liked && <LikeBurst reduce={reduce} />}
                    <div className="mt-3 flex items-center gap-2 text-[10px] font-extrabold uppercase tracking-[0.18em]" style={{ color: playback.liked ? "#ff9a8f" : "#f5b942" }}>
                      {playback.liked ? <Heart size={14} fill="currentColor" strokeWidth={0} /> : <Play size={13} fill="currentColor" strokeWidth={0} />}
                      {playback.liked ? "Beğendi" : "Tamamlandı"}
                    </div>
                    <h3 className="mt-2 font-display text-[27px] leading-none text-white">Sonuna kadar izledi</h3>
                    <p className="mt-2 text-[11.5px] leading-relaxed text-white/62">
                      {playback.liked
                        ? "İzleyici videoyu sonuna kadar izledi ve beğendi."
                        : "Kaydırdıktan sonra “yine de izle” dedin ve sonuna kadar gittin. Beğeni oluşmadı."}
                    </p>
                    <button
                      type="button"
                      onClick={onRestart}
                      className="mt-4 flex w-full items-center justify-center gap-2 rounded-full bg-white/10 px-4 py-3 text-[12px] font-extrabold text-white transition hover:bg-white/16 active:scale-[0.985]"
                    >
                      <RotateCcw size={15} strokeWidth={2.4} />
                      Baştan izle
                    </button>
                  </motion.div>
                </motion.div>
              )}
            </AnimatePresence>

            {/* Duraklatıldı göstergesi */}
            {isReady && playback.phase === "paused" && currentTime > 0 && (
              <div className="pointer-events-none absolute inset-0 z-[9] grid place-items-center bg-black/18" aria-hidden>
                <span className="grid h-14 w-14 place-items-center rounded-full border border-white/20 bg-black/45 text-white backdrop-blur-md">
                  <Play size={20} fill="currentColor" strokeWidth={0} className="ml-0.5" />
                </span>
              </div>
            )}
          </div>
        </div>

        {/* Alt bilgi çubuğu */}
        <div className="mt-4 flex w-full max-w-[340px] items-center justify-between gap-3 px-1 text-[10.5px] text-white/38">
          <span className="flex items-center gap-1.5">
            {isReady && playback.phase === "playing" ? (
              <>
                <Pause size={12} /> Duraklatmak için ekrana dokun
              </>
            ) : isReady && playback.phase === "idle" ? (
              "Başlat düğmesine dokun"
            ) : isReady && playback.phase === "paused" ? (
              "Kaldığın yerden devam et"
            ) : playback.phase === "skipped" ? (
              "Kaydırma noktasında durdu"
            ) : playback.phase === "ended" ? (
              "İzleme tamamlandı"
            ) : (
              "Videon yüklenince izleyici başlar"
            )}
          </span>
          <span className="hidden shrink-0 items-center gap-1 sm:flex">
            <span className="h-1 w-1 rounded-full bg-[#f5b942]" /> dikey · 9:16
          </span>
        </div>
      </div>

      <input
        ref={fileInputRef}
        id={inputId}
        type="file"
        accept={["video/mp4", "video/quicktime", "video/webm", "video/x-matroska", "video/x-m4v", ...ACCEPTED_EXTENSIONS].join(",")}
        className="sr-only"
        onChange={(event) => {
          const picked = event.target.files?.[0];
          if (picked) onFile(picked);
          event.target.value = "";
        }}
      />
      {notice && screen !== "idle" && (
        <p role="alert" className="mt-3 rounded-xl border border-[#ff7a6d]/25 bg-[#ff7a6d]/10 px-3 py-2 text-center text-[11px] text-[#ffb4aa]">
          {notice}
        </p>
      )}
    </section>
  );
}
