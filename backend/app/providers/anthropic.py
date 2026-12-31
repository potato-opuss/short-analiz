"""Anthropic sağlayıcısı: model listesi ve kareler + metin ile Messages API."""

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


class AnthropicProvider(AIProvider):
    id = "anthropic"
    label = "Anthropic"
    base_url_env = "ANTHROPIC_BASE_URL"
    default_base_url = "https://api.anthropic.com/v1"
    api_version = "2023-06-01"

    def base_url(self) -> str:
        return (os.environ.get(self.base_url_env, "").strip() or self.default_base_url).rstrip("/")

    def _headers(self, api_key: str) -> dict[str, str]:
        return {
            "x-api-key": api_key,
            "anthropic-version": self.api_version,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def list_models(self, api_key: str) -> list[ModelOption]:
        models: list[ModelOption] = []
        after_id: Optional[str] = None
        for _page in range(5):
            params: dict[str, Any] = {"limit": 100}
            if after_id:
                params["after_id"] = after_id
            url = f"{self.base_url()}/models"
            response = self._request(
                "GET",
                url,
                api_key=api_key,
                headers=self._headers(api_key),
                params=params,
                timeout=40.0,
            )
            if response.status_code != 200:
                raise map_http_error(response, api_key=api_key)
            try:
                payload = response.json()
            except Exception as exc:
                raise ProviderError("ai_provider_error", response.status_code) from exc
            raw = payload.get("data") if isinstance(payload, dict) else None
            if not isinstance(raw, list):
                raise ProviderError("ai_provider_error", response.status_code)
            for item in raw:
                if not isinstance(item, dict):
                    continue
                model_id = item.get("id")
                if not isinstance(model_id, str) or not model_id.strip():
                    continue
                display = item.get("display_name")
                label = display.strip() if isinstance(display, str) and display.strip() else model_id.strip()
                models.append(ModelOption(id=model_id.strip(), label=label, description=None))
            has_more = bool(payload.get("has_more")) if isinstance(payload, dict) else False
            last_id = payload.get("last_id") if isinstance(payload, dict) else None
            if not has_more or not isinstance(last_id, str) or not last_id:
                break
            after_id = last_id
        return models

    def generate(self, api_key: str, model: str, payload: GenerationInput) -> ProviderResponse:
        url = f"{self.base_url()}/messages"
        content: list[dict[str, Any]] = []
        for frame in payload.frames:
            content.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": frame.mime,
                        "data": base64.b64encode(frame.data).decode("ascii"),
                    },
                }
            )
        content.append({"type": "text", "text": payload.prompt})
        body: dict[str, Any] = {
            "model": model,
            "max_tokens": 2048,
            "system": payload.system,
            "messages": [{"role": "user", "content": content}],
        }
        started = time.perf_counter()
        response = self._request(
            "POST", url, api_key=api_key, headers=self._headers(api_key), json_body=body
        )
        fallback_note: Optional[str] = None
        if response.status_code == 400:
            # Bazı modeller system alanını veya görsel içerikli user mesajını farklı
            # biçimde bekleyebilir; sade gövdeyle bir kez daha denenir.
            minimal: dict[str, Any] = {
                "model": model,
                "max_tokens": 2048,
                "messages": [
                    {
                        "role": "user",
                        "content": [{"type": "text", "text": payload.system + "\n\n" + payload.prompt}]
                        + [part for part in content if part.get("type") == "image"],
                    }
                ],
            }
            retry = self._request(
                "POST", url, api_key=api_key, headers=self._headers(api_key), json_body=minimal
            )
            if retry.status_code == 200:
                response = retry
                fallback_note = "Model istek gövdesini değiştirdi; sade biçimle devam edildi."
            else:
                raise map_http_error(retry, api_key=api_key, model_endpoint=True)
        if response.status_code != 200:
            raise map_http_error(response, api_key=api_key, model_endpoint=True)
        try:
            data = response.json()
        except Exception as exc:
            raise ProviderError("ai_provider_error", response.status_code) from exc
        blocks = data.get("content") if isinstance(data, dict) else None
        parts: list[str] = []
        if isinstance(blocks, list):
            for block in blocks:
                if isinstance(block, dict) and block.get("type") == "text":
                    text = block.get("text")
                    if isinstance(text, str):
                        parts.append(text)
        text = "\n".join(parts).strip()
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
