"""Leitura do session.json com tolerância à reescrita em andamento (o gravador troca o arquivo)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

ATTEMPTS = 6
RETRY_S = 0.02


class SessionBusy(Exception):
    """session.json ilegível agora (o gravador está reescrevendo): tente de novo."""


EXCLUDED_FILE = "excluded_laps.json"  # fica ao lado do session.json: o gravador regrava aquele, não este
EXCLUDED_REASON = "excluída por você"


def excluded_laps(session_dir: Path) -> set[int]:
    try:
        data = json.loads((Path(session_dir) / EXCLUDED_FILE).read_text("utf-8"))
        return {int(n) for n in data.get("laps", [])}
    except (OSError, ValueError, TypeError, AttributeError):
        return set()


def set_excluded(session_dir: Path, lap: int, excluded: bool) -> None:
    """Exclui (ou devolve) uma volta sem apagar nada: o CSV e o session.json ficam como estão."""
    d = Path(session_dir)
    laps = excluded_laps(d)
    laps.add(int(lap)) if excluded else laps.discard(int(lap))
    tmp = d / (EXCLUDED_FILE + ".tmp")
    tmp.write_text(json.dumps({"laps": sorted(laps)}), "utf-8")
    os.replace(tmp, d / EXCLUDED_FILE)


def read_meta(session_dir: Path) -> dict:
    path = Path(session_dir) / "session.json"
    for attempt in range(ATTEMPTS):
        try:
            meta = json.loads(path.read_text("utf-8"))
        except (json.JSONDecodeError, PermissionError):  # reescrita em andamento
            if attempt < ATTEMPTS - 1:
                time.sleep(RETRY_S)
            continue
        gone = excluded_laps(session_dir)
        for l in meta.get("laps", []):
            if l.get("lap") in gone:  # todo o resto do app trata a volta excluída como inválida
                l["excluded"], l["invalid"], l["invalid_reason"] = True, True, EXCLUDED_REASON
        return meta
    raise SessionBusy(f"{Path(session_dir).name}: sessão em gravação, tente de novo")
