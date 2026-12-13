"""Gravação das voltas numa thread, com estado observável (usado pela janela e pelo comando record)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Callable, Literal

from .active_setup import BackgroundSetupPoller, SetupWatcher
from .garage_client import GarageUnavailable
from .lap_recorder import LapRecorder
from .session_meta import remove_if_empty

SETUP_POLL_S = 2.0
# Campos que mudam a cada amostra: atualizados sempre, mas não contam como mudança de estado.
QUIET = ("samples",)

State = Literal["parado", "sem_jogo", "aguardando_carro", "gravando"]


@dataclass(frozen=True)
class RecorderStatus:
    state: State = "parado"
    car: str | None = None
    track: str | None = None
    setup_label: str | None = None
    current_lap: int | None = None
    laps_recorded: int = 0
    session_id: str | None = None
    samples: int = 0
    hz: float | None = None
    version: int = 0
    error: str | None = None


class RecordingService:
    def __init__(
        self,
        *,
        recordings_dir: Path,
        setups_root: Path,
        app_dir: Path,
        open_telemetry: Callable[[], object | None],
        fetch_garage: Callable[[], dict | None],
        hz: float = 100.0,
        reconnect_s: float = 2.0,
        stale_s: float = 5.0,
        on_lap: Callable[[dict], None] | None = None,
        on_setup: Callable[[str], None] | None = None,
    ):
        self._recordings_dir = Path(recordings_dir)
        self._setups_root = Path(setups_root)
        self._app_dir = Path(app_dir)
        self._open_telemetry = open_telemetry
        self._fetch_garage = fetch_garage
        self._period = 1.0 / hz
        self._reconnect_s = reconnect_s
        self._stale_s = stale_s
        self._on_lap = on_lap
        self._on_setup = on_setup
        self._lock = threading.Lock()
        self._status = RecorderStatus()
        self._subs: list[Callable[[RecorderStatus], None]] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._connected_at: float | None = None

    # --- API pública -------------------------------------------------------

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="recording-service", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)
        self._set(state="parado", hz=None)

    @property
    def setups_root(self) -> Path:
        return self._setups_root

    def status(self) -> RecorderStatus:
        with self._lock:
            st, t0 = self._status, self._connected_at
        if t0 is not None and st.samples > 0 and st.state == "gravando":
            return replace(st, hz=st.samples / max(time.monotonic() - t0, 1e-6))
        return st

    def subscribe(self, cb: Callable[[RecorderStatus], None]) -> Callable[[], None]:
        with self._lock:
            self._subs.append(cb)

        def unsubscribe() -> None:
            with self._lock:
                if cb in self._subs:
                    self._subs.remove(cb)

        return unsubscribe

    # --- interno -----------------------------------------------------------

    def _set(self, **changes) -> None:
        with self._lock:
            old = self._status
            new = replace(old, **changes)
            loud = [f.name for f in fields(new) if f.name not in (*QUIET, "version")]
            if all(getattr(new, n) == getattr(old, n) for n in loud):
                self._status = new
                return
            new = replace(new, version=old.version + 1)
            self._status = new
            subs = list(self._subs)
        for cb in subs:
            try:
                cb(new)
            except Exception:  # noqa: BLE001 - um assinante com defeito não pode parar a gravação
                pass

    def _open(self):
        try:
            return self._open_telemetry()
        except Exception:  # noqa: BLE001 - não conseguir abrir equivale a jogo fechado
            return None

    def _fetch(self) -> dict:
        garage = self._fetch_garage()
        if garage is None:
            raise GarageUnavailable("sem dados da garagem")
        return garage

    def _remember_ranges(self, mapped, files) -> None:
        if files:
            from .known_ranges import save_rest_ranges
            from .svm import read_svm

            save_rest_ranges(self._app_dir, read_svm(files[0]).vehicle_class, mapped)

    def _run(self) -> None:
        poller = BackgroundSetupPoller(
            SetupWatcher(self._setups_root, fetch=self._fetch, on_garage=self._remember_ranges),
            period=SETUP_POLL_S,
        )
        poller.start()
        tel = rec = None
        track = last_t = last_label = None
        reported = 0
        samples = 0
        last_change = time.monotonic()
        try:
            while not self._stop.is_set():
                try:
                    if tel is None:
                        tel = self._open()
                        if tel is None:
                            self._set(state="sem_jogo", car=None, track=None, setup_label=None,
                                      current_lap=None, session_id=None)
                            self._stop.wait(self._reconnect_s)
                            continue
                        rec = LapRecorder(self._recordings_dir)
                        track = last_t = last_label = None
                        reported = samples = 0
                        last_change = time.monotonic()
                        with self._lock:
                            self._connected_at = time.monotonic()
                        self._set(state="aguardando_carro", error=None, samples=0, laps_recorded=0)
                    got = tel.read()
                    if got is None:
                        self._set(state="aguardando_carro", current_lap=None)
                        self._stop.wait(self._period)
                        continue
                    info, s = got
                    now = time.monotonic()
                    if s.t != last_t:
                        last_change = now
                    elif now - last_change > self._stale_s:
                        # Amostra parada: jogo em pausa ou fechado. Com o jogo fechado o mapeamento
                        # (mmap) continua vivo e congelado, então read() nunca levanta: reabrimos o
                        # handle; se o jogo não existe mais, a sessão termina.
                        self._close(tel, None)
                        tel = self._open()
                        last_change = now
                        if tel is None:
                            self._close(None, rec)
                            self._drop_if_empty(rec.session_id)
                            rec = None
                        else:
                            self._stop.wait(self._period)
                        continue
                    if info.track_name != track:
                        track = info.track_name
                        poller.set_track(track)
                    active = poller.latest()
                    rec.set_setup(active)
                    label = active.label if active is not None else None
                    if label != last_label:
                        last_label = label
                        if label is not None and self._on_setup is not None:
                            self._on_setup(label)
                    if s.t != last_t:
                        before = rec.session_id
                        rec.feed(info, s)
                        if before is not None and rec.session_id != before:
                            self._drop_if_empty(before)  # trocou de sessão no jogo: a anterior acabou
                        last_t = s.t
                        samples += 1
                    laps = rec.laps
                    if self._on_lap is not None:
                        for lap in laps[reported:]:
                            self._on_lap(lap)
                    reported = len(laps)
                    self._set(state="gravando", car=info.vehicle_name, track=info.track_name,
                              setup_label=label, current_lap=s.lap, laps_recorded=len(laps),
                              session_id=rec.session_id, samples=samples)
                    self._stop.wait(self._period)
                except Exception as e:  # noqa: BLE001 - jogo fechou ou falha inesperada: fecha e reconecta
                    self._close(tel, rec)
                    self._drop_if_empty(rec.session_id if rec is not None else None)
                    tel = rec = None
                    self._set(state="sem_jogo", error=None if isinstance(e, OSError) else f"{type(e).__name__}: {e}")
                    self._stop.wait(self._reconnect_s)
        finally:
            self._close(tel, rec)
            self._drop_if_empty(rec.session_id if rec is not None else None)
            poller.stop()

    def _drop_if_empty(self, session_id: str | None) -> None:
        """Sessão que terminou sem nenhuma volta completa (entrou no carro e não andou) não fica na lista."""
        if session_id is None:
            return
        try:
            remove_if_empty(self._recordings_dir / session_id)
        except Exception:  # noqa: BLE001 - limpeza nunca derruba a gravação
            pass

    @staticmethod
    def _close(tel, rec) -> None:
        for fn in (rec.close if rec is not None else None, tel.close if tel is not None else None):
            if fn is None:
                continue
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass
