"""Leitura do session.json com tolerância à reescrita em andamento (o gravador troca o arquivo)."""

from __future__ import annotations

import json
import os
import shutil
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


# --- exclusão de sessões ------------------------------------------------------

TRASH_DIR = ".trash"  # sem session.json na raiz: quem lista as sessões passa reto por ela


def has_complete_lap(session_dir: Path) -> bool | None:
    """Se a sessão tem ao menos uma volta completa (válida ou não); None se o session.json não dá para ler."""
    try:
        meta = json.loads((Path(session_dir) / "session.json").read_text("utf-8"))
        return any(l.get("complete") for l in meta.get("laps", []))
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def delete_session(session_dir: Path) -> None:
    """Apaga a pasta da sessão. Primeiro a tira da lista de uma vez (renomeia para a lixeira) e só depois
    apaga os arquivos: se o Windows recusar a troca (arquivo aberto), nada foi apagado e o erro sobe."""
    d = Path(session_dir)
    trash = d.parent / TRASH_DIR
    trash.mkdir(exist_ok=True)
    if d.name == TRASH_DIR:
        raise ValueError("não é uma sessão")
    target = trash / d.name
    n = 2
    while target.exists():
        target = trash / f"{d.name}_{n}"
        n += 1
    os.replace(d, target)
    shutil.rmtree(target, ignore_errors=True)
    try:
        trash.rmdir()  # vazia: some também (o que o Windows não deixou apagar fica para a próxima abertura)
    except OSError:
        pass


def remove_if_empty(session_dir: Path) -> bool:
    """Apaga a sessão que terminou sem nenhuma volta completa. Devolve se apagou."""
    if has_complete_lap(session_dir) is not False:
        return False
    try:
        delete_session(session_dir)
    except OSError:
        return False
    return True


def prune_empty_sessions(recordings_dir: Path, keep: frozenset[str] | set[str] = frozenset()) -> list[str]:
    """Apaga as sessões sem nenhuma volta completa (menos as de `keep`) e o que sobrou na lixeira."""
    root = Path(recordings_dir)
    if not root.is_dir():
        return []
    shutil.rmtree(root / TRASH_DIR, ignore_errors=True)
    removed = []
    for d in sorted(p for p in root.iterdir() if p.is_dir() and p.name != TRASH_DIR):
        if d.name not in keep and remove_if_empty(d):
            removed.append(d.name)
    return removed
