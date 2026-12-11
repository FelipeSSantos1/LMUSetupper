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
        if k not in NON_SETUP_KEYS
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
            if key in INDEX_MISMATCH_KEYS:  # índice do REST não bate com o do .svm
                continue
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
        on_garage: Callable[[dict, tuple[Path, ...]], None] | None = None,
    ):
        self.setups_root = Path(setups_root)
        self._fetch = fetch
        self._clock = clock
        self._on_garage = on_garage
        self._last_mapped: dict | None = None
        self._active: ActiveSetup | None = None
        self._track: str | None = None

    def poll(self, track_name: str | None) -> ActiveSetup | None:
        """Lê o REST; track_name None = pista ainda desconhecida (sem telemetria)."""
        try:
            garage = self._fetch()
        except GarageUnavailable:
            garage = None  # fora da tela de setup: mantém os últimos valores
        if garage is not None:
            self._last_mapped = garage_to_svm(garage)
            values = setup_values(self._last_mapped)
            sid = setup_id(values)
            if self._active is None or sid != self._active.setup_id:
                self._active = ActiveSetup(sid, (), values, self._clock())
                self._track = None
        if self._active is None or track_name is None:
            return self._active
        # Procura o arquivo quando a pista muda ou quando ainda não há um único
        # arquivo (o setup pode ter sido salvo depois da primeira leitura).
        if track_name != self._track or (garage is not None and self._active.ambiguous):
            files = tuple(identify_files(self._active.values, self.setups_root / track_name))
            self._active = ActiveSetup(self._active.setup_id, files, self._active.values, self._active.read_at)
            self._track = track_name
        if garage is not None and self._on_garage is not None:
            try:
                self._on_garage(self._last_mapped, self._active.files)
            except Exception:  # noqa: BLE001 - o cache de faixas é opcional; o setup não pode parar
                pass
        return self._active


class BackgroundSetupPoller:
    """Roda SetupWatcher.poll numa thread: o REST pode ficar pendurado por centenas
    de ms com o carro na pista, e isso não pode atrasar a leitura da telemetria."""

    def __init__(self, watcher: SetupWatcher, period: float = 2.0):
        import threading

        self._watcher = watcher
        self._period = period
        self._lock = threading.Lock()
        self._track: str | None = None
        self._latest: ActiveSetup | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="setup-poller", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=1.0)

    def set_track(self, track_name: str | None) -> None:
        with self._lock:
            self._track = track_name

    def latest(self) -> ActiveSetup | None:
        with self._lock:
            return self._latest

    def _run(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                track = self._track
            try:
                active = self._watcher.poll(track)
            except Exception:  # REST inesperado: tenta de novo no próximo ciclo
                active = None
            if active is not None:
                with self._lock:
                    self._latest = active
            self._stop.wait(self._period)
