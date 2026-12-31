import type {
  AnalysisJob,
  ApiError,
  Credentials,
  ModelOption,
  ProviderId,
} from "./types";

export const MAX_UPLOAD_BYTES = 250 * 1024 * 1024;
export const ACCEPTED_VIDEO_EXTENSIONS = [".mp4", ".mov", ".m4v", ".webm", ".mkv"];

export class ApiRequestError extends Error {
  readonly status: number;
  readonly error: ApiError;

  constructor(error: ApiError, status: number) {
    super(error.message);
    this.name = "ApiRequestError";
    this.status = status;
    this.error = error;
  }
}

const STATUS_DEFAULTS: Record<number, { title: string; message: string; hint: string }> = {
  400: {
    title: "İstek anlaşılamadı",
    message: "Gönderilen bilgilerden biri eksik veya geçersiz.",
    hint: "Seçili sağlayıcı ve modeli kontrol edip tekrar dene.",
  },
  401: {
    title: "API anahtarı kabul edilmedi",
    message: "Sağlayıcı bu anahtarı reddetti.",
    hint: "Anahtarın doğru kopyalandığından ve ilgili sağlayıcıya ait olduğundan emin ol.",
  },
  403: {
    title: "Bu işlem için yetki yok",
    message: "Sağlayıcı bu anahtarla isteği yanıtlamadı.",
    hint: "Hesabının bu modeli kullanma iznini kontrol et.",
  },
  404: {
    title: "Bulunamadı",
    message: "İstenen kayıt veya model bulunamadı.",
    hint: "Model listesini yenilemeyi deneyebilirsin.",
  },
  413: {
    title: "Dosya çok büyük",
    message: "Video izin verilen boyut sınırını aşıyor.",
    hint: "Videoyu kısaltıp veya sıkıştırıp tekrar yükle.",
  },
  422: {
    title: "İstek doğrulanamadı",
    message: "Gönderilen bilgiler beklenen biçimde değil.",
    hint: "Video dosyasını ve seçili ayarları kontrol et.",
  },
  429: {
    title: "İstek sınırına ulaşıldı",
    message: "Sağlayıcı kısa süre içinde çok fazla istek aldı.",
    hint: "Biraz bekleyip tekrar dene veya sağlayıcı kotanı kontrol et.",
  },
  503: {
    title: "Arka uca ulaşılamadı",
    message: "Analiz servisi şu anda yanıt vermiyor.",
    hint: "Servisin çalıştığından emin ol (docker compose up) ve tekrar dene.",
  },
  504: {
    title: "Sağlayıcı zaman aşımına uğradı",
    message: "Sağlayıcı isteği beklenen sürede yanıtlamadı.",
    hint: "Tekrar dene veya daha küçük bir video/model seç.",
  },
};

export function normalizeApiError(data: unknown, status: number): ApiError {
  const fallback = STATUS_DEFAULTS[status] ?? {
    title: status >= 500 ? "Sunucu hatası" : "İstek tamamlanamadı",
    message:
      status >= 500
        ? "İşlem sırasında beklenmeyen bir sunucu hatası oluştu."
        : "İstek tamamlanamadı. Lütfen tekrar dene.",
    hint: status >= 500 ? "Birkaç saniye sonra tekrar denemek genellikle yeterlidir." : "Girdiğin bilgileri kontrol edip tekrar dene.",
  };

  if (data && typeof data === "object") {
    const record = data as Record<string, unknown>;
    const nested = record.error;
    if (nested && typeof nested === "object") {
      const err = nested as Record<string, unknown>;
      return {
        code: typeof err.code === "string" ? err.code : `http_${status}`,
        title: typeof err.title === "string" && err.title.trim() ? err.title : fallback.title,
        message:
          typeof err.message === "string" && err.message.trim()
            ? err.message
            : typeof err.detail === "string" && err.detail.trim()
              ? err.detail
              : fallback.message,
        hint:
          typeof err.hint === "string" && err.hint.trim()
            ? err.hint
            : typeof err.hint === "string"
              ? err.hint
              : fallback.hint,
      };
    }
    if (typeof record.detail === "string" && record.detail.trim()) {
      return {
        code: `http_${status}`,
        title: fallback.title,
        message: record.detail.slice(0, 400),
        hint: fallback.hint,
      };
    }
    if (Array.isArray(record.detail) && record.detail.length > 0) {
      const first = record.detail[0] as Record<string, unknown> | undefined;
      if (first && typeof first.msg === "string") {
        return {
          code: `http_${status}`,
          title: fallback.title,
          message: first.msg,
          hint: fallback.hint,
        };
      }
    }
  }

  return { code: `http_${status}`, title: fallback.title, message: fallback.message, hint: fallback.hint };
}

