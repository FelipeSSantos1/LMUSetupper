"""Segmenta a telemetria em voltas e grava CSV por volta + session.json."""

from __future__ import annotations

import csv
import json
import os
import re
import time
from dataclasses import asdict, fields
from datetime import datetime
from pathlib import Path

from .telemetry import Sample, SessionInfo

# Se a primeira amostra de uma volta já está além disto, a gravação começou no meio dela.
MID_LAP_START_M = 50.0
# Interrupção dentro da mesma volta: lacuna de tempo ou recuo grande na distância.
MAX_GAP_S = 1.0
LAP_DIST_DROP_M = 100.0
OFF_TRACK_SURFACES = frozenset({2, 3, 4})  # grama, terra, cascalho (0/1 asfalto, 5 zebra, 6 especial)
CUT_MIN_S = 0.3  # as quatro rodas fora da pista por pelo menos isto = corte
MIN_LAP_M = 1000.0  # nenhuma volta de verdade é menor que isto
LAP_COVER_FRAC = 0.9  # e uma volta tem de cobrir ao menos isto da maior volta já fechada na sessão
WRITE_RETRIES = 50
WRITE_RETRY_S = 0.02
_WHEEL_SUFFIX = ("fl", "fr", "rl", "rr")


def _safe(name: str) -> str:
    return re.sub(r"[^\w.-]+", "_", name).strip("_") or "x"


def _row(s: Sample) -> dict:
    row: dict = {}
    for f in fields(Sample):
        v = getattr(s, f.name)
        if isinstance(v, tuple):
            for suffix, x in zip(_WHEEL_SUFFIX, v):
                row[f"{f.name}_{suffix}"] = x
        else:
            row[f.name] = v
    return row


def cut_detected(samples: list[Sample]) -> bool:
    """As quatro rodas ao mesmo tempo em grama, terra ou cascalho por CUT_MIN_S: a volta saiu da pista."""
    run_start: float | None = None
    for s in samples:
        if all(w in OFF_TRACK_SURFACES for w in s.surface):
            if run_start is None:
                run_start = s.t
            if s.t - run_start >= CUT_MIN_S:
                return True
        else:
            run_start = None
    return False


def lap_conditions(samples: list[Sample]) -> dict | None:
    """Médias da volta; None quando o jogo não informou nada (gravação sem esses campos)."""
    if not samples:
        return None
    n = len(samples)
    mean = lambda xs: round(sum(xs) / n, 1)  # noqa: E731
    fuel = mean([s.fuel for s in samples])
    front = mean([(s.tire_pressure[0] + s.tire_pressure[1]) / 2 for s in samples])
    rear = mean([(s.tire_pressure[2] + s.tire_pressure[3]) / 2 for s in samples])
    if fuel == 0.0 and front == 0.0 and rear == 0.0:
        return None
    return {
        "fuel_l": fuel,
        "track_c": mean([s.track_temp for s in samples]),
        "ambient_c": mean([s.ambient_temp for s in samples]),
        "press_front_kpa": front,
        "press_rear_kpa": rear,
    }


