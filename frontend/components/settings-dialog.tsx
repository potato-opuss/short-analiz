"use client";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  AlertTriangle,
  ArrowUpRight,
  Check,
  Eye,
  EyeOff,
  KeyRound,
  LoaderCircle,
  RefreshCw,
  Search,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  PROVIDER_ACCENTS,
  PROVIDER_INFO,
  PROVIDER_ORDER,
} from "@/lib/providers";
import {
  ApiRequestError,
  fetchProviderModels,
  normalizeApiError,
} from "@/lib/api";
import type { ApiError, Credentials, ModelOption, ProviderId } from "@/lib/types";

interface SettingsDialogProps {
  open: boolean;
  credentials: Credentials | null;
  onClose: () => void;
  onSave: (credentials: Credentials | null) => void;
}

function errorFromUnknown(error: unknown): ApiError {
  if (error instanceof ApiRequestError) return error.error;
  return normalizeApiError(null, 0);
}

export function SettingsDialog({ open, credentials, onClose, onSave }: SettingsDialogProps) {
  const reduce = useReducedMotion() ?? false;
  const [provider, setProvider] = useState<ProviderId>("openai");
  const [key, setKey] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [models, setModels] = useState<ModelOption[]>([]);
  const [modelsFor, setModelsFor] = useState<{ provider: ProviderId; key: string } | null>(null);
  const [model, setModel] = useState("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<ApiError | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const keyInputRef = useRef<HTMLInputElement | null>(null);
  const requestSeq = useRef(0);

  // Modal her açıldığında mevcut oturum bilgisiyle doldur.
  useEffect(() => {
    if (!open) return;
    const initialProvider = credentials?.provider ?? "openai";
    setProvider(initialProvider);
    setKey(credentials?.key ?? "");
    setModel(credentials?.model ?? "");
    setModels([]);
    setModelsFor(null);
    setQuery("");
    setLoadError(null);
    setFormError(null);
    setShowKey(false);
    setLoading(false);
    const timer = window.setTimeout(() => keyInputRef.current?.focus(), 80);
    return () => window.clearTimeout(timer);
  }, [open, credentials]);

  // Escape ile kapat.
  useEffect(() => {
    if (!open) return;
    const handler = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handler);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", handler);
      document.body.style.overflow = previousOverflow;
    };
  }, [open, onClose]);

  const info = PROVIDER_INFO[provider];
  const trimmedKey = key.trim();
  const modelsFresh = modelsFor?.provider === provider && modelsFor?.key === trimmedKey && models.length > 0;

  const loadModels = useCallback(
    async (targetProvider: ProviderId, targetKey: string) => {
      const requestId = ++requestSeq.current;
      setLoading(true);
      setLoadError(null);
      setFormError(null);
      try {
        const { models: fetched } = await fetchProviderModels(targetProvider, targetKey);
        if (requestId !== requestSeq.current) return;
        setModels(fetched);
        setModelsFor({ provider: targetProvider, key: targetKey });
        setModel((current) => {
          if (current && fetched.some((item) => item.id === current)) return current;
          return fetched[0]?.id ?? "";
        });
      } catch (error) {
        if (requestId !== requestSeq.current) return;
        setLoadError(errorFromUnknown(error));
        setModels([]);
        setModelsFor(null);
      } finally {
        if (requestId === requestSeq.current) setLoading(false);
      }
    },
    [],
  );

  const handleProviderChange = (next: ProviderId) => {
    if (next === provider) return;
    requestSeq.current += 1;
    setProvider(next);
    setModel("");
    setModels([]);
    setModelsFor(null);
    setLoadError(null);
    setFormError(null);
    setLoading(false);
  };

  const handleKeyChange = (value: string) => {
    setKey(value);
    setFormError(null);
    if (modelsFor && modelsFor.key !== value.trim()) {
      // Anahtar değiştiyse eski listeden gelen seçim güvenilir değil.
      setModel("");
    }
  };

  const filteredModels = useMemo(() => {
    const q = query.trim().toLocaleLowerCase("tr");
    if (!q) return models;
    return models.filter(
      (item) =>
        item.id.toLocaleLowerCase("tr").includes(q) ||
        item.label.toLocaleLowerCase("tr").includes(q),
    );
  }, [models, query]);

  const selectedModel = models.find((item) => item.id === model) ?? null;

  const handleSave = () => {
    if (!trimmedKey) {
      setFormError("Önce sağlayıcı API anahtarını gir.");
      keyInputRef.current?.focus();
      return;
    }
    if (!model) {
      setFormError(
        modelsFresh
          ? "Listeden bir model seç."
          : "Model seçmek için önce anahtarla model listesini getir.",
      );
      return;
    }
    onSave({
      provider,
      key: trimmedKey,
      model,
      modelLabel: selectedModel?.label ?? model,
    });
    onClose();
  };

  const handleRemove = () => {
    onSave(null);
    onClose();
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          className="fixed inset-0 z-[100] flex items-end justify-center overflow-y-auto p-3 sm:items-center sm:p-6"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0, transition: { duration: 0.16 } }}
          role="dialog"
          aria-modal="true"
          aria-labelledby="settings-title"
        >
          <button
            type="button"
            aria-label="Ayarları kapat"
            onClick={onClose}
            className="fixed inset-0 cursor-default bg-[#040406]/78 backdrop-blur-md"
          />
          <motion.div
            initial={reduce ? { opacity: 0 } : { opacity: 0, y: 26, scale: 0.975 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={reduce ? { opacity: 0 } : { opacity: 0, y: 18, scale: 0.98, transition: { duration: 0.16 } }}
            transition={reduce ? { duration: 0.15 } : { type: "spring", stiffness: 290, damping: 28 }}
            className="dialog-card relative z-10 my-auto w-full max-w-[500px] overflow-hidden rounded-[28px] border border-white/[0.1] bg-[#111218] shadow-[0_40px_120px_rgba(0,0,0,0.65)]"
          >
            <div
              className="pointer-events-none absolute -right-20 -top-24 h-56 w-56 rounded-full opacity-50 blur-3xl"
              style={{ background: `radial-gradient(circle, ${PROVIDER_ACCENTS[provider]}55, transparent 70%)` }}
              aria-hidden
            />

            <div className="relative flex items-start justify-between gap-4 px-5 pb-2 pt-5 sm:px-6 sm:pt-6">
              <div>
                <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-[#f5b942]">Yapay zeka bağlantısı</p>
                <h2 id="settings-title" className="mt-1.5 font-display text-[28px] leading-none text-white">
                  Kendi anahtarınla <span className="italic text-[#f5b942]">yorum al</span>
                </h2>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Kapat"
                className="grid h-9 w-9 shrink-0 place-items-center rounded-full border border-white/10 bg-white/[0.04] text-white/60 transition hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/60"
              >
                <X size={16} strokeWidth={2.2} />
              </button>
            </div>

            <div className="relative max-h-[min(76vh,660px)] overflow-y-auto px-5 pb-5 pt-4 sm:px-6 sm:pb-6">
              <p className="text-[11.5px] leading-relaxed text-white/50">
                Ölçümleri kod yapar. Yapay zeka yalnızca ölçümleri, kareleri ve konuşma dökümünü yorumlar. Anahtarı sen
                sağlarsın; bizde hesap veya gömülü anahtar yoktur.
              </p>

              {/* Sağlayıcı seçimi */}
              <div className="mt-4 grid grid-cols-3 gap-2" role="tablist" aria-label="Sağlayıcı">
                {PROVIDER_ORDER.map((id) => {
                  const item = PROVIDER_INFO[id];
                  const active = provider === id;
                  return (
                    <button
                      key={id}
                      type="button"
                      role="tab"
                      id={`provider-tab-${id}`}
                      aria-selected={active}
                      aria-controls="provider-panel"
                      onClick={() => handleProviderChange(id)}
                      className={`relative flex flex-col items-start gap-1 rounded-2xl border px-3 py-2.5 text-left transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/50 ${
                        active
                          ? "border-white/20 bg-white/[0.08] text-white"
                          : "border-white/[0.07] bg-white/[0.02] text-white/50 hover:border-white/14 hover:text-white/80"
                      }`}
                    >
                      <span className="flex w-full items-center justify-between">
                        <span className="text-[12.5px] font-extrabold">{item.label}</span>
                        <span
                          className="h-2 w-2 rounded-full"
                          style={{
                            background: PROVIDER_ACCENTS[id],
                            opacity: active ? 1 : 0.45,
                            boxShadow: active ? `0 0 10px ${PROVIDER_ACCENTS[id]}` : "none",
                          }}
                        />
                      </span>
                      <span className="text-[9.5px] leading-snug text-white/36">{item.input_summary}</span>
                    </button>
                  );
                })}
              </div>

              <div id="provider-panel" role="tabpanel" aria-labelledby={`provider-tab-${provider}`} className="mt-4 space-y-3.5">
                {/* Anahtar */}
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <label htmlFor="provider-key" className="text-[11px] font-bold text-white/70">
                      {info.label} API anahtarı
                    </label>
                    <a
                      href={info.docs_url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="inline-flex items-center gap-1 text-[10.5px] font-semibold text-[#f5c66c] underline decoration-[#f5c66c]/25 underline-offset-4 transition hover:decoration-[#f5c66c]"
                    >
                      Anahtarını nereden alırım?
                      <ArrowUpRight size={11} strokeWidth={2.4} />
                    </a>
                  </div>
                  <div className="mt-1.5 flex items-stretch gap-2">
                    <div className="relative min-w-0 flex-1">
                      <KeyRound
                        size={15}
                        strokeWidth={2}
                        className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-white/30"
                        aria-hidden
                      />
                      <input
                        ref={keyInputRef}
                        id="provider-key"
                        type={showKey ? "text" : "password"}
                        value={key}
                        onChange={(event) => handleKeyChange(event.target.value)}
                        placeholder={info.key_placeholder}
                        autoComplete="off"
                        autoCapitalize="off"
                        autoCorrect="off"
                        spellCheck={false}
                        className="w-full rounded-xl border border-white/10 bg-black/30 py-2.5 pl-9 pr-10 text-[12.5px] font-medium text-white placeholder:text-white/24 focus:border-[#f5b942]/60 focus:outline-none focus:ring-2 focus:ring-[#f5b942]/20"
                      />
                      <button
                        type="button"
                        onClick={() => setShowKey((value) => !value)}
                        aria-label={showKey ? "Anahtarı gizle" : "Anahtarı göster"}
                        aria-pressed={showKey}
                        className="absolute right-2 top-1/2 grid h-8 w-8 -translate-y-1/2 place-items-center rounded-lg text-white/40 transition hover:bg-white/[0.06] hover:text-white/80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/50"
                      >
                        {showKey ? <EyeOff size={15} strokeWidth={2} /> : <Eye size={15} strokeWidth={2} />}
                      </button>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        if (!trimmedKey) {
                          setFormError("Model listesini getirmek için önce anahtarı gir.");
                          keyInputRef.current?.focus();
                          return;
                        }
                        void loadModels(provider, trimmedKey);
                      }}
                      disabled={loading || !trimmedKey}
                      className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-[#f5b942]/30 bg-[#f5b942]/[0.09] px-3.5 text-[11.5px] font-extrabold text-[#f5c66c] transition hover:bg-[#f5b942]/[0.16] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-45"
                    >
                      {loading ? (
                        <LoaderCircle size={14} className="animate-spin" />
                      ) : modelsFresh ? (
                        <RefreshCw size={13} strokeWidth={2.4} />
                      ) : (
                        <Search size={13} strokeWidth={2.4} />
                      )}
                      {loading ? "Getiriliyor…" : modelsFresh ? "Yenile" : "Modelleri getir"}
                    </button>
                  </div>
                  <p className="mt-1.5 flex items-start gap-1.5 text-[10px] leading-relaxed text-white/36">
                    <ShieldCheck size={12} strokeWidth={2} className="mt-px shrink-0 text-[#63d8b6]/80" />
                    Anahtar yalnızca bu sekmenin belleğinde tutulur; sunucuda saklanmaz ve loglara yazılmaz. Sayfayı
                    kapatınca silinir.
                  </p>
                </div>

                {/* Model seçimi */}
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <label htmlFor="provider-model" className="text-[11px] font-bold text-white/70">
                      Model
                    </label>
                    <span className="text-[10px] text-white/34">
                      {modelsFresh ? `${models.length} model canlı listeden` : "model adı gömülü değil"}
                    </span>
                  </div>

                  {!modelsFresh ? (
                    <div className="mt-1.5 flex items-center gap-2.5 rounded-xl border border-dashed border-white/12 bg-white/[0.018] px-3 py-3 text-[11px] leading-relaxed text-white/44">
                      <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full border border-white/10 bg-white/[0.03] text-white/36">
                        {loading ? <LoaderCircle size={13} className="animate-spin" /> : <KeyRound size={13} strokeWidth={2} />}
                      </span>
                      <span>
                        {loading
                          ? `${info.label} model listesi getiriliyor…`
                          : "Model listesi sağlayıcının API'sinden canlı çekilir. Anahtarı girip “Modelleri getir”e bas."}
                      </span>
                    </div>
                  ) : (
                    <div className="mt-1.5 space-y-2">
                      {models.length > 7 && (
                        <div className="relative">
                          <Search
                            size={13}
                            strokeWidth={2}
                            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-white/30"
                            aria-hidden
                          />
                          <input
                            type="text"
                            value={query}
                            onChange={(event) => setQuery(event.target.value)}
                            placeholder="Model ara…"
                            aria-label="Model ara"
                            className="w-full rounded-xl border border-white/10 bg-black/25 py-2 pl-8 pr-3 text-[11.5px] text-white placeholder:text-white/26 focus:border-white/25 focus:outline-none"
                          />
                        </div>
                      )}
                      <div className="relative">
                        <select
                          id="provider-model"
                          value={model}
                          onChange={(event) => {
                            setModel(event.target.value);
                            setFormError(null);
                          }}
                          size={Math.min(6, Math.max(3, Math.min(6, filteredModels.length)))}
                          className="model-list w-full appearance-none rounded-xl border border-white/10 bg-black/30 px-3 py-1.5 text-[12px] font-semibold text-white focus:border-[#f5b942]/60 focus:outline-none focus:ring-2 focus:ring-[#f5b942]/20"
                        >
                          {filteredModels.map((item) => (
                            <option key={item.id} value={item.id} className="rounded-lg px-2 py-1.5 text-[12px]">
                              {item.label !== item.id ? `${item.label} — ${item.id}` : item.id}
                            </option>
                          ))}
                        </select>
                        {filteredModels.length === 0 && (
                          <p className="mt-2 text-[11px] text-white/40">Aramayla eşleşen model yok.</p>
                        )}
                      </div>
                      <p className="text-[10px] text-white/34">
                        {selectedModel
                          ? `Seçili: ${selectedModel.id}${selectedModel.description ? ` · ${selectedModel.description}` : ""}`
                          : "Listeden bir model seç. Yalnızca sağlayıcının döndürdüğü modeller gösterilir."}
                      </p>
                    </div>
                  )}
                </div>

                {/* Girdi özeti */}
                <div className="flex items-start gap-2.5 rounded-2xl border border-white/[0.07] bg-white/[0.025] px-3.5 py-3">
                  <span
                    className="mt-0.5 h-2 w-2 shrink-0 rounded-full"
                    style={{ background: PROVIDER_ACCENTS[provider] }}
                    aria-hidden
                  />
                  <p className="text-[10.5px] leading-relaxed text-white/46">
                    <span className="font-bold text-white/72">{info.label}</span> bu sağlayıcıya gönderilecek girdi:{" "}
                    {info.input_summary}. Video kareleri ve metin ölçümleri her zaman gönderilir;{" "}
                    {info.supports_native_video
                      ? "sağlayıcı videoyu doğrudan kabul ederse sıkıştırılmış video da eklenir, kabul etmezse karelerle devam edilir."
                      : "sağlayıcı doğrudan video kabul etmediği için kareler ve metin gönderilir."}
                  </p>
                </div>

                {loadError && (
                  <div
                    role="alert"
                    className="flex items-start gap-2.5 rounded-2xl border border-[#ff7a6d]/25 bg-[#ff7a6d]/[0.07] px-3.5 py-3 text-[11px] leading-relaxed text-[#ffb4aa]"
                  >
                    <AlertTriangle size={14} strokeWidth={2.1} className="mt-0.5 shrink-0" />
                    <div>
                      <p className="font-extrabold">{loadError.title}</p>
                      <p className="mt-0.5 text-[#ffb4aa]/80">{loadError.message}</p>
                      {loadError.hint && <p className="mt-1 text-[#ffb4aa]/60">{loadError.hint}</p>}
                    </div>
                  </div>
                )}

                {formError && (
                  <p role="alert" className="rounded-xl border border-[#f5b942]/22 bg-[#f5b942]/[0.06] px-3 py-2 text-[11px] text-[#f2d495]">
                    {formError}
                  </p>
                )}
              </div>
            </div>

            <div className="relative flex flex-wrap items-center justify-between gap-2.5 border-t border-white/[0.07] bg-black/20 px-5 py-4 sm:px-6">
              {credentials ? (
                <button
                  type="button"
                  onClick={handleRemove}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#ff7a6d]/22 bg-[#ff7a6d]/[0.06] px-3 py-2 text-[11px] font-bold text-[#ffab9f] transition hover:bg-[#ff7a6d]/[0.12] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#ff9a8f]"
                >
                  <Trash2 size={13} strokeWidth={2.2} />
                  Kayıtlı anahtarı sil
                </button>
              ) : (
                <span className="text-[10px] text-white/30">İsteğe bağlı · anahtarsız da ölçüm raporu çıkar</span>
              )}
              <div className="ml-auto flex items-center gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-full px-4 py-2 text-[11.5px] font-bold text-white/55 transition hover:bg-white/[0.06] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/50"
                >
                  Vazgeç
                </button>
                <button
                  type="button"
                  onClick={handleSave}
                  disabled={!trimmedKey || !model}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#f5b942] px-4.5 py-2 text-[11.5px] font-extrabold text-[#1b140c] transition hover:bg-[#ffcb68] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#ffcb68]"
                  style={{ paddingInline: "18px" }}
                >
                  <Check size={14} strokeWidth={2.8} />
                  Kaydet ve kullan
                </button>
              </div>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
