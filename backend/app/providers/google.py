"""Google sağlayıcısı: model listesi ve video/kareler + metin ile generateContent.

Video, boyut sınırının altındaysa inline_data olarak gönderilir; model videoyu
reddederse veya video sınırı aşıyorsa kareler + metin ile devam edilir.
"""

from __future__ import annotations

import base64
import os
import time
from typing import Any, Optional
from urllib.parse import quote

from ..schemas import ModelOption
from .base import (
    AIProvider,
    GenerationInput,
    ProviderError,
    ProviderResponse,
    map_http_error,
)


class GoogleProvider(AIProvider):
    id = "google"
    label = "Google"
    base_url_env = "GOOGLE_BASE_URL"
    default_base_url = "https://generativelanguage.googleapis.com/v1beta"

    def base_url(self) -> str:
        return (os.environ.get(self.base_url_env, "").strip() or self.default_base_url).rstrip("/")

    def _headers(self, api_key: str) -> dict[str, str]:
        return {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def list_models(self, api_key: str) -> list[ModelOption]:
        models: list[ModelOption] = []
        page_token: Optional[str] = None
        for _page in range(5):
            params: dict[str, Any] = {"pageSize": 1000}
            if page_token:
                params["pageToken"] = page_token
            response = self._request(
                "GET",
                f"{self.base_url()}/models",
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
            raw = payload.get("models") if isinstance(payload, dict) else None
            if not isinstance(raw, list):
                raise ProviderError("ai_provider_error", response.status_code)
            for item in raw:
                if not isinstance(item, dict):
                    continue
                name = item.get("name")
                if not isinstance(name, str) or not name.strip():
                    continue
                methods = item.get("supportedGenerationMethods")
                if isinstance(methods, list) and "generateContent" not in methods:
                    continue
                model_id = name.strip()
                if model_id.startswith("models/"):
                    model_id = model_id[len("models/") :]
                display = item.get("displayName")
                label = display.strip() if isinstance(display, str) and display.strip() else model_id
                description = item.get("description")
                desc = (
                    description.strip()[:200]
                    if isinstance(description, str) and description.strip()
                    else None
                )
                models.append(ModelOption(id=model_id, label=label, description=desc))
            next_token = payload.get("nextPageToken") if isinstance(payload, dict) else None
            if not isinstance(next_token, str) or not next_token:
                break
            page_token = next_token
        return models

    def _model_path(self, model: str) -> str:
        cleaned = model.strip()
        if not cleaned:
            raise ProviderError("ai_provider_model")
        if "/" in cleaned:
            return quote(cleaned, safe="/")
        return quote(f"models/{cleaned}", safe="/")

    def _build_parts(self, payload: GenerationInput, include_video: bool) -> list[dict[str, Any]]:
        parts: list[dict[str, Any]] = []
        if include_video and payload.video is not None:
            video_bytes, mime = payload.video
            parts.append(
                {
                    "inline_data": {
                        "mime_type": mime,
                        "data": base64.b64encode(video_bytes).decode("ascii"),
                    }
                }
            )
        for frame in payload.frames:
            parts.append(
                {
                    "inline_data": {
                        "mime_type": frame.mime,
                        "data": base64.b64encode(frame.data).decode("ascii"),
                    }
                }
            )
        parts.append({"text": payload.prompt})
        return parts

    def _extract_text(self, data: Any) -> str:
        if not isinstance(data, dict):
            return ""
        candidates = data.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            return ""
        first = candidates[0] if isinstance(candidates[0], dict) else {}
        content = first.get("content") if isinstance(first.get("content"), dict) else {}
        parts = content.get("parts")
        texts: list[str] = []
        if isinstance(parts, list):
            for part in parts:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    texts.append(part["text"])
        return "\n".join(texts)

    def _call(
        self,
        api_key: str,
        url: str,
        body: dict[str, Any],
        *,
        allow_simple_retry: bool = True,
    ) -> Any:
        response = self._request(
            "POST", url, api_key=api_key, headers=self._headers(api_key), json_body=body
        )
        if response.status_code == 400 and allow_simple_retry:
            # responseMimeType / temperature gibi generationConfig alanları bazı
            # modellerde desteklenmez; alanı kaldırıp sade bir kez daha denenir.
            simple = {"contents": body["contents"]}
            if "system_instruction" in body:
                simple["system_instruction"] = body["system_instruction"]
            retry = self._request(
                "POST", url, api_key=api_key, headers=self._headers(api_key), json_body=simple
            )
            if retry.status_code == 200:
                response = retry
            else:
                raise map_http_error(retry, api_key=api_key, model_endpoint=True)
        if response.status_code != 200:
            raise map_http_error(response, api_key=api_key, model_endpoint=True)
        try:
            data = response.json()
        except Exception as exc:
            raise ProviderError("ai_provider_error", response.status_code) from exc
        return data

    def generate(self, api_key: str, model: str, payload: GenerationInput) -> ProviderResponse:
        url = f"{self.base_url()}/{self._model_path(model)}:generateContent"
        started = time.perf_counter()
        use_video = payload.video is not None
        fallback_note: Optional[str] = payload.video_note

        def make_body(include_video: bool) -> dict[str, Any]:
            return {
                "system_instruction": {"parts": [{"text": payload.system}]},
                "contents": [
                    {"role": "user", "parts": self._build_parts(payload, include_video=include_video)}
                ],
                "generationConfig": {
                    "temperature": 0.3,
                    "responseMimeType": "application/json",
                    "maxOutputTokens": 2048,
                },
            }

        data: Any
        used_video = use_video
        if use_video:
            try:
                data = self._call(
                    api_key, url, make_body(True), allow_simple_retry=False
                )
            except ProviderError as exc:
                # Yalnızca video girdisinin reddedildiği durumlarda karelere düşülür.
                if exc.status_code in (400, 413, 415, 422):
                    data = self._call(api_key, url, make_body(False))
                    used_video = False
                    fallback_note = (
                        "Model video girdisini reddetti; kareler + metin ile devam edildi."
                    )
                else:
                    raise
        else:
            data = self._call(api_key, url, make_body(False))
            used_video = False

        text = self._extract_text(data).strip()
        if not text:
            raise ProviderError("ai_provider_error")
        latency_ms = round((time.perf_counter() - started) * 1000.0, 1)
        return ProviderResponse(
            text=text,
            input_mode="video + kareler + metin" if used_video else "kareler + metin",
            latency_ms=latency_ms,
            fallback_note=fallback_note,
            model=model,
        )
