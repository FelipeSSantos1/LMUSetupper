"""Traduz exceções de SDKs em mensagens curtas em português, sem a chave de API."""

from __future__ import annotations

import re

from .base import ProviderError
from .keys import scrub

STATUS = re.compile(r"\b(401|403|429)\b")


def friendly_error(exc: Exception, label: str, key: str | None, timeout_s: int) -> ProviderError:
    if isinstance(exc, ProviderError):
        return exc
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    text = scrub(str(exc), key)
    if not isinstance(status, int):
        m = STATUS.search(text)
        status = int(m.group(1)) if m else None
    if isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower():
        return ProviderError(f"{label} demorou mais de {timeout_s} s e foi interrompido.")
    if status in (401, 403):
        return ProviderError(f"{label}: chave recusada ({status}). Confira a chave nas Configurações.")
    if status == 429:
        return ProviderError(f"{label}: limite de uso atingido (429). Espere um pouco ou troque de provedor.")
    return ProviderError(f"{label}: {text[:300] or type(exc).__name__}")


def missing_sdk(package: str) -> ProviderError:
    return ProviderError(f'O pacote "{package}" não está instalado. Rode: pip install -e ".[ai]"')
