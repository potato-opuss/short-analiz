import type { ProviderId, ProviderInfo } from "./types";

/**
 * Sağlayıcıların yalnızca bağlantı bilgileri burada tutulur.
 * Model adları API'den canlı çekilir; bu dosyada veya başka bir yerde gömülü değildir.
 */
export const PROVIDER_INFO: Record<ProviderId, ProviderInfo> = {
  openai: {
    id: "openai",
    label: "OpenAI",
    key_placeholder: "sk-…",
    docs_url: "https://platform.openai.com/api-keys",
    supports_native_video: false,
    input_summary: "Kareler + metin",
  },
  anthropic: {
    id: "anthropic",
    label: "Anthropic",
    key_placeholder: "sk-ant-…",
    docs_url: "https://console.anthropic.com/settings/keys",
    supports_native_video: false,
    input_summary: "Kareler + metin",
  },
  google: {
    id: "google",
    label: "Google",
    key_placeholder: "AIza…",
    docs_url: "https://aistudio.google.com/app/apikey",
    supports_native_video: true,
    input_summary: "Video (sıkıştırılmış) + kareler + metin",
  },
};

export const PROVIDER_ORDER: ProviderId[] = ["openai", "anthropic", "google"];

export const PROVIDER_ACCENTS: Record<ProviderId, string> = {
  openai: "#63d8b6",
  anthropic: "#f5b942",
  google: "#8fb8ff",
};

export function providerLabel(provider: string | null | undefined): string {
  if (!provider) return "AI";
  return PROVIDER_INFO[provider as ProviderId]?.label ?? provider;
}
