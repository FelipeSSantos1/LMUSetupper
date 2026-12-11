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


def fresh_length(lap_dist: np.ndarray, drop_m: float = 100.0) -> float:
    """Maior distância da volta, sem a cabeça atrasada: logo depois da linha as primeiras amostras ainda
    trazem a distância do fim da volta anterior, e só depois ela cai para perto de zero."""
    ld = np.asarray(lap_dist, dtype=float)
    if ld.size == 0:
        return 0.0
    drops = np.nonzero(np.diff(ld) < -drop_m)[0]
    start = int(drops[0]) + 1 if drops.size else 0
    return float(np.max(ld[start:]))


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
    length = float(track_length) if track_length is not None else fresh_length(cols["lap_dist"])
    total = raw[-1]
    dist = raw * (length / total) if total > 0 else raw
    return LapData(cols=cols, dist=dist, length=length)
