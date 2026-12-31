"""Sağlayıcıdan bağımsız yapay zekâ arayüzü ve ortak HTTP yardımcıları.

API anahtarları yalnızca istek başlığında sağlayıcıya iletilir; bu modül
anahtarları loglamaz, dosyaya yazmaz ve hata ayrıntılarına eklemez.
"""

from __future__ import annotations

import abc
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx

from ..config import Settings
from ..schemas import ModelOption

# Sağlayıcı hatalarında kullanılan, errors.ERRORS anahtarlarıyla aynı kodlar.
PROVIDER_ERROR_CODES = {
    "ai_provider_auth",
    "ai_provider_rate_limit",
    "ai_provider_model",
    "ai_provider_error",
    "ai_provider_timeout",
    "ai_provider_unreachable",
}


class ProviderError(Exception):
    """Kullanıcıya gösterilebilir, anahtar içermeyen sağlayıcı hatası."""

    def __init__(self, code: str, status_code: Optional[int] = None, safe_detail: Optional[str] = None):
        if code not in PROVIDER_ERROR_CODES:
            code = "ai_provider_error"
        super().__init__(code)
        self.code = code
        self.status_code = status_code
        self.safe_detail = safe_detail


@dataclass
class InputFrame:
    time: float
    data: bytes
    mime: str = "image/jpeg"


@dataclass
class GenerationInput:
    system: str
    prompt: str
    frames: list[InputFrame] = field(default_factory=list)
    video: Optional[tuple[bytes, str]] = None  # (içerik, mime türü)
    video_note: Optional[str] = None


@dataclass
class ProviderResponse:
    text: str
    input_mode: str
    latency_ms: float
    fallback_note: Optional[str] = None
    model: Optional[str] = None


class AIProvider(abc.ABC):
    """Tüm sağlayıcıların uyguladığı ortak arayüz."""

    id: str = ""
    label: str = ""
    base_url_env: str = ""

    def __init__(self, settings: Settings, client: Optional[httpx.Client] = None):
        self.settings = settings
        self._external_client = client

    @abc.abstractmethod
    def base_url(self) -> str:
        ...

    @abc.abstractmethod
    def list_models(self, api_key: str) -> list[ModelOption]:
        """Sağlayıcı API'sinden canlı model listesini getirir."""
        ...

    @abc.abstractmethod
    def generate(self, api_key: str, model: str, payload: GenerationInput) -> ProviderResponse:
        """Verilen girdiyi sağlayıcının desteklediği biçimde gönderip metni döndürür."""
        ...

    # ---- ortak yardımcılar ----

    def _make_client(self, timeout: Optional[float] = None) -> tuple[httpx.Client, bool]:
        if self._external_client is not None:
            return self._external_client, False
        total = timeout if timeout is not None else self.settings.ai_timeout_seconds
        client = httpx.Client(
            timeout=httpx.Timeout(total, connect=15.0),
            follow_redirects=True,
        )
        return client, True

    def _request(
        self,
        method: str,
        url: str,
        *,
        api_key: str,
        headers: Optional[dict[str, str]] = None,
        json_body: Any = None,
        params: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
        files: Any = None,
    ) -> httpx.Response:
        """İsteği yürütür; ağ/zaman aşımı hatalarını ProviderError'a eşler."""
        client, owns = self._make_client(timeout=timeout)
        try:
            response = client.request(
                method,
                url,
                headers=headers,
                json=json_body,
                params=params,
                files=files,
            )
            return response
        except httpx.TimeoutException as exc:
            raise ProviderError("ai_provider_timeout") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("ai_provider_unreachable") from exc
        finally:
            if owns:
                client.close()


def redact(text: str, api_key: str) -> str:
    """Metinden anahtarı çıkarır (savunma amaçlı; hata ayrıntılarına yazılmaz)."""
    if not api_key:
        return text
    return text.replace(api_key, "[gizli]")


def response_error_body(response: httpx.Response, api_key: str = "") -> str:
    """Sağlayıcı hata gövdesinden kısa, güvenli bir metin çıkarır (loglanmaz)."""
    try:
        payload = response.json()
    except Exception:
        payload = None
    parts: list[str] = []
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            for key in ("message", "status", "type", "code"):
                value = error.get(key)
                if isinstance(value, str) and value.strip():
                    parts.append(value.strip())
        elif isinstance(error, str):
            parts.append(error)
        detail = payload.get("detail")
        if isinstance(detail, str):
            parts.append(detail)
        message = payload.get("message")
        if isinstance(message, str):
            parts.append(message)
    if not parts:
        text = response.text or ""
        parts.append(text[:200])
    joined = " ".join(parts)
    return redact(joined, api_key)[:400]


def map_http_error(
    response: httpx.Response,
    *,
    api_key: str = "",
    model_endpoint: bool = False,
) -> ProviderError:
    """HTTP durumunu anlaşılır sağlayıcı hata koduna çevirir."""
    status = response.status_code
    body = response_error_body(response, api_key).lower()
    quota_like = any(word in body for word in ("quota", "rate limit", "rate_limit", "resource_exhausted", "too many requests", "exhausted"))
    if status == 429:
        return ProviderError("ai_provider_rate_limit", status)
    if status == 403 and quota_like:
        # Google bazen kota/istek sınırını 403 + RESOURCE_EXHAUSTED ile bildirir.
        return ProviderError("ai_provider_rate_limit", status)
    if status in (401, 403):
        return ProviderError("ai_provider_auth", status)
    if status == 408:
        return ProviderError("ai_provider_timeout", status)
    if status == 404:
        return ProviderError("ai_provider_model" if model_endpoint else "ai_provider_error", status)
    if status == 400:
        if "api key" in body or "api_key" in body or "api key not valid" in body:
            return ProviderError("ai_provider_auth", status)
        if "model" in body and any(
            phrase in body
            for phrase in (
                "not found",
                "does not exist",
                "not supported",
                "invalid model",
                "unknown model",
                "not available",
                "unsupported model",
                "no such model",
            )
        ):
            return ProviderError("ai_provider_model", status)
        return ProviderError("ai_provider_error", status)
    if status == 422:
        return ProviderError("ai_provider_error", status)
    if status >= 500:
        return ProviderError("ai_provider_error", status)
    return ProviderError("ai_provider_error", status)


def clean_json_text(text: str) -> str:
    """Modelin döndürdüğü metinden kod bloğu çitlerini temizler."""
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned
