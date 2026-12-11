"""Zona neutra de balanço do piloto, por carro e pista.

O "normal" é o do próprio piloto: a mediana do balanço em todas as curvas e fases
das voltas do setup base, com uma largura de k desvios padrão (mínimo configurável).
Fica congelada; recalibrar é uma ação manual.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import numpy as np

from .session_analysis import LapAnalysis
from .settings import CoachSettings

Side = Literal["understeer", "oversteer", "neutro"]


@dataclass(frozen=True)
class NeutralZone:
    car: str
    track: str
    center_deg: float
    halfwidth_deg: float
    source_setup: str | None
    laps: int

    @property
    def low(self) -> float:
        return self.center_deg - self.halfwidth_deg

    @property
    def high(self) -> float:
        return self.center_deg + self.halfwidth_deg

    def side(self, balance_deg: float) -> Side:
        if balance_deg > self.high:
            return "understeer"
        if balance_deg < self.low:
            return "oversteer"
        return "neutro"

    def describe(self) -> str:
        return f"{self.low:+.1f}°..{self.high:+.1f}°"

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), "utf-8")

    @classmethod
    def load(cls, path: Path) -> "NeutralZone":
        return cls(**json.loads(Path(path).read_text("utf-8")))


SIDES = ("understeer", "oversteer", "neutro")


def vote_side(balances: list[float], zone: NeutralZone | None) -> tuple[str | None, dict[str, int]]:
    """(lado vencedor, votos por lado). Sem zona ou sem dados o lado é desconhecido (None)."""
    votes = {s: 0 for s in SIDES}
    if zone is None or not balances:
        return None, votes
    for b in balances:
        votes[zone.side(b)] += 1
    top = max(votes.values())
    winners = [s for s in SIDES if votes[s] == top]
    return (winners[0] if len(winners) == 1 else "neutro"), votes


def compute_zone(laps: list[LapAnalysis], car: str, track: str, settings: CoachSettings) -> NeutralZone:
    if len(laps) < 2:
        raise ValueError("a zona neutra precisa de pelo menos 2 voltas válidas")
    values = [
        p.balance_deg
        for lap in laps
        for cs in lap.corners
        for p in cs.phases.values()
        if p.balance_deg is not None
    ]
    if not values:
        raise ValueError("nenhum balanço medido nas voltas")
    arr = np.array(values)
    halfwidth = max(settings.neutral_min_halfwidth_deg, settings.neutral_k * float(np.std(arr)))
    return NeutralZone(car, track, float(np.median(arr)), halfwidth, laps[0].setup_label, len(laps))


def _safe(s: str) -> str:
    return re.sub(r"[^\w.-]+", "_", s).strip("_") or "x"


def zone_path(app_dir: Path, car: str, track: str) -> Path:
    return Path(app_dir) / "neutral" / f"{_safe(car)}__{_safe(track)}.json"
