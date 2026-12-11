"""Escolhe e constrói o provedor ativo a partir das configurações."""

from __future__ import annotations

from typing import Callable

from ..settings import CoachSettings
from .base import PROVIDERS, LLMProvider, ProviderError
from .keys import KeyStore


def _claude_cli(settings: CoachSettings, key: str | None) -> LLMProvider:
    from .claude_cli import ClaudeCliProvider

    return ClaudeCliProvider(settings.ai_model, settings.ai_timeout_s)


def _deepseek(settings: CoachSettings, key: str | None) -> LLMProvider:
    from .deepseek import DeepSeekProvider

    return DeepSeekProvider(key, settings.ai_model, settings.ai_timeout_s)


def _gemini(settings: CoachSettings, key: str | None) -> LLMProvider:
    from .gemini import GeminiProvider

    return GeminiProvider(key, settings.ai_model, settings.ai_timeout_s)


DEFAULT_FACTORIES: dict[str, Callable[[CoachSettings, str | None], LLMProvider]] = {
    "claude_cli": _claude_cli,
    "deepseek": _deepseek,
    "gemini": _gemini,
}


def make_provider(
    settings: CoachSettings, keys: KeyStore, *, factories: dict | None = None
) -> LLMProvider:
    info = PROVIDERS.get(settings.ai_provider)
    if info is None:
        raise ProviderError(f"provedor de IA desconhecido: {settings.ai_provider}")
    key = None
    if info.needs_key:
        key = keys.get(info.id)
        if key is None:
            raise ProviderError(f"{info.label.split(' (')[0]}: falta a chave de API. Salve a chave em Configurações.")
    return {**DEFAULT_FACTORIES, **(factories or {})}[info.id](settings, key)
