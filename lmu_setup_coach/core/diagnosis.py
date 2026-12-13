"""Diagnóstico por curva e fase: métricas da volta + sensações do piloto -> problemas."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

import numpy as np

from .feelings import Feelings, intent_of
from .kerb import AXLES, is_strong, kerb_by_corner
from .neutral_zone import NeutralZone, vote_side
from .session_analysis import LapAnalysis
from .settings import CoachSettings

PHASES = ("entrada", "meio", "saida")
FEELING_WEIGHT = 2.0
DATA_WEIGHT = 1.0
MIN_LAPS_SAME_SIDE = 2


@dataclass
class Problem:
    category: Literal["assoalho", "balanco", "tracao", "zebra"]
    corner: int
    phase: str
    kind: str  # mais_rotacao | menos_rotacao | folga_dianteira | folga_traseira | patinacao | zebra_dianteira | zebra_traseira
    source: Literal["sensacao", "dados"]
    weight: float
    evidence: str
    min_speed_kmh: float | None


def select_laps(laps: list[LapAnalysis]) -> list[LapAnalysis]:
    """Só as voltas do setup da última volta: nunca misturar setups. Setup
    desconhecido (None): só a sequência final de voltas desconhecidas, porque
    voltas desconhecidas separadas por um setup conhecido podem ser setups diferentes."""
    if not laps:
        return []
    sid = laps[-1].setup_id
    if sid is None:
        tail = []
        for l in reversed(laps):
            if l.setup_id is not None:
                break
            tail.append(l)
        return tail[::-1]
    return [l for l in laps if l.setup_id == sid]


DERIVED_VERSION = re.compile(r"_V\d+$")


def calibration_laps(laps: list[LapAnalysis]) -> list[LapAnalysis]:
    """Voltas para calibrar a zona: as do setup base original da sessão (o último
    setup cujo nome não termina em _V2, _V3…), mesmo que uma versão derivada tenha
    vindo depois. Só versões derivadas: recusa. Setups desconhecidos: a regra de
    sempre (o setup da última volta)."""
    known = [l for l in laps if l.setup_label]
    base = [l for l in known if not DERIVED_VERSION.search(l.setup_label)]
    if base:
        sid = base[-1].setup_id
        return [l for l in laps if l.setup_id == sid]
    if known:
        raise ValueError(
            "esta sessão só tem versões derivadas (_V2, _V3…); calibre numa sessão com o setup base original"
        )
    return select_laps(laps)


def _corner_min_speed(laps: list[LapAnalysis], number: int) -> float | None:
    speeds = [
        p.min_speed_kmh
        for l in laps
        for cs in l.corners
        if cs.corner == number
        for p in cs.phases.values()
        if p.min_speed_kmh is not None
    ]
    return min(speeds) if speeds else None


def felt_map(laps: list[LapAnalysis], feelings: Feelings) -> dict[tuple[int, str], str]:
    """Sensações das voltas deste setup por (curva, fase); a última volta marcada vale."""
    lap_numbers = {l.lap for l in laps}
    felt: dict[tuple[int, str], str] = {}
    for lap_n in sorted(feelings):
        if lap_n not in lap_numbers:
            continue
        for c, phases in feelings[lap_n].items():
            for ph, f in phases.items():
                felt[(c, ph)] = f
    return felt


def diagnose(
    laps: list[LapAnalysis], zone: NeutralZone, feelings: Feelings, settings: CoachSettings
) -> list[Problem]:
    laps = select_laps(laps)
    corners = sorted({cs.corner for l in laps for cs in l.corners})
    felt = felt_map(laps, feelings)

    kerbs = kerb_by_corner(laps)
    out: list[Problem] = []
    for c in corners:
        vmin = _corner_min_speed(laps, c)
        for ph in PHASES:
            stats = [cs.phases[ph] for l in laps for cs in l.corners if cs.corner == c]

            if (c, ph) in felt:
                f = felt[(c, ph)]
                if f != "neutro":  # "ok" vence os dados: o piloto disse que essa fase foi boa
                    out.append(Problem("balanco", c, ph, intent_of(f), "sensacao", FEELING_WEIGHT, f"você: {f}", vmin))
            else:
                bal = [p.balance_deg for p in stats if p.balance_deg is not None]
                if bal:
                    # O que o piloto fez na maioria das voltas (a mesma regra da volta virtual).
                    side, votes = vote_side(bal, zone)
                    if side in ("understeer", "oversteer") and votes[side] >= MIN_LAPS_SAME_SIDE:
                        kind = "mais_rotacao" if side == "understeer" else "menos_rotacao"
                        ev = f"balanço {float(np.median(bal)):+.2f}° (zona {zone.describe()})"
                        out.append(Problem("balanco", c, ph, kind, "dados", DATA_WEIGHT, ev, vmin))

            floors = [(p.floor_clearance_mm, p.floor_axle) for p in stats if p.floor_clearance_mm is not None]
            if floors:
                mm, axle = min(floors, key=lambda x: x[0])
                if mm < settings.floor_min_mm:
                    kind = "folga_dianteira" if axle != "rear" else "folga_traseira"
                    ev = f"folga {mm:.0f} mm (mínimo {settings.floor_min_mm:.0f} mm)"
                    out.append(Problem("assoalho", c, ph, kind, "dados", DATA_WEIGHT, ev, vmin))

            if ph == "saida":
                spins = [p.wheelspin_max for p in stats if p.wheelspin_max is not None]
                if spins and float(np.median(spins)) > settings.wheelspin_max:
                    ev = f"patinação {float(np.median(spins)) * 100:.0f}% (máximo {settings.wheelspin_max * 100:.0f}%)"
                    out.append(Problem("tracao", c, ph, "patinacao", "dados", DATA_WEIGHT, ev, vmin))

        zebra_felt = felt.get((c, "zebra"))
        for axle in AXLES:
            k = kerbs.get((c, axle))
            if k is None:
                continue  # sem dado de zebra nesse eixo: nada a medir nem a ajustar
            name = "dianteira" if axle == "front" else "traseira"
            measured = f"{k.vel:.2f} m/s na suspensão, {k.vert:.1f} m/s² vertical"
            if zebra_felt == "instavel":  # a sensação vale mais que os dados, como no balanço
                out.append(Problem("zebra", c, "zebra", f"zebra_{name}", "sensacao", FEELING_WEIGHT,
                                   f"você: instável na zebra ({name}: {measured})", vmin))
            elif zebra_felt is None and k.laps >= settings.kerb_min_laps and is_strong(k, settings):
                ev = f"zebra {name}: {measured} (limites {settings.kerb_vel_max:.2f} m/s / {settings.kerb_vert_max:.1f} m/s²)"
                out.append(Problem("zebra", c, "zebra", f"zebra_{name}", "dados", DATA_WEIGHT, ev, vmin))
    return out
