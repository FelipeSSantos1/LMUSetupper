"""DeepSeek: API compatível com o formato OpenAI (SDK `openai` com base_url do DeepSeek)."""

from __future__ import annotations

from .base import ProviderError
from .errors import friendly_error, missing_sdk

BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"  # confirmar na documentação (Q7); o campo "modelo" das Configurações sobrescreve
LABEL = "DeepSeek"


def _default_client(api_key: str, base_url: str, timeout: int):
    try:
        from openai import OpenAI
    except ImportError:
        raise missing_sdk("openai") from None
    # max_retries=0: o SDK repetiria em silêncio (429/5xx/timeout) e o "tempo limite" virava minutos
    return OpenAI(api_key=api_key, base_url=base_url, timeout=timeout, max_retries=0)


class DeepSeekProvider:
    id = "deepseek"

    def __init__(self, api_key: str | None, model: str = "", timeout_s: int = 120, *, client_factory=None):
        self._key = api_key
        self._model = model or DEFAULT_MODEL
        self._timeout = timeout_s
        self._factory = client_factory or _default_client

    def complete(self, system: str, user: str, *, json_mode: bool = True) -> str:
        # Só no modo JSON: a API recusa json_object (400) se o prompt não contém a palavra "json".
        extra = {"response_format": {"type": "json_object"}} if json_mode else {}
        try:
            client = self._factory(self._key, BASE_URL, self._timeout)
            resp = client.chat.completions.create(
                model=self._model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                **extra,
            )
            content = resp.choices[0].message.content
        except Exception as e:  # noqa: BLE001 - qualquer falha do SDK vira mensagem amigável
            raise friendly_error(e, LABEL, self._key, self._timeout) from None
        if not content or not content.strip():
            raise ProviderError(f"{LABEL} devolveu uma resposta vazia.")
        return content
