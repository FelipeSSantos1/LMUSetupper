"""Teste de conexão de um provedor (botão "Testar conexão" e comando ai-test)."""

from __future__ import annotations

import time


def check_connection(provider, label: str) -> tuple[bool, str]:
    """Pede um JSON mínimo ao provedor. Nunca levanta: o erro vira a mensagem."""
    t0 = time.monotonic()
    try:
        provider.complete("Responda só com JSON.", 'Responda apenas com o JSON {"ok": true}')
    except Exception as e:  # noqa: BLE001 - ProviderError e qualquer surpresa do SDK
        return False, str(e) or type(e).__name__
    return True, f"{label}: respondeu em {time.monotonic() - t0:.1f} s."
