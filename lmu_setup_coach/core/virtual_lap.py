"""Volta virtual: a volta "típica" do piloto, curva a curva e fase a fase, a partir de várias voltas.

Em cada curva e fase vale o lado (understeer, oversteer ou neutro) que o piloto fez na maioria das
voltas; empate vira neutro. Os números mostrados são a mediana, que uma volta ruim não puxa.
"""

from __future__ import annotations

import numpy as np

from .diagnosis import PHASES, select_laps
from .kerb import kerb_by_corner
from .neutral_zone import NeutralZone, vote_side  # noqa: F401  (vote_side é re-exportado)
from .session_analysis import LapAnalysis

MIN_VIRTUAL_LAPS = 2


def _median(values: list[float | None]) -> float | None:
    clean = [float(v) for v in values if v is not None]
    return float(np.median(clean)) if clean else None


def virtual_lap(laps: list[LapAnalysis], zone: NeutralZone | None, feelings: dict) -> dict:
    """Mesmo formato do detalhe de uma volta, com 'virtual': True e 'lap': None."""
    chosen = select_laps(laps)
    if len(chosen) < MIN_VIRTUAL_LAPS:
        raise ValueError(
            f"a volta virtual precisa de pelo menos {MIN_VIRTUAL_LAPS} voltas válidas do mesmo setup "
            f"(há {len(chosen)})"
        )
    numbers = [l.lap for l in chosen]
    felt: dict[tuple[int, str], str] = {}
    for n in sorted(feelings):
        if n in numbers:
            for c, phases in feelings[n].items():
                for ph, f in phases.items():
                    felt[(c, ph)] = f  # a última volta marcada vale

    kerbs = kerb_by_corner(chosen)
    corners = []
    for number in sorted({cs.corner for l in chosen for cs in l.corners}):
        per_lap = [cs for l in chosen for cs in l.corners if cs.corner == number]
        phases = {}
        for name in PHASES:
            stats = [cs.phases[name] for cs in per_lap]
            balances = [p.balance_deg for p in stats if p.balance_deg is not None]
            side, votes = vote_side(balances, zone)
            floors = [p.floor_clearance_mm for p in stats if p.floor_clearance_mm is not None]
            phases[name] = {
                "balance_deg": _median(balances),
                "side": side,
                "votes": votes,
                "laps": len(balances),
                "min_speed_kmh": _median([p.min_speed_kmh for p in stats]),
                "wheelspin_max": _median([p.wheelspin_max for p in stats]),
                "floor_clearance_mm": min(floors) if floors else None,
                "feeling": felt.get((number, name)),
            }
        kerb = {a: (None if (number, a) not in kerbs else {"vel": kerbs[(number, a)].vel, "vert": kerbs[(number, a)].vert})
                for a in ("front", "rear")}
        corners.append({"n": number, "brake_point_m": _median([cs.brake_point_m for cs in per_lap]), "phases": phases,
                        "kerb": kerb, "zebra_feeling": felt.get((number, "zebra"))})
    return {
        "lap": None,
        "virtual": True,
        "laps": numbers,
        "lap_time": _median([l.lap_time for l in chosen]),
        "setup_label": chosen[-1].setup_label,
        "corners": corners,
    }
