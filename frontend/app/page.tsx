"use client";

import {
  CircleAlert,
  KeyRound,
  Plus,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { PhoneStage } from "@/components/phone-stage";
import { ReportPanel } from "@/components/report-panel";
import { SettingsDialog } from "@/components/settings-dialog";
import { Timeline } from "@/components/timeline";
import { ViewerPanel } from "@/components/viewer-panel";
import {
  ApiRequestError,
  clientFileProblem,
  fetchAnalysisJob,
  requestAiCommentary,
  uploadAnalysis,
} from "@/lib/api";
import { cloneDemoResult, DEMO_VIDEO_URL, type DemoVariant } from "@/lib/demo";
import { clamp } from "@/lib/format";
import {
  DEFAULT_THRESHOLD,
  THRESHOLD_MAX,
  THRESHOLD_MIN,
  computeSkipSecond,
  deriveState,
  interestPointAt,
  predictedRetention,
} from "@/lib/interest";
import { PROVIDER_INFO } from "@/lib/providers";
import type {
  AnalysisJob,
  AnalysisResult,
  ApiError,
  AppScreen,
  CharacterState,
  Credentials,
  Issue,
  ProviderId,
  StageInfo,
} from "@/lib/types";
import { useViewerPlayback } from "@/lib/use-viewer-playback";

const MemoReportPanel = memo(ReportPanel);
const MemoTimeline = memo(Timeline);

const CREDENTIALS_STORAGE_KEY = "short-analiz.credentials.v1";
const PROVIDER_IDS: ProviderId[] = ["openai", "anthropic", "google"];

/** Sunucudaki aşama kimlikleriyle aynı sıra; yükleme sırasında iskelet liste olarak kullanılır. */
const PIPELINE_STAGES: Array<{ id: string; label: string }> = [
  { id: "probe", label: "Video bilgisi okunuyor (FFprobe)" },
  { id: "audio_extract", label: "Ses parçası ayrılıyor (FFmpeg)" },
  { id: "transcribe", label: "Konuşma yazıya dökülüyor (faster-whisper)" },
  { id: "scene", label: "Sahne kesmeleri bulunuyor (PySceneDetect)" },
  { id: "ocr", label: "Ekrandaki yazılar okunuyor (PaddleOCR)" },
  { id: "audio_metrics", label: "Ses, sessizlik ve konuşma hızı ölçülüyor" },
  { id: "subtitle_metrics", label: "Altyazı gecikmesi, hızı ve yazımı ölçülüyor" },
  { id: "synthesize", label: "Görüntü, kanca ve ilgi eğrisi hesaplanıyor" },
  { id: "ai", label: "Yapay zeka yorumu hazırlanıyor" },
  { id: "finalize", label: "Rapor ve öncelikli düzeltmeler tamamlanıyor" },
];

const PENDING_STAGES: StageInfo[] = PIPELINE_STAGES.map((stage) => ({
  id: stage.id,
  label: stage.label,
  status: "pending",
  detail: null,
  progress: null,
}));

const ANALYZING_SKELETON: StageInfo[] = PIPELINE_STAGES.map((stage, index) => ({
  id: stage.id,
  label: stage.label,
  status: index === 0 ? "running" : "pending",
  detail: index === 0 ? "Analiz başlatılıyor" : null,
  progress: null,
}));

function readCredentials(): Credentials | null {
  try {
    const raw = window.sessionStorage.getItem(CREDENTIALS_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<Credentials> | null;
    if (
      !parsed ||
      typeof parsed.key !== "string" ||
      typeof parsed.model !== "string" ||
      !parsed.key.trim() ||
      !parsed.model.trim() ||
      !PROVIDER_IDS.includes(parsed.provider as ProviderId)
    ) {
      return null;
    }
    return {
      provider: parsed.provider as ProviderId,
      key: parsed.key,
      model: parsed.model,
      modelLabel: typeof parsed.modelLabel === "string" ? parsed.modelLabel : undefined,
    };
  } catch {
    return null;
  }
}

function writeCredentials(credentials: Credentials | null): void {
  try {
    if (!credentials) {
      window.sessionStorage.removeItem(CREDENTIALS_STORAGE_KEY);
      return;
    }
    // Yalnızca bu tarayıcı sekmesinin oturumunda tutulur; localStorage'a veya sunucuya yazılmaz.
    window.sessionStorage.setItem(CREDENTIALS_STORAGE_KEY, JSON.stringify(credentials));
  } catch {
    // Depolama kapalıysa anahtar yine de bu sayfanın belleğinde kullanılabilir.
  }
}

function errorFromUnknown(error: unknown): ApiError {
  if (error instanceof ApiRequestError) return error.error;
  return {
    code: "unexpected_error",
    title: "Beklenmeyen bir sorun oluştu",
    message: "İşlem sırasında beklenmeyen bir hata meydana geldi.",
    hint: "Birkaç saniye sonra tekrar denemek genellikle yeterlidir.",
  };
}

export default function HomePage() {
  const [screen, setScreen] = useState<AppScreen>("idle");
  const [file, setFile] = useState<File | null>(null);
  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [job, setJob] = useState<AnalysisJob | null>(null);
  const [stages, setStages] = useState<StageInfo[]>([]);
  const [error, setError] = useState<ApiError | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [sessionKey, setSessionKey] = useState<string | null>(null);
  const [demoVariant, setDemoVariant] = useState<DemoVariant>("skip");

  const [threshold, setThreshold] = useState(DEFAULT_THRESHOLD);
  const [selectedIssueId, setSelectedIssueId] = useState<string | null>(null);

  const [credentials, setCredentials] = useState<Credentials | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [aiRetrying, setAiRetrying] = useState(false);
  const [aiRequestError, setAiRequestError] = useState<ApiError | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const objectUrlRef = useRef<string | null>(null);
  const uploadGenRef = useRef(0);
  const pollGenRef = useRef(0);
  const pollTimerRef = useRef<number | null>(null);

  // Anahtar yalnızca tarayıcı oturumundan okunur (sunucu tarafında hiçbir yerde saklanmaz).
  useEffect(() => {
    const stored = readCredentials();
    if (stored) setCredentials(stored);
  }, []);

  const stopPolling = useCallback(() => {
    pollGenRef.current += 1;
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const revokeObjectUrl = useCallback(() => {
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = null;
    }
  }, []);

  useEffect(
    () => () => {
      pollGenRef.current += 1;
      uploadGenRef.current += 1;
      if (pollTimerRef.current !== null) window.clearTimeout(pollTimerRef.current);
      if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
    },
    [],
  );

  const startPolling = useCallback(
    (id: string) => {
      stopPolling();
      const generation = pollGenRef.current;
      let failures = 0;

      const tick = async () => {
        if (pollGenRef.current !== generation) return;
        try {
          const next = await fetchAnalysisJob(id);
          if (pollGenRef.current !== generation) return;
          failures = 0;
          setJob(next);
          if (next.stages.length > 0) setStages(next.stages);

          if (next.status === "done" && next.result) {
            setResult(next.result);
            setSelectedIssueId(null);
            setAiRequestError(null);
            setScreen("ready");
            setSessionKey(`job-${next.id}`);
            return;
          }
          if (next.status === "error") {
            setError(
              next.error ?? {
                code: "analysis_failed",
                title: "Analiz tamamlanamadı",
                message: "Sunucu analizi tamamlayamadı.",
                hint: "Videoyu kontrol edip tekrar deneyebilirsin.",
              },
            );
            setScreen("error");
            return;
          }
          pollTimerRef.current = window.setTimeout(tick, 900);
        } catch {
          if (pollGenRef.current !== generation) return;
          failures += 1;
          if (failures >= 4) {
            setError({
              code: "poll_failed",
              title: "Analiz takibi koptu",
              message: "Analiz sürerken sunucuya ulaşılamadı.",
              hint: "Servislerin çalıştığını kontrol edip videoyu yeniden yükleyebilirsin.",
            });
            setScreen("error");
            return;
          }
          pollTimerRef.current = window.setTimeout(tick, 1100 * failures);
        }
      };

      pollTimerRef.current = window.setTimeout(tick, 650);
    },
    [stopPolling],
  );

  const handleFile = useCallback(
    (picked: File) => {
      const problem = clientFileProblem(picked);
      if (problem) {
        setNotice(problem);
        return;
      }
      setNotice(null);
      stopPolling();
      revokeObjectUrl();
      const generation = ++uploadGenRef.current;

      const url = URL.createObjectURL(picked);
      objectUrlRef.current = url;
      setFile(picked);
      setVideoUrl(url);
      setResult(null);
      setJob(null);
      setStages([]);
      setError(null);
      setAiRequestError(null);
      setAiRetrying(false);
      setSelectedIssueId(null);
      setUploadProgress(0);
      setScreen("uploading");
      setSessionKey(`upload-${Date.now()}`);

      const activeCredentials =
        credentials && credentials.key.trim() && credentials.model.trim() ? credentials : null;

      uploadAnalysis(picked, activeCredentials, (percent) => {
        if (uploadGenRef.current !== generation) return;
        setUploadProgress(Math.min(100, percent));
      })
        .then((created) => {
          if (uploadGenRef.current !== generation) return;
          setUploadProgress(100);
          setJob(created);
          setStages(created.stages ?? []);
          setScreen("analyzing");
          startPolling(created.id);
        })
        .catch((uploadError) => {
          if (uploadGenRef.current !== generation) return;
          setError(errorFromUnknown(uploadError));
          setScreen("error");
        });
    },
    [credentials, revokeObjectUrl, startPolling, stopPolling],
  );

  const startDemo = useCallback(
    (variant: DemoVariant) => {
      stopPolling();
      uploadGenRef.current += 1;
      revokeObjectUrl();
      setNotice(null);
      setFile(null);
      setJob(null);
      setStages([]);
      setError(null);
      setAiRequestError(null);
      setAiRetrying(false);
      setSelectedIssueId(null);
      setUploadProgress(0);
      setDemoVariant(variant);
      setVideoUrl(DEMO_VIDEO_URL);
      setResult(cloneDemoResult(variant));
      setScreen("ready");
      setSessionKey(`demo-${variant}-${Date.now()}`);
    },
    [revokeObjectUrl, stopPolling],
  );

  const duration = result?.duration ?? 0;
  const skipSecond = useMemo(
    () => (result ? computeSkipSecond(result.interest_curve, threshold) : null),
    [result, threshold],
  );
  const retention = useMemo(
    () => (result ? predictedRetention(skipSecond, result.duration) : 100),
    [result, skipSecond],
  );

  const { machine, currentTime, play, toggle, seek, rewatch } = useViewerPlayback({
    videoRef,
    sessionKey,
    duration,
    skipSecond,
  });

  const interestPoint = useMemo(
    () => (result ? interestPointAt(result.interest_curve, currentTime) : null),
    [result, currentTime],
  );

  const skipPoint = useMemo(() => {
    if (!result || skipSecond === null) return null;
    return result.interest_curve.find((point) => point.second === skipSecond) ?? interestPointAt(result.interest_curve, skipSecond);
  }, [result, skipSecond]);

  const characterState: CharacterState = useMemo(() => {
    if (screen !== "ready" || !result) {
      return screen === "uploading" || screen === "analyzing" ? "curious" : "waiting";
    }
    if (machine.phase === "idle") return "waiting";
    if (machine.phase === "skipped") return "swiping";
    if (machine.phase === "ended") return machine.liked ? "laughing" : "neutral";
    if (!interestPoint) return "waiting";
    return deriveState(interestPoint.score, interestPoint.second, interestPoint.flags, threshold);
  }, [screen, result, machine.phase, machine.liked, interestPoint, threshold]);

  const uploadStages = useMemo<StageInfo[]>(
    () => [
      {
        id: "upload",
        label: "Video yükleniyor",
        status: "running",
        detail: file ? `${file.name} sunucuya aktarılıyor` : null,
        progress: uploadProgress,
      },
      ...PENDING_STAGES,
    ],
    [file, uploadProgress],
  );

  const displayStages = useMemo<StageInfo[]>(() => {
    if (screen === "uploading") return uploadStages;
    if (screen === "analyzing") return stages.length > 0 ? stages : ANALYZING_SKELETON;
    return stages;
  }, [screen, uploadStages, stages]);

  const activeStage = useMemo(
    () => displayStages.find((stage) => stage.status === "running") ?? null,
    [displayStages],
  );

  const analysisProgress =
    screen === "uploading"
      ? uploadProgress
      : screen === "analyzing"
        ? clamp(job?.progress ?? 0, 0, 100)
        : screen === "ready"
          ? 100
          : 0;

  const handleTogglePlay = useCallback(() => toggle(), [toggle]);
  const handleRewatch = useCallback(() => rewatch(), [rewatch]);
  const handleRestart = useCallback(() => {
    setSelectedIssueId(null);
    play();
  }, [play]);

  const handleSeek = useCallback(
    (time: number) => {
      seek(time);
    },
    [seek],
  );

  const handleThresholdChange = useCallback((value: number) => {
    if (!Number.isFinite(value)) return;
    setThreshold(clamp(Math.round(value), THRESHOLD_MIN, THRESHOLD_MAX));
  }, []);

  const handleSelectIssue = useCallback(
    (issue: Issue) => {
      setSelectedIssueId(issue.id);
      seek(issue.start + 0.01);
    },
    [seek],
  );

  const handleRetryUpload = useCallback(() => {
    if (file) handleFile(file);
  }, [file, handleFile]);

  const handleChooseAnother = useCallback(() => {
    fileInputRef.current?.click();
  }, []);

  const handleOpenSettings = useCallback(() => setSettingsOpen(true), []);
  const handleCloseSettings = useCallback(() => setSettingsOpen(false), []);

  const handleSaveCredentials = useCallback((next: Credentials | null) => {
    setCredentials(next);
    setAiRequestError(null);
    try {
      writeCredentials(next);
    } catch {
      // yoksay
    }
  }, []);

  const handleRequestAi = useCallback(async () => {
    if (!credentials || !job || !result || result.demo || aiRetrying) return;
    if (!credentials.key.trim() || !credentials.model.trim()) {
      handleOpenSettings();
      return;
    }
    setAiRetrying(true);
    setAiRequestError(null);
    try {
      const updated = await requestAiCommentary(job.id, credentials);
      setJob(updated);
      if (updated.status === "error" && updated.error) {
        setAiRequestError(updated.error);
      }
      if (updated.result) {
        setResult(updated.result);
        if (updated.result.ai.status === "error") {
          setAiRequestError(
            updated.error ?? {
              code: "ai_error",
              title: "Yapay zeka yorumu oluşturulamadı",
              message: updated.result.ai.detail ?? "Sağlayıcı isteği başarısız oldu.",
              hint: "Sağlayıcıyı veya modeli değiştirip tekrar deneyebilirsin.",
            },
          );
        }
      } else if (updated.status === "error") {
        setAiRequestError(updated.error);
      }
    } catch (requestError) {
      setAiRequestError(errorFromUnknown(requestError));
    } finally {
      setAiRetrying(false);
    }
  }, [aiRetrying, credentials, handleOpenSettings, job, result]);

  const handleSwitchDemo = useCallback(
    (variant: DemoVariant) => {
      if (variant === demoVariant) return;
      startDemo(variant);
    },
    [demoVariant, startDemo],
  );

  const handleStartDemo = useCallback(
    (variant: DemoVariant) => {
      startDemo(variant);
    },
    [startDemo],
  );

  const hasCredentials = Boolean(credentials && credentials.key.trim() && credentials.model.trim());
  const isDemo = Boolean(result?.demo);
  const headerProvider = credentials ? PROVIDER_INFO[credentials.provider] : null;

  return (
    <div className="relative z-[2] flex min-h-screen flex-col">
      <header className="mx-auto flex w-full max-w-[1400px] items-center justify-between gap-3 px-4 pb-3 pt-5 sm:px-6 sm:pb-4">
        <a
          href="#top"
          className="group inline-flex items-center gap-2.5 rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#f5b942]/60"
          aria-label="short analiz ana sayfa"
        >
          <span className="relative grid h-9 w-9 shrink-0 place-items-center rounded-[13px] border border-white/12 bg-gradient-to-br from-[#22232b] to-[#0b0c10] shadow-[inset_0_1px_0_rgba(255,255,255,0.1),0_8px_20px_rgba(0,0,0,0.45)]">
            <svg viewBox="0 0 36 36" className="h-6 w-6" aria-hidden>
              <defs>
                <linearGradient id="mark-line" x1="0" y1="1" x2="1" y2="0">
                  <stop offset="0%" stopColor="#63d8b6" />
                  <stop offset="52%" stopColor="#f5b942" />
                  <stop offset="100%" stopColor="#ff7a59" />
                </linearGradient>
              </defs>
              <path
                d="M5 24 C 10 17, 12.5 12, 16.5 16 S 21.5 26, 25 19 S 29.5 12.5, 31.5 11.5"
                fill="none"
                stroke="url(#mark-line)"
                strokeWidth="3.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <circle cx="25" cy="19" r="2.6" fill="#0b0c10" stroke="#fff" strokeWidth="1.8" />
            </svg>
          </span>
          <span className="flex flex-col leading-none">
            <span className="text-[16px] font-extrabold tracking-[-0.03em] text-white">
              short<span className="font-display text-[19px] font-normal italic text-[#f5b942]"> analiz</span>
            </span>
            <span className="mt-1 text-[9px] font-bold uppercase tracking-[0.2em] text-white/34">
              izleyici gözüyle
            </span>
          </span>
        </a>

        <div className="flex items-center gap-2">
          {isDemo && (
            <span className="hidden rounded-full border border-[#f5b942]/22 bg-[#f5b942]/[0.08] px-2.5 py-1.5 text-[10px] font-bold uppercase tracking-[0.12em] text-[#f5c66c] sm:inline-flex">
              örnek veri
            </span>
          )}
          {screen !== "idle" && screen !== "uploading" && (
            <button
              type="button"
              onClick={handleChooseAnother}
              className="hidden items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.04] px-3.5 py-2 text-[11.5px] font-bold text-white/78 transition hover:bg-white/[0.09] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/50 sm:inline-flex"
            >
              <Plus size={13} strokeWidth={2.6} />
              Yeni video
            </button>
          )}
          <button
            type="button"
            onClick={handleOpenSettings}
            className={`inline-flex max-w-[210px] items-center gap-1.5 rounded-full border px-3.5 py-2 text-[11.5px] font-bold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#f5b942]/60 ${
              hasCredentials
                ? "border-[#63d8b6]/25 bg-[#63d8b6]/[0.08] text-[#9bead3] hover:bg-[#63d8b6]/[0.14]"
                : "border-white/10 bg-white/[0.04] text-white/74 hover:bg-white/[0.09] hover:text-white"
            }`}
            aria-label={
              hasCredentials && headerProvider && credentials
                ? `Yapay zeka ayarları: ${headerProvider.label}, ${credentials.modelLabel ?? credentials.model}`
                : "Yapay zeka anahtarı ekle"
            }
          >
            {hasCredentials ? (
              <Sparkles size={13} strokeWidth={2.3} className="shrink-0" />
            ) : (
              <KeyRound size={13} strokeWidth={2.3} className="shrink-0" />
            )}
            <span className="truncate">
              {hasCredentials && headerProvider && credentials
                ? `${headerProvider.label} · ${credentials.modelLabel ?? credentials.model}`
                : "AI anahtarı"}
            </span>
          </button>
        </div>
      </header>

      <main id="top" className="mx-auto w-full max-w-[1400px] flex-1 px-4 pb-10 sm:px-6">
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-[260px_minmax(0,400px)_minmax(0,480px)] xl:justify-center xl:gap-x-6 xl:[grid-template-areas:'character_phone_report'_'timeline_timeline_timeline']">
          <section
            aria-label="İzleyici durumu"
            className="order-2 mx-auto w-full max-w-[420px] xl:order-none xl:[grid-area:character] xl:sticky xl:top-5 xl:mx-0 xl:max-w-none xl:self-start"
          >
            <ViewerPanel
              characterState={characterState}
              screen={screen}
              phase={machine.phase}
              liked={machine.liked}
              point={interestPoint}
              threshold={threshold}
              skipSecond={skipSecond}
              isDemo={isDemo}
            />
          </section>

          <section className="order-1 min-w-0 xl:order-none xl:[grid-area:phone] xl:justify-self-center">
            <PhoneStage
              screen={screen}
              videoUrl={videoUrl}
              videoRef={videoRef}
              file={file}
              result={result}
              currentTime={currentTime}
              interestPoint={interestPoint}
              characterState={characterState}
              playback={machine}
              skipSecond={skipSecond}
              skipPoint={skipPoint}
              threshold={threshold}
              activeStage={activeStage}
              analysisProgress={analysisProgress}
              uploadProgress={uploadProgress}
              notice={notice}
              error={error}
              onFile={handleFile}
              onTogglePlay={handleTogglePlay}
              onRewatch={handleRewatch}
              onRestart={handleRestart}
              fileInputRef={fileInputRef}
            />
          </section>

          <section className="order-4 min-w-0 xl:order-none xl:[grid-area:report]">
            <MemoReportPanel
              screen={screen}
              result={result}
              stages={displayStages}
              progress={analysisProgress}
              error={error}
              file={file}
              selectedIssueId={selectedIssueId}
              onSelectIssue={handleSelectIssue}
              onRetryUpload={handleRetryUpload}
              onChooseAnother={handleChooseAnother}
              onStartDemo={handleStartDemo}
              onOpenSettings={handleOpenSettings}
              hasCredentials={hasCredentials}
              aiRetrying={aiRetrying}
              aiRequestError={aiRequestError}
              onRequestAi={handleRequestAi}
              demoVariant={demoVariant}
              onSwitchDemo={handleSwitchDemo}
              threshold={threshold}
              skipSecond={skipSecond}
              retention={retention}
            />
          </section>

          <section className="order-3 min-w-0 xl:order-none xl:[grid-area:timeline]">
            <MemoTimeline
              screen={screen}
              result={result}
              currentTime={currentTime}
              threshold={threshold}
              skipSecond={skipSecond}
              selectedIssueId={selectedIssueId}
              skipBypassed={machine.rewatched}
              onSeek={handleSeek}
              onIssueClick={handleSelectIssue}
              onThresholdChange={handleThresholdChange}
            />
          </section>
        </div>
      </main>

      <footer className="mx-auto w-full max-w-[1400px] px-4 pb-6 sm:px-6">
        <div className="flex flex-col items-start justify-between gap-2 border-t border-white/[0.06] pt-4 text-[10.5px] leading-relaxed text-white/34 sm:flex-row sm:items-center">
          <p className="flex items-start gap-1.5">
            <ShieldCheck size={12} strokeWidth={2} className="mt-0.5 shrink-0 text-[#63d8b6]/70" />
            Ölçümler kodla yapılır, yapay zeka yalnızca yorumlar. Sağlayıcı anahtarı sunucuda saklanmaz ve loglanmaz.
          </p>
          <p className="flex items-center gap-1.5">
            <CircleAlert size={11} strokeWidth={2} className="shrink-0 text-white/26" />
            İlgi puanı ve izlenme oranı tahmindir; gerçek izleyici verisi değildir.
          </p>
        </div>
        <p className="mt-2 text-[10px] text-white/24">
          short analiz · dikey kısa video izleyici teşhisi
        </p>
      </footer>

      <SettingsDialog
        open={settingsOpen}
        credentials={credentials}
        onClose={handleCloseSettings}
        onSave={handleSaveCredentials}
      />
    </div>
  );
}
