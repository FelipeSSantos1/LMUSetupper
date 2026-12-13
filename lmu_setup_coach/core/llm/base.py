"""Interface comum dos provedores de IA e o catálogo deles."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class ProviderError(Exception):
    """Falha do provedor, já em português e sem a chave de API."""


class LLMProvider(Protocol):
    id: str

    def complete(self, system: str, user: str, *, json_mode: bool = True) -> str:
        """Devolve o texto da resposta; levanta ProviderError se não houver resposta útil.

        json_mode=False pede texto livre (o chat); True força JSON onde a API permite (sugestões)."""


@dataclass(frozen=True)
class ProviderInfo:
    id: str
    label: str
    needs_key: bool
    privacy: str


PROVIDERS: dict[str, ProviderInfo] = {
    "claude_cli": ProviderInfo(
        "claude_cli", "Claude CLI (assinatura do seu Claude)", False,
        "Roda o Claude Code instalado neste PC, com o seu login. O app envia só estatísticas "
        "agregadas por curva, sem arquivos nem telemetria bruta.",
    ),
    "deepseek": ProviderInfo(
        "deepseek", "DeepSeek (chave de API)", True,
        "O app envia só estatísticas agregadas por curva (sem arquivos, nomes ou telemetria bruta) "
        "para a API do DeepSeek.",
    ),
    "gemini": ProviderInfo(
        "gemini", "Gemini (chave de API)", True,
        "No plano gratuito do Gemini, os dados enviados podem ser usados pelo Google para melhorar "
        "os produtos deles. O app envia só estatísticas agregadas por curva, sem arquivos, nomes "
        "ou telemetria bruta.",
    ),
}
