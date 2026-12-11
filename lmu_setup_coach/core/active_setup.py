"""Setup ativo: identidade (setup_id), arquivo .svm correspondente e vigia do REST."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .garage_client import GarageUnavailable, fetch_garage_data
from .setup_keymap import INDEX_MISMATCH_KEYS, GarageSetting, garage_to_svm
from .svm import read_svm

# Combustível/estratégia não definem uma versão de setup.
NON_SETUP_KEYS = frozenset(
    {("GENERAL", k) for k in ("Fuel", "FuelCapacity", "VirtualEnergy", "NumPitstops",
                              "Pitstop1", "Pitstop2", "Pitstop3")}
)

Values = dict[tuple[str, str], int]


def setup_values(mapped: dict[tuple[str, str], GarageSetting]) -> Values:
    return {
        k: v.index
        for k, v in mapped.items()
        if k not in NON_SETUP_KEYS and k[1] not in INDEX_MISMATCH_KEYS
    }


def setup_id(values: Values) -> str:
    payload = json.dumps(sorted([list(k), v] for k, v in values.items()))
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]


def identify_files(values: Values, track_dir: Path) -> list[Path]:
    matches = []
    for path in sorted(track_dir.glob("*.svm")):
        try:
            doc = read_svm(path)
        except (OSError, UnicodeDecodeError):
            continue
        compared = 0
        ok = True
        for (section, key), idx in values.items():
            line = doc.get(section, key)
            if line is None:
                continue
            compared += 1
            if line.index != idx:
                ok = False
                break
        if ok and compared:
            matches.append(path)
    return matches


@dataclass(frozen=True)
class ActiveSetup:
    setup_id: str
    files: tuple[Path, ...]
    values: Values = field(repr=False)
    read_at: float

    @property
    def ambiguous(self) -> bool:
        return len(self.files) != 1

    @property
    def label(self) -> str:
        if not self.files:
            return "setup sem arquivo"
        if len(self.files) == 1:
            return self.files[0].stem
        return f"{self.files[0].stem} (ou outros {len(self.files) - 1})"


class SetupWatcher:
    def __init__(
        self,
        setups_root: Path,
        fetch: Callable[[], dict] = fetch_garage_data,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.setups_root = Path(setups_root)
        self._fetch = fetch
        self._clock = clock
        self._active: ActiveSetup | None = None
        self._track: str | None = None

    def poll(self, track_name: str) -> ActiveSetup | None:
        try:
            garage = self._fetch()
        except GarageUnavailable:
            return self._active  # fora da tela de setup: mantém o último
        values = setup_values(garage_to_svm(garage))
        sid = setup_id(values)
        if self._active is None or sid != self._active.setup_id or track_name != self._track:
            files = tuple(identify_files(values, self.setups_root / track_name))
            self._active = ActiveSetup(sid, files, values, self._clock())
            self._track = track_name
        return self._active
