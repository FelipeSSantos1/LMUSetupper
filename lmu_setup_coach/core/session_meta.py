"""Leitura do session.json com tolerância à reescrita em andamento (o gravador troca o arquivo)."""

from __future__ import annotations

import json
import time
from pathlib import Path

ATTEMPTS = 6
RETRY_S = 0.02


class SessionBusy(Exception):
    """session.json ilegível agora (o gravador está reescrevendo): tente de novo."""


def read_meta(session_dir: Path) -> dict:
    path = Path(session_dir) / "session.json"
    for attempt in range(ATTEMPTS):
        try:
            return json.loads(path.read_text("utf-8"))
        except (json.JSONDecodeError, PermissionError):  # reescrita em andamento
            if attempt < ATTEMPTS - 1:
                time.sleep(RETRY_S)
    raise SessionBusy(f"{Path(session_dir).name}: sessão em gravação, tente de novo")