class LapRecorder:
    def __init__(self, out_dir: Path):
        self.out_dir = Path(out_dir)
        self._info: SessionInfo | None = None
        self._dir: Path | None = None
        self._laps: list[dict] = []
        self._cur: list[Sample] = []
        # lap_dist vem do scoring (~5 Hz) e o número da volta da telemetria (~100 Hz):
        # logo após cruzar a linha, as amostras ainda trazem a distância do fim da
        # volta anterior (o scoring pode até atualizar uma vez antes de zerar).
        # Até a primeira leitura "fresca" da volta, distâncias >= este limite são
        # tratadas como atrasadas.
        self._stale_min: float | None = None
        self._fresh_seen = False
        self._setup = None  # ActiveSetup vigente (ou None)
        self._lap_setup = None  # setup no início da volta em curso
        self._setups: dict[str, dict[str, int]] = {}  # setup_id -> valores (Section.Key -> índice)
        self._longest = 0.0  # maior distância de uma volta já fechada nesta sessão

    def set_setup(self, active) -> None:
        self._setup = active

    @property
    def laps(self) -> list[dict]:
        return list(self._laps)

    @property
    def session_id(self) -> str | None:
        return self._dir.name if self._dir is not None else None

    def feed(self, info: SessionInfo, s: Sample) -> None:
        if info != self._info:
            self._finish_lap(next_t=None)
            self._start_session(info)
        if self._cur:
            first, last = self._cur[0], self._cur[-1]
            if s.lap != first.lap:
                crossed_line = s.lap == first.lap + 1
                self._finish_lap(next_t=s.t if crossed_line else None)
                self._stale_min = last.lap_dist - LAP_DIST_DROP_M if crossed_line else None
                self._fresh_seen = False
            elif (
                s.t < last.t
                or s.t - last.t > MAX_GAP_S
                or (s.lap_dist < last.lap_dist - LAP_DIST_DROP_M and not self._is_stale(last.lap_dist))
            ):
                # Mesmo número de volta, mas houve interrupção (garagem, reinício).
                self._finish_lap(next_t=None)
                self._stale_min = None
                self._fresh_seen = False
        if not self._cur:
            self._lap_setup = self._setup
        if not self._is_stale(s.lap_dist):
            self._fresh_seen = True
        self._cur.append(s)

    def _is_stale(self, lap_dist: float) -> bool:
        return not self._fresh_seen and self._stale_min is not None and lap_dist >= self._stale_min

    def close(self) -> None:
        self._finish_lap(next_t=None)

    def _start_session(self, info: SessionInfo) -> None:
        self._info = info
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"{stamp}_{_safe(info.track_name)}_{_safe(info.vehicle_name)}"
        d = self.out_dir / base
        n = 2
        while d.exists():
            d = self.out_dir / f"{base}_{n}"
            n += 1
        d.mkdir(parents=True)
        self._dir = d
        self._laps = []
        self._longest = 0.0
        self._write_session()

    def _lap_path(self, lap: int) -> Path:
        assert self._dir is not None
        stem = f"lap_{lap:03d}"
        p = self._dir / f"{stem}.csv"
        suffix = ord("b")
        while p.exists():
            p = self._dir / f"{stem}_{chr(suffix)}.csv"
            suffix += 1
        return p

    def _finish_lap(self, next_t: float | None) -> None:
        if not self._cur or self._dir is None:
            self._cur = []
            return
        samples = self._cur
        self._cur = []
        first = samples[0]
        stale_min = self._stale_min
        start_dist = next(
            (x.lap_dist for x in samples if stale_min is None or x.lap_dist < stale_min),
            first.lap_dist,
        )
        # Distância em que a volta terminou (ignorando a cabeça com a distância atrasada da volta
        # anterior). Parar logo depois da linha e ir para a garagem faz o jogo avançar o contador de
        # volta com o carro a poucos metros: isso não é uma volta.
        has_fresh = stale_min is None or any(x.lap_dist < stale_min for x in samples)
        end_dist = samples[-1].lap_dist if has_fresh else 0.0
        complete = (
            next_t is not None
            and start_dist <= MID_LAP_START_M
            and not any(s.in_pits for s in samples)
            and end_dist >= max(MIN_LAP_M, LAP_COVER_FRAC * self._longest)
        )
        if complete:
            self._longest = max(self._longest, end_dist)
        invalid_reason = (
            "invalidada pelo jogo" if any(s.lap_invalid for s in samples)
            else "corte de pista" if cut_detected(samples) else None
        )
        path = self._lap_path(first.lap)
        with open(path, "x", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(_row(first)))
            w.writeheader()
            w.writerows(_row(s) for s in samples)
        self._laps.append(
            {
                "lap": first.lap,
                "file": path.name,
                "complete": complete,
                "invalid": invalid_reason is not None,
                "invalid_reason": invalid_reason,
                "lap_time": (next_t - first.t) if complete else None,
                "setup_id": self._remember_setup(self._lap_setup),
                "setup_label": getattr(self._lap_setup, "label", None),
                "conditions": lap_conditions(samples),
            }
        )
        self._write_session()

    def _remember_setup(self, active) -> str | None:
        sid = getattr(active, "setup_id", None)
        values = getattr(active, "values", None)
        if sid is not None and values:
            self._setups[sid] = {f"{s}.{k}": int(v) for (s, k), v in values.items()}
        return sid

    def _write_session(self) -> None:
        assert self._dir is not None and self._info is not None
        data = {**asdict(self._info), "laps": self._laps, "setups": self._setups}
        final = self._dir / "session.json"
        tmp = self._dir / "session.json.tmp"
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
        # Troca atômica: quem lê (a janela) nunca vê JSON pela metade. No Windows a troca é
        # recusada enquanto um leitor está com o arquivo aberto; tenta de novo por ~1 s.
        for attempt in range(WRITE_RETRIES):
            try:
                os.replace(tmp, final)
                return
            except PermissionError:
                if attempt == WRITE_RETRIES - 1:
                    raise
                time.sleep(WRITE_RETRY_S)
