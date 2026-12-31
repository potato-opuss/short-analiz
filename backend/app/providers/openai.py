"""OpenAI sağlayıcısı: model listesi ve kareler + metin ile sohbet tamamlama."""

from __future__ import annotations

import base64
import os
import time
from typing import Any, Optional

from ..schemas import ModelOption
from .base import (
    AIProvider,
    GenerationInput,
    ProviderError,
    ProviderResponse,
    map_http_error,
)


class OpenAIProvider(AIProvider):
    id = "openai"
    label = "OpenAI"
    base_url_env = "OPENAI_BASE_URL"
    default_base_url = "https://api.openai.com/v1"

    def base_url(self) -> str:
        return (os.environ.get(self.base_url_env, "").strip() or self.default_base_url).rstrip("/")

    def _headers(self, api_key: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def list_models(self, api_key: str) -> list[ModelOption]:
        url = f"{self.base_url()}/models"
        response = self._request("GET", url, api_key=api_key, headers=self._headers(api_key), timeout=40.0)
        if response.status_code != 200:
            raise map_http_error(response, api_key=api_key)
        try:
            payload = response.json()
        except Exception as exc:
            raise ProviderError("ai_provider_error", response.status_code) from exc
        raw = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(raw, list):
            raise ProviderError("ai_provider_error", response.status_code)
        entries: list[tuple[int, str, str]] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            model_id = item.get("id")
            if not isinstance(model_id, str) or not model_id.strip():
                continue
            created = item.get("created")
            created_num = int(created) if isinstance(created, (int, float)) else 0
            owned = item.get("owned_by")
            entries.append((created_num, model_id.strip(), str(owned) if owned else ""))
        # Yeni eklenenler üstte; model adı sabitlenmez, liste tamamen API'den gelir.
        entries.sort(key=lambda row: (-row[0], row[1]))
        models: list[ModelOption] = []
        for _created, model_id, owned in entries:
            models.append(
                ModelOption(
                    id=model_id,
                    label=model_id,
                    description=f"Sağlayıcı: {owned}" if owned else None,
                )
            )
        return models

    def _build_messages(self, payload: GenerationInput) -> list[dict[str, Any]]:
        user_content: list[dict[str, Any]] = []
        for frame in payload.frames:
            encoded = base64.b64encode(frame.data).decode("ascii")
            user_content.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{frame.mime};base64,{encoded}",
                        "detail": "low",
                    },
                }
            )
        user_content.append({"type": "text", "text": payload.prompt})
        return [
            {"role": "system", "content": payload.system},
            {"role": "user", "content": user_content},
        ]

    def _extract_text(self, payload: Any) -> str:
        if not isinstance(payload, dict):
            return ""
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            return ""
        first = choices[0] if isinstance(choices[0], dict) else {}
        message = first.get("message") if isinstance(first.get("message"), dict) else {}
        content = message.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for part in content:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    parts.append(part["text"])
            return "\n".join(parts)
        return ""

    def generate(self, api_key: str, model: str, payload: GenerationInput) -> ProviderResponse:
        url = f"{self.base_url()}/chat/completions"
        messages = self._build_messages(payload)
        full_body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": 0.3,
            "response_format": {"type": "json_object"},
        }
        started = time.perf_counter()
        response = self._request(
            "POST", url, api_key=api_key, headers=self._headers(api_key), json_body=full_body
        )
        fallback_note: Optional[str] = None
        if response.status_code == 400:
            # Bazı modeller response_format veya temperature parametrelerini reddeder;
            # aynı girdi en sade gövdeyle bir kez daha denenir.
            minimal_body: dict[str, Any] = {"model": model, "messages": messages}
            retry = self._request(
                "POST", url, api_key=api_key, headers=self._headers(api_key), json_body=minimal_body
            )
            if retry.status_code == 200:
                response = retry
                fallback_note = "Model yapılandırılmış çıktı parametresini reddetti; sade istekle devam edildi."
            else:
                raise map_http_error(retry, api_key=api_key, model_endpoint=True)
        if response.status_code != 200:
            raise map_http_error(response, api_key=api_key, model_endpoint=True)
        try:
            body = response.json()
        except Exception as exc:
            raise ProviderError("ai_provider_error", response.status_code) from exc
        text = self._extract_text(body).strip()
        if not text:
            raise ProviderError("ai_provider_error", response.status_code)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 1)
        return ProviderResponse(
            text=text,
            input_mode="kareler + metin",
            latency_ms=latency_ms,
            fallback_note=fallback_note,
            model=model,
        )
