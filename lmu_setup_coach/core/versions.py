"""Versões de setup: voltas de todas as sessões agrupadas por (carro, pista, setup_id)."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .active_setup import NON_SETUP_KEYS, identify_files
from .session_analysis import short_laps
from .session_meta import SessionBusy, read_meta
from .setup_keymap import INDEX_MISMATCH_KEYS
from .setup_store import ChangeRecord, base_name, save_new_version
from .svm import read_svm

NO_FILE_LABEL = "setup sem arquivo"
AMBIGUOUS_MARK = "(ou outros"
_NUMBER_RE = re.compile(r"_[Vv](\d+)$")


@dataclass(frozen=True)
class LapRef:
    session: str
    lap: int
    lap_time: float | None
    conditions: dict | None


@dataclass
class VersionInfo:
    label: str | None
    lineage: str | None
    number: int
    setup_id: str
    named: bool
    ambiguous: bool
    laps: list[LapRef] = field(default_factory=list)
    excluded_laps: int = 0  # voltas completas que o piloto excluiu com o ×: não entram em valid_laps

    @property
    def valid_laps(self) -> int:
        return len(self.laps)


def _sessions(recordings_dir: Path, car: str, track: str):
    root = Path(recordings_dir)
    if not root.is_dir():
        return
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        try:
            meta = read_meta(d)
        except (OSError, SessionBusy):
            continue
        if meta.get("vehicle_model") == car and meta.get("track_name") == track:
            yield d.name, meta


def _resolve_label(recordings_dir: Path, setups_root: Path, car: str, track: str, setup_id: str) -> str | None:
    """Rótulo de um setup que a gravação viu sem arquivo, se hoje já existe um arquivo igual a ele."""
    values = _values(recordings_dir, car, track, setup_id)
    if not values:
        return None
    track_dir = Path(setups_root) / track
    if not track_dir.is_dir():
        return None
    pairs = {tuple(k.split(".", 1)): v for k, v in values.items()}
    files = identify_files(pairs, track_dir)
    if not files:
        return None
    return files[0].stem if len(files) == 1 else f"{files[0].stem} {AMBIGUOUS_MARK} {len(files) - 1})"


def list_versions(
    recordings_dir: Path, car: str, track: str, setups_root: Path | None = None
) -> list[VersionInfo]:
    """Com setups_root, um setup gravado sem arquivo ganha o nome do arquivo que já existe para ele."""
    laps: dict[str, list[LapRef]] = {}
    labels: dict[str, Counter] = {}
    excluded: Counter = Counter()
    for name, meta in _sessions(recordings_dir, car, track):
        short = short_laps(Path(recordings_dir) / name, meta.get("laps", []))
        for l in meta.get("laps", []):
            sid = l.get("setup_id")
            if not sid or not l.get("complete") or l.get("lap") in short:
                continue
            if l.get("invalid"):
                if l.get("excluded"):
                    excluded[sid] += 1
                continue
            laps.setdefault(sid, []).append(LapRef(name, l["lap"], l.get("lap_time"), l.get("conditions")))
            labels.setdefault(sid, Counter())[l.get("setup_label")] += 1
    out: list[VersionInfo] = []
    for sid, refs in laps.items():
        label = labels[sid].most_common(1)[0][0]
        if setups_root is not None and (not label or label.startswith(NO_FILE_LABEL)):
            label = _resolve_label(recordings_dir, setups_root, car, track, sid) or label
        ambiguous = bool(label) and AMBIGUOUS_MARK in label
        named = bool(label) and not ambiguous and not label.startswith(NO_FILE_LABEL)
        lineage = number = None
        if named:
            lineage = base_name(label)
            m = _NUMBER_RE.search(label)
            number = int(m.group(1)) if m else 1
        out.append(VersionInfo(label, lineage, number or 0, sid, named, ambiguous, refs, excluded[sid]))
    out.sort(key=lambda v: (not v.named, v.lineage or "", v.number, v.setup_id))
    return out


def _values(recordings_dir: Path, car: str, track: str, setup_id: str) -> dict[str, int] | None:
    for _, meta in _sessions(recordings_dir, car, track):
        found = meta.get("setups", {}).get(setup_id)
        if found:
            return {k: int(v) for k, v in found.items()}
    return None


def save_unnamed_version(
    recordings_dir: Path, setups_root: Path, car: str, track: str, setup_id: str
) -> Path:
    """Grava como _Vn o setup do jogo que não tem arquivo, partindo do .svm mais parecido."""
    versions = list_versions(recordings_dir, car, track, setups_root)
    version = next((v for v in versions if v.setup_id == setup_id), None)
    if version is None:
        raise ValueError("setup desconhecido: nenhuma volta válida dele nesta pista e carro")
    if version.named:
        raise ValueError(f"esse setup já tem arquivo: {version.label}")
    if version.ambiguous:
        raise ValueError("mais de um arquivo idêntico a esse setup; escolha o arquivo-base na pasta do jogo")
    values = _values(recordings_dir, car, track, setup_id)
    if values is None:
        raise ValueError("setup desconhecido: a gravação não guardou os valores dele")
    track_dir = Path(setups_root) / track
    candidates = sorted(track_dir.glob("*.svm")) if track_dir.is_dir() else []
    if not candidates:
        raise ValueError(f"nenhum .svm na pasta da pista ({track_dir}) para usar de base")

    docs: dict[Path, object] = {}
    for path in candidates:
        try:
            docs[path] = read_svm(path)
        except (OSError, UnicodeDecodeError):
            continue
    # A pasta da pista mistura carros: só serve de base um arquivo da classe deste carro.
    classes = {docs[track_dir / f"{v.label}.svm"].vehicle_class
               for v in versions if v.named and (track_dir / f"{v.label}.svm") in docs}
    if not classes:
        classes = {d.vehicle_class for d in docs.values()}
    classes.discard(None)
    if len(classes) != 1:
        raise ValueError(
            "não sei qual é o carro dos arquivos da pasta da pista (há setups de mais de um carro e nenhuma "
            "volta sua com um setup que tenha arquivo); dê algumas voltas com um setup salvo antes de salvar este")
    (car_class,) = classes

    best: tuple[Path, list[ChangeRecord]] | None = None
    for path, doc in docs.items():
        if doc.vehicle_class != car_class:
            continue
        changes = []
        for dotted, idx in values.items():
            section, key = dotted.split(".", 1)
            if key in INDEX_MISMATCH_KEYS or (section, key) in NON_SETUP_KEYS:
                continue
            line = doc.get(section, key)
            if line is not None and line.index != idx:
                changes.append(ChangeRecord(section, key, line.index, idx, "salvo do jogo", [], "manual"))
        if best is None or len(changes) < len(best[1]):
            best = (path, changes)
    if best is None:
        raise ValueError("nenhum .svm legível na pasta da pista")
    path, changes = best
    if not changes:
        raise ValueError(f"já existe um arquivo idêntico a esse setup: {path.stem}")
    return save_new_version(path, changes, reserved_stems=[v.label for v in versions if v.label])
