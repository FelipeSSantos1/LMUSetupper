"""Gravação atômica de arquivos pequenos (JSON de configuração, sensações, faixas conhecidas)."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

REPLACE_RETRIES = 50
REPLACE_WAIT_S = 0.02


def atomic_write_text(path: Path, text: str) -> None:
    """Grava em um temporário de nome único e troca o arquivo de uma vez.

    O nome é único por thread (duas gravações simultâneas não se pisam) e a troca tenta de novo
    se, no Windows, um leitor estiver com o arquivo aberto naquele instante.
    """
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, "utf-8")
    try:
        for attempt in range(REPLACE_RETRIES):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == REPLACE_RETRIES - 1:
                    raise
                time.sleep(REPLACE_WAIT_S)
    finally:
        tmp.unlink(missing_ok=True)
