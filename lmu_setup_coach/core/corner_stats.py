"""Métricas por curva e fase (entrada / meio / saída) de uma volta."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .lap_data import LapData
from .track_map import PHASE_MID_FRAC, Corner, TrackMap

PHASES = ("entrada", "meio", "saida")
W = ("fl", "fr", "rl", "rr")
MIN_SPEED_FOR_BALANCE = 15.0  # m/s
BRAKE_POINT_ON = 0.1
BRAKE_LOOKBACK_M = 300.0
PACKER_MARGIN_M = 0.002
ASPHALT = (0.0, 1.0)  # surface: seco, molhado


@dataclass
class PhaseStats:
    balance_deg: float | None  # + understeer, − oversteer
    min_speed_kmh: float
    wheelspin_max: float | None
    floor_clearance_mm: float | None
    packer_frac: tuple[float, float, float, float]


@dataclass
class CornerStats:
    corner: int
    brake_point_m: float | None  # relativo ao apex (negativo = antes)
    phases: dict[str, PhaseStats] = field(default_factory=dict)


PACKER_MIN_ABOVE_MEDIAN_M = 0.005


def packer_limits(laps: list[LapData]) -> tuple[float | None, ...]:
    """Curso máximo de cada roda nas voltas = batente (packer).

    Uma roda cujo máximo mal passa da mediana nunca chegou a um batente: None.
    """
    out = []
    for w in W:
        x = np.concatenate([lap[f"susp_deflection_{w}"] for lap in laps])
        top = float(np.max(x))
        out.append(top if top - float(np.median(x)) >= PACKER_MIN_ABOVE_MEDIAN_M else None)
    return tuple(out)


def _phase_masks(d: np.ndarray, c: Corner) -> dict[str, np.ndarray]:
    m = PHASE_MID_FRAC * (c.end - c.start)
    return {
        "entrada": (d >= c.start) & (d < c.apex - m),
        "meio": (d >= c.apex - m) & (d <= c.apex + m),
        "saida": (d > c.apex + m) & (d <= c.end),
    }


def _phase_stats(lap: LapData, mask: np.ndarray, phase: str, packer) -> PhaseStats:
    speed = lap["speed"][mask]
    if not len(speed):
        return PhaseStats(None, float("nan"), None, None, (0.0, 0.0, 0.0, 0.0))

    fast = speed > MIN_SPEED_FOR_BALANCE
    balance = None
    if fast.any():
        front = (np.abs(lap["slip_angle_fl"][mask]) + np.abs(lap["slip_angle_fr"][mask])) / 2
        rear = (np.abs(lap["slip_angle_rl"][mask]) + np.abs(lap["slip_angle_rr"][mask])) / 2
        balance = float(np.degrees(np.mean((front - rear)[fast])))

    wheelspin = None
    if phase == "saida" and lap.has("wheel_speed_rl") and lap.has("long_ground_vel_rl"):
        slips = []
        for w in ("rl", "rr"):
            v = np.abs(lap[f"long_ground_vel_{w}"][mask])
            slips.append((lap[f"wheel_speed_{w}"][mask] - v) / np.maximum(v, 1.0))
        wheelspin = float(np.max((slips[0] + slips[1]) / 2))

    on_asphalt = np.ones(int(mask.sum()), dtype=bool)
    for w in W:
        on_asphalt &= np.isin(lap[f"surface_{w}"][mask], ASPHALT)
    clearance = None
    if on_asphalt.any():
        h = np.minimum(lap["front_ride_height"][mask], lap["rear_ride_height"][mask])
        clearance = float(np.min(h[on_asphalt]) * 1000.0)

    frac = tuple(
        0.0 if packer[i] is None
        else float(np.mean(lap[f"susp_deflection_{w}"][mask] >= packer[i] - PACKER_MARGIN_M))
        for i, w in enumerate(W)
    )
    return PhaseStats(balance, float(np.min(speed) * 3.6), wheelspin, clearance, frac)  # type: ignore[arg-type]


def corner_stats(lap: LapData, track: TrackMap, packer) -> list[CornerStats]:
    d = lap.dist
    out = []
    prev_end = -np.inf
    for c in track.corners:
        lo = max(c.start - BRAKE_LOOKBACK_M, prev_end)
        window = (d >= lo) & (d <= c.apex) & (lap["brake"] > BRAKE_POINT_ON)
        brake_point = float(d[np.argmax(window)] - c.apex) if window.any() else None
        masks = _phase_masks(d, c)
        out.append(CornerStats(c.number, brake_point,
                               {p: _phase_stats(lap, masks[p], p, packer) for p in PHASES}))
        prev_end = c.end
    return out
