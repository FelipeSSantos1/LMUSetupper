"""Versionamento de setups: X -> X_V2 -> X_V3 ..., sem nunca sobrescrever."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Literal

from .svm import read_svm, render_with_changes

_VERSION_RE = re.compile(r"_[Vv](\d+)$")


@dataclass
class ChangeRecord:
    section: str
    key: str
    old_index: int
    new_index: int
    reason: str
    corners: list[str]
    origin: Literal["regra", "ia", "manual", "chat"]


def base_name(stem: str) -> str:
    return _VERSION_RE.sub("", stem)


def next_version_stem(stem: str, existing_stems: Iterable[str]) -> str:
    base = base_name(stem)
    highest = 1
    for other in list(existing_stems) + [stem]:
        # Windows não diferencia maiúsculas em nomes de arquivo.
        if base_name(other).casefold() != base.casefold():
            continue
        m = _VERSION_RE.search(other)
        if m:
            highest = max(highest, int(m.group(1)))
    return f"{base}_V{highest + 1}"


def save_new_version(
    base_path: Path,
    changes: list[ChangeRecord],
    displays: dict[tuple[str, str], str] | None = None,
    intents: list[dict] | None = None,
    reserved_stems: Iterable[str] = (),
) -> Path:
    """reserved_stems: nomes que já existem fora da pasta (ex.: versões vistas nas gravações)."""
    folder = base_path.parent
    # Inclui .json órfãos (o usuário pode apagar só o .svm de uma versão).
    existing = [p.stem for p in folder.glob("*.svm")] + [p.stem for p in folder.glob("*.json")] + list(reserved_stems)
    stem = next_version_stem(base_path.stem, existing)
    svm_path = folder / f"{stem}.svm"
    json_path = folder / f"{stem}.json"
    for p in (svm_path, json_path):
        if p.exists():
            raise FileExistsError(p)

    doc = read_svm(base_path)
    text = render_with_changes(doc, {(c.section, c.key): c.new_index for c in changes}, displays)
    meta = {
        "base": base_path.name,
        "created": datetime.now().isoformat(timespec="seconds"),
        "changes": [asdict(c) for c in changes],
        "intents": list(intents or []),
    }
    with open(svm_path, "x", encoding="utf-8", newline="") as f:
        f.write(text)
    with open(json_path, "x", encoding="utf-8", newline="") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return svm_path
