"""A conversa com a IA, por sessão: chat.json (atual) e chat_archive/ (conversas guardadas)."""

from __future__ import annotations

import json
import re
import secrets
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal

from .atomic import atomic_write_text

ARCHIVE_DIR = "chat_archive"
ARCHIVE_ID = re.compile(r"^chat_\d{8}_\d{6}(_\d+)?$")
HISTORY_LIMIT = 20


@dataclass
class ChatAction:
    id: str
    kind: Literal["feeling", "change"]
    args: dict
    status: Literal["pendente", "confirmada", "recusada"]
    error: str | None = None


@dataclass
class ChatMessage:
    id: str
    role: Literal["user", "assistant", "error"]
    text: str
    ts: str
    actions: list[ChatAction] = field(default_factory=list)


def new_message_id() -> str:
    return secrets.token_hex(5)


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _current(session_dir: Path) -> Path:
    return Path(session_dir) / "chat.json"


def _read(path: Path) -> list[ChatMessage]:
    if not path.exists():
        return []
    for attempt in range(6):
        try:
            raw = json.loads(path.read_text("utf-8"))
            break
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.02)
    return [
        ChatMessage(m["id"], m["role"], m["text"], m["ts"], [ChatAction(**a) for a in m.get("actions", [])])
        for m in raw.get("messages", [])
    ]


def _write(path: Path, messages: list[ChatMessage]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps({"messages": [asdict(m) for m in messages]}, ensure_ascii=False, indent=2))


def load_chat(session_dir: Path) -> list[ChatMessage]:
    return _read(_current(session_dir))


def append_message(session_dir: Path, msg: ChatMessage) -> None:
    _write(_current(session_dir), load_chat(session_dir) + [msg])


def drop_last_error(session_dir: Path) -> bool:
    messages = load_chat(session_dir)
    if not messages or messages[-1].role != "error":
        return False
    _write(_current(session_dir), messages[:-1])
    return True


def update_action(session_dir: Path, message_id: str, action_id: str, status: str, error: str | None = None) -> ChatAction:
    messages = load_chat(session_dir)
    for m in messages:
        if m.id != message_id:
            continue
        for a in m.actions:
            if a.id == action_id:
                a.status, a.error = status, error
                _write(_current(session_dir), messages)
                return a
    raise LookupError("ação não encontrada")


def _archive_dir(session_dir: Path) -> Path:
    return Path(session_dir) / ARCHIVE_DIR


def archive_current(session_dir: Path) -> str | None:
    messages = load_chat(session_dir)
    if not messages:
        return None
    folder = _archive_dir(session_dir)
    base = f"chat_{_stamp()}"
    name, n = base, 1
    while (folder / f"{name}.json").exists():
        n += 1
        name = f"{base}_{n}"
    _write(folder / f"{name}.json", messages)
    _current(session_dir).unlink()
    return name


def _archive_path(session_dir: Path, archive_id: str) -> Path:
    if not isinstance(archive_id, str) or not ARCHIVE_ID.match(archive_id):
        raise LookupError("conversa guardada não encontrada")
    path = _archive_dir(session_dir) / f"{archive_id}.json"
    if not path.is_file():
        raise LookupError("conversa guardada não encontrada")
    return path


def list_archive(session_dir: Path) -> list[dict]:
    folder = _archive_dir(session_dir)
    if not folder.is_dir():
        return []
    out = []
    for p in sorted(folder.glob("chat_*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True):
        if ARCHIVE_ID.match(p.stem):
            messages = _read(p)
            out.append({"id": p.stem, "started": messages[0].ts if messages else "", "count": len(messages)})
    return out


def read_archive(session_dir: Path, archive_id: str) -> list[ChatMessage]:
    return _read(_archive_path(session_dir, archive_id))


def delete_archive(session_dir: Path, archive_id: str) -> None:
    _archive_path(session_dir, archive_id).unlink()


def history_for_prompt(messages: list[ChatMessage], limit: int = HISTORY_LIMIT) -> list[dict]:
    talk = [{"role": m.role, "text": m.text} for m in messages if m.role in ("user", "assistant")]
    return talk[-limit:]
