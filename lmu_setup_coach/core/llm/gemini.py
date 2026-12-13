"""Gemini via SDK google-genai."""

from __future__ import annotations

from .base import ProviderError
from .errors import friendly_error, missing_sdk

DEFAULT_MODEL = "gemini-2.5-flash"  # confirmar na documentação (Q7); o campo "modelo" das Configurações sobrescreve
LABEL = "Gemini"


def _default_client(api_key: str, timeout: int):
    try:
        from google import genai
    except ImportError:
        raise missing_sdk("google-genai") from None
    return genai.Client(api_key=api_key, http_options={"timeout": timeout * 1000})


class GeminiProvider:
    id = "gemini"

    def __init__(self, api_key: str | None, model: str = "", timeout_s: int = 120, *, client_factory=None):
        self._key = api_key
        self._model = model or DEFAULT_MODEL
        self._timeout = timeout_s
        self._factory = client_factory or _default_client

    def complete(self, system: str, user: str, *, json_mode: bool = True) -> str:
        config = {"system_instruction": system}
        if json_mode:
            config["response_mime_type"] = "application/json"
        try:
            client = self._factory(self._key, self._timeout)
            resp = client.models.generate_content(model=self._model, contents=user, config=config)
            text = resp.text
        except Exception as e:  # noqa: BLE001
            raise friendly_error(e, LABEL, self._key, self._timeout) from None
        if not text or not text.strip():
            raise ProviderError(f"{LABEL} devolveu uma resposta vazia.")
        return text
