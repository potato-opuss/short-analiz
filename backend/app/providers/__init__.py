"""Sağlayıcı kaydı ve ortak giriş noktaları."""

from __future__ import annotations

from typing import Optional

import httpx

from ..config import Settings
from ..schemas import ProviderId, ProviderInfo
from .anthropic import AnthropicProvider
from .base import (
    AIProvider,
    GenerationInput,
    InputFrame,
    ProviderError,
    ProviderResponse,
)
from .google import GoogleProvider
from .openai import OpenAIProvider

PROVIDER_INFOS: list[ProviderInfo] = [
    ProviderInfo(
        id="openai",
        label="OpenAI",
        key_placeholder="sk-…",
        docs_url="https://platform.openai.com/api-keys",
        supports_native_video=False,
        input_summary="Kareler + metin",
    ),
    ProviderInfo(
        id="anthropic",
        label="Anthropic",
        key_placeholder="sk-ant-…",
        docs_url="https://console.anthropic.com/settings/keys",
        supports_native_video=False,
        input_summary="Kareler + metin",
    ),
    ProviderInfo(
        id="google",
        label="Google",
        key_placeholder="AIza…",
        docs_url="https://aistudio.google.com/app/apikey",
        supports_native_video=True,
        input_summary="Video (sıkıştırılmış) + kareler + metin",
    ),
]

PROVIDER_IDS: tuple[str, ...] = ("openai", "anthropic", "google")

_PROVIDER_CLASSES: dict[str, type[AIProvider]] = {
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "google": GoogleProvider,
}


def is_valid_provider(value: Optional[str]) -> bool:
    return bool(value) and value in _PROVIDER_CLASSES


def provider_info(provider_id: str) -> Optional[ProviderInfo]:
    return next((info for info in PROVIDER_INFOS if info.id == provider_id), None)


def get_provider(
    provider_id: str,
    settings: Settings,
    client: Optional[httpx.Client] = None,
) -> AIProvider:
    cls = _PROVIDER_CLASSES.get(provider_id)
    if cls is None:
        raise ProviderError("ai_provider_error")
    return cls(settings, client=client)


__all__ = [
    "AIProvider",
    "GenerationInput",
    "InputFrame",
    "PROVIDER_INFOS",
    "PROVIDER_IDS",
    "ProviderError",
    "ProviderId",
    "ProviderInfo",
    "ProviderResponse",
    "get_provider",
    "is_valid_provider",
    "provider_info",
]
