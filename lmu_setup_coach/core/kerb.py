"""Zebras por curva e eixo, resumidas entre as voltas de um setup."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .session_analysis import LapAnalysis
from .settings import CoachSettings

AXLES = ("front", "rear")


@dataclass(frozen=True)
class KerbMedian:
    vel: float  # m/s, mediana do p95 da velocidade da suspensão
    vert: float  # m/s², mediana do p95 da aceleração vertical filtrada
    laps: int  # voltas que tocaram a zebra com esse eixo


def kerb_by_corner(laps: list[LapAnalysis]) -> dict[tuple[int, str], KerbMedian]:
    """Chave (curva, "front"|"rear"); só entram curvas em que alguma volta tocou a zebra com o eixo."""
    found: dict[tuple[int, str], list] = {}
    for l in laps:
        for cs in l.corners:
            for axle in AXLES:
                k = getattr(cs.kerb, axle)
                if k is not None:
                    found.setdefault((cs.corner, axle), []).append(k)
    return {
        key: KerbMedian(float(np.median([k.susp_vel_p95 for k in ks])), float(np.median([k.vert_p95 for k in ks])), len(ks))
        for key, ks in found.items()
    }


def is_strong(k: KerbMedian, s: CoachSettings) -> bool:
    return k.vel >= s.kerb_vel_max or k.vert >= s.kerb_vert_max


def is_calm(k: KerbMedian, s: CoachSettings) -> bool:
    return k.vel < s.kerb_calm_factor * s.kerb_vel_max and k.vert < s.kerb_calm_factor * s.kerb_vert_max


def kerb_rows(laps: list[LapAnalysis], s: CoachSettings) -> list[dict]:
    rows = [
        {"corner": c, "axle": axle, "vel": k.vel, "vert": k.vert, "laps": k.laps, "strong": is_strong(k, s)}
        for (c, axle), k in kerb_by_corner(laps).items()
    ]
    return sorted(rows, key=lambda r: (r["corner"], AXLES.index(r["axle"])))
