"""Claude CLI: roda o `claude` instalado neste PC (login/assinatura do usuário), sem chave no app.

Pasta temporária vazia, sem ferramentas, sem sessão salva, sem skills/MCP/configurações do
usuário: o Claude só recebe texto e devolve texto.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..settings import MODEL_NAME_RE
from .base import ProviderError

STRIPPED_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")  # usar o login do usuário, não uma chave solta
NOT_LOGGED_IN = re.compile(r"login|log in|authenticat|credential|unauthori|401", re.IGNORECASE)
NOT_FOUND = ("Claude CLI não encontrado. Instale o Claude Code e entre com a sua conta "
             "(rode `claude` uma vez num terminal).")


def find_claude() -> str | None:
    found = shutil.which("claude")
    if found:
        return found
    fallback = Path.home() / ".local" / "bin" / "claude.exe"
    return str(fallback) if fallback.is_file() else None


class ClaudeCliProvider:
    id = "claude_cli"

    def __init__(self, model: str = "", timeout_s: int = 120, *, executable: str | None = None,
                 runner=subprocess.run):
        self._model = model
        self._timeout = timeout_s
        self._exe = executable
        self._runner = runner

    def available(self) -> bool:
        return bool(self._exe or find_claude())

    def complete(self, system: str, user: str, *, json_mode: bool = True) -> str:
        del json_mode  # o CLI não tem modo JSON forçado; o formato vem do system prompt
        exe = self._exe or find_claude()
        if exe is None:
            raise ProviderError(NOT_FOUND)
        if exe.lower().endswith((".cmd", ".bat")):
            # o cmd.exe corrompe aspas, quebras de linha e < > no prompt: só o executável nativo é seguro
            raise ProviderError("O Claude CLI instalado via npm (.cmd) não é suportado. "
                                "Instale o Claude Code nativo e tente de novo.")
        if not MODEL_NAME_RE.match(self._model):
            raise ProviderError("Nome de modelo inválido: use só letras, números e . _ : / - [ ].")
        args = [exe, "-p", "--output-format", "json", "--tools", "", "--no-session-persistence",
                "--disable-slash-commands", "--strict-mcp-config", "--setting-sources", "",
                "--system-prompt", system]
        if self._model:
            args += ["--model", self._model]
        env = {k: v for k, v in os.environ.items() if k not in STRIPPED_ENV}
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with tempfile.TemporaryDirectory(prefix="lmu-coach-claude-") as cwd:
            try:
                done = self._runner(args, input=user, capture_output=True, text=True, encoding="utf-8",
                                    timeout=self._timeout, cwd=cwd, env=env, creationflags=flags)
            except subprocess.TimeoutExpired:
                raise ProviderError(f"O Claude CLI demorou mais de {self._timeout} s e foi interrompido.") from None
            except FileNotFoundError:
                raise ProviderError(NOT_FOUND) from None
            except OSError as e:
                raise ProviderError(f"Não foi possível rodar o Claude CLI: {e}") from None
        return self._read(done)

    @staticmethod
    def _read(done) -> str:
        try:
            data = json.loads(done.stdout)
        except (ValueError, TypeError):
            data = None
        if not isinstance(data, dict):
            if done.returncode != 0:
                raise ProviderError(f"O Claude CLI falhou: {(done.stderr or '').strip()[:300] or 'sem detalhes'}")
            raise ProviderError("A saída do Claude CLI veio ilegível.")
        text = data.get("result")
        text = text if isinstance(text, str) else ""
        if data.get("is_error") or done.returncode != 0:
            detail = f"{text} {done.stderr or ''}".strip()
            if NOT_LOGGED_IN.search(detail):
                raise ProviderError("O Claude CLI não está logado. Abra um terminal, rode `claude` e entre com sua conta.")
            raise ProviderError(f"O Claude CLI falhou: {detail[:300] or 'sem detalhes'}")
        if not text.strip():
            raise ProviderError("O Claude CLI devolveu uma resposta vazia.")
        return text
