"""Carrega uma volta gravada e calcula a distância percorrida por amostra.

O lap_dist do jogo só atualiza a ~5 Hz; a distância usada na análise é a integral
da velocidade no tempo, escalada para o comprimento da pista.
"""

from __future__ import annotations

import csv
import gzip
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class LapData:
    cols: dict[str, np.ndarray]
    dist: np.ndarray
    length: float

    def __getitem__(self, name: str) -> np.ndarray:
        return self.cols[name]

    def has(self, name: str) -> bool:
        return name in self.cols


def _to_float(v: str) -> float:
    if v == "True":
        return 1.0
    if v == "False":
        return 0.0
    return float(v)


def load_lap(path: Path, track_length: float | None = None) -> LapData:
    path = Path(path)
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        data = np.array([[_to_float(v) for v in row] for row in reader], dtype=float)
    cols = {name: data[:, i] for i, name in enumerate(header)}

    t, v = cols["t"], cols["speed"]
    raw = np.concatenate([[0.0], np.cumsum(np.diff(t) * (v[1:] + v[:-1]) / 2.0)])
    length = float(track_length) if track_length is not None else float(np.max(cols["lap_dist"]))
    total = raw[-1]
    dist = raw * (length / total) if total > 0 else raw
    return LapData(cols=cols, dist=dist, length=length)