async function parseJsonSafe(response: Response): Promise<unknown> {
  const text = await response.text().catch(() => "");
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

function networkError(): ApiRequestError {
  return new ApiRequestError(
    {
      code: "backend_unreachable",
      title: "Sunucuya ulaşılamadı",
      message: "Analiz servisine bağlanamadı. İnternet bağlantını ve servisin çalıştığını kontrol et.",
      hint: "Docker Compose ile açtıysan terminalde servislerin ayakta olduğundan emin ol.",
    },
    0,
  );
}

export async function fetchProviderModels(
  provider: ProviderId,
  key: string,
): Promise<{ models: ModelOption[]; provider: ProviderId }> {
  let response: Response;
  try {
    response = await fetch(`/api/providers/${provider}/models`, {
      headers: { "X-Provider-Key": key },
      cache: "no-store",
    });
  } catch {
    throw networkError();
  }
  const data = await parseJsonSafe(response);
  if (!response.ok) {
    throw new ApiRequestError(normalizeApiError(data, response.status), response.status);
  }
  const record = data as { models?: unknown } | null;
  const rawModels = Array.isArray(record?.models) ? record.models : [];
  const models: ModelOption[] = rawModels
    .filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === "object")
    .filter((item) => typeof item.id === "string" && item.id.length > 0)
    .map((item) => ({
      id: item.id as string,
      label: typeof item.label === "string" && item.label.trim() ? item.label : (item.id as string),
      description:
        typeof item.description === "string" && item.description.trim()
          ? item.description
          : null,
    }));
  return { models, provider };
}

export function uploadAnalysis(
  file: File,
  credentials: Credentials | null,
  onProgress: (percent: number) => void,
): Promise<AnalysisJob> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const form = new FormData();
    form.append("video", file, file.name);
    form.append("provider", credentials?.model ? credentials.provider : "");
    form.append("model", credentials?.model ?? "");

    xhr.open("POST", "/api/analyses");
    xhr.responseType = "text";
    xhr.timeout = 0;

    if (credentials?.key && credentials.model) {
      // Anahtar yalnızca istek başlığında taşınır; URL'e veya forma yazılmaz.
      xhr.setRequestHeader("X-Provider-Key", credentials.key);
    }

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) {
        onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)));
      }
    };
    xhr.upload.onload = () => onProgress(100);

    const failWith = (status: number, payload: unknown) => {
      reject(new ApiRequestError(normalizeApiError(payload, status), status));
    };

    xhr.onload = () => {
      let payload: unknown = null;
      try {
        payload = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        payload = null;
      }
      if (xhr.status >= 200 && xhr.status < 300 && payload) {
        resolve(payload as AnalysisJob);
      } else {
        failWith(xhr.status || 500, payload);
      }
    };
    xhr.onerror = () => reject(networkError());
    xhr.ontimeout = () =>
      reject(
        new ApiRequestError(
          {
            code: "upload_timeout",
            title: "Yükleme zaman aşımına uğradı",
            message: "Video beklenen sürede yüklenemedi.",
            hint: "Bağlantını kontrol edip tekrar dene.",
          },
          0,
        ),
      );
    xhr.onabort = () =>
      reject(
        new ApiRequestError(
          {
            code: "upload_aborted",
            title: "Yükleme iptal edildi",
            message: "Video yüklemesi tamamlanmadan durduruldu.",
            hint: "Tekrar deneyebilirsin.",
          },
          0,
        ),
      );

    xhr.send(form);
  });
}

export async function fetchAnalysisJob(id: string): Promise<AnalysisJob> {
  let response: Response;
  try {
    response = await fetch(`/api/analyses/${encodeURIComponent(id)}`, { cache: "no-store" });
  } catch {
    throw networkError();
  }
  const data = await parseJsonSafe(response);
  if (!response.ok) {
    throw new ApiRequestError(normalizeApiError(data, response.status), response.status);
  }
  return data as AnalysisJob;
}

export async function requestAiCommentary(
  id: string,
  credentials: Credentials,
): Promise<AnalysisJob> {
  let response: Response;
  try {
    response = await fetch(`/api/analyses/${encodeURIComponent(id)}/commentary`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Provider-Key": credentials.key,
      },
      body: JSON.stringify({ provider: credentials.provider, model: credentials.model }),
      cache: "no-store",
    });
  } catch {
    throw networkError();
  }
  const data = await parseJsonSafe(response);
  if (!response.ok) {
    throw new ApiRequestError(normalizeApiError(data, response.status), response.status);
  }
  return data as AnalysisJob;
}

export function clientFileProblem(file: File): string | null {
  const name = file.name.toLowerCase();
  if (!ACCEPTED_VIDEO_EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return "Bu dosya türü desteklenmiyor. MP4, MOV, M4V, WEBM veya MKV seç.";
  }
  if (file.size === 0) return "Seçilen dosya boş görünüyor. Başka bir video seç.";
  if (file.size > MAX_UPLOAD_BYTES) {
    return `Video çok büyük (${(file.size / (1024 * 1024)).toFixed(0)} MB). En fazla 250 MB yükleyebilirsin.`;
  }
  return null;
}
