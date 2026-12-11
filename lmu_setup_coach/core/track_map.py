"""Detecção das curvas de uma pista e o mapa de curvas reaproveitado entre voltas."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np

from .lap_data import LapData

LAT_THRESHOLD = 6.0  # m/s² (~0,6 g) — está fazendo curva
SMOOTH_S = 0.5  # média móvel do |accel_lat|
MERGE_GAP_M = 40.0
MIN_LEN_M = 25.0
BRAKE_LOOKBACK_M = 250.0
BRAKE_ON = 0.05
PHASE_MID_FRAC = 0.10
APEX_EDGE_FRAC = 0.10  # menor velocidade nos 10% iniciais/finais = apex na borda

Phase = Literal["entrada", "meio", "saida"]


@dataclass(frozen=True)
class Corner:
    number: int
    start: float
    apex: float
    end: float

    def phase_of(self, d: float) -> Phase | None:
        if d < self.start or d > self.end:
            return None
        m = PHASE_MID_FRAC * (self.end - self.start)
        if d < self.apex - m:
            return "entrada"
        if d <= self.apex + m:
            return "meio"
        return "saida"


def _moving_average(x: np.ndarray, t: np.ndarray, seconds: float) -> np.ndarray:
    dt = float(np.median(np.diff(t))) if len(t) > 1 else 0.01
    n = max(1, int(round(seconds / dt)))
    return np.convolve(x, np.ones(n) / n, mode="same")


def _segments(mask: np.ndarray) -> list[tuple[int, int]]:
    segs, start = [], None
    for i, m in enumerate(mask):
        if m and start is None:
            start = i
        elif not m and start is not None:
            segs.append((start, i - 1))
            start = None
    if start is not None:
        segs.append((start, len(mask) - 1))
    return segs


def detect_corners(lap: LapData) -> list[Corner]:
    d = lap.dist
    a = _moving_average(lap["accel_lat"], lap["t"], SMOOTH_S)
    # Curvas em sequência (Esses, chicanes) trocam o sinal da aceleração lateral:
    # cada direção é uma curva.
    segs = [(s, e, +1) for s, e in _segments(a >= LAT_THRESHOLD)]
    segs += [(s, e, -1) for s, e in _segments(a <= -LAT_THRESHOLD)]
    segs.sort()

    merged: list[list[int]] = []
    for s, e, sign in segs:
        if merged and merged[-1][2] == sign and d[s] - d[merged[-1][1]] < MERGE_GAP_M:
            merged[-1][1] = e
        else:
            merged.append([s, e, sign])
    merged = [m for m in merged if d[m[1]] - d[m[0]] >= MIN_LEN_M]

    brake, speed = lap["brake"], lap["speed"]
    corners = []
    prev_end = -1
    for n, (s, e, _sign) in enumerate(merged, start=1):
        start_i = s
        # A frenagem de uma curva nunca começa dentro da curva anterior.
        lo = max(int(np.searchsorted(d, d[s] - BRAKE_LOOKBACK_M)), prev_end + 1)
        braking = np.nonzero(brake[lo : s + 1] > BRAKE_ON)[0]
        if len(braking):
            k = lo + braking[-1]
            while k - 1 >= lo and brake[k - 1] > BRAKE_ON:
                k -= 1
            start_i = k
        apex_i = s + int(np.argmin(speed[s : e + 1]))
        edge = APEX_EDGE_FRAC * (d[e] - d[s])
        if d[apex_i] - d[s] < edge or d[e] - d[apex_i] < edge:
            # Curva de pé embaixo: a menor velocidade fica na borda; usa o pico lateral.
            apex_i = s + int(np.argmax(np.abs(a[s : e + 1])))
        corners.append(Corner(n, float(d[start_i]), float(d[apex_i]), float(d[e])))
        prev_end = e
    return corners


@dataclass
class TrackMap:
    track_name: str
    length: float
    corners: list[Corner] = field(default_factory=list)

    def corner_at(self, d: float) -> Corner | None:
        for c in self.corners:
            if c.start <= d <= c.end:
                return c
        return None

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"track_name": self.track_name, "length": self.length,
                "corners": [asdict(c) for c in self.corners]}
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")

    @classmethod
    def load(cls, path: Path) -> "TrackMap":
        data = json.loads(Path(path).read_text("utf-8"))
        return cls(data["track_name"], float(data["length"]), [Corner(**c) for c in data["corners"]])


def track_map_path(app_dir: Path, track_name: str) -> Path:
    safe = re.sub(r"[^\w.-]+", "_", track_name).strip("_") or "pista"
    return Path(app_dir) / "tracks" / f"{safe}.json"
