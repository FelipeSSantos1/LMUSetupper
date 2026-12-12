"""Oportunidades: onde a telemetria mostra margem para deixar o carro mais baixo ou mais duro.

Ficam numa lista separada dos problemas e nunca contrariam uma sensação marcada. A telemetria mostra que
há margem; se o carro fica mais rápido, só a comparação de versões e a sensação do piloto dizem.
"""

from __future__ import annotations

from .diagnosis import Problem
from .kerb import is_calm, kerb_by_corner
from .rules import INTENT_SIGN, PARAMS, Proposal, _contradicts, _fits, _reserved, build_proposal
from .session_analysis import LapAnalysis
from .settings import CoachSettings
from .setup_ranges import KnownRange
from .svm import SvmDocument

MAX_OPPORTUNITIES = 2
AXLE_WHEELS = {"front": (0, 1), "rear": (2, 3)}  # ordem das rodas em packer_frac: fl, fr, rl, rr
AXLE_NAME = {"front": "dianteiro", "rear": "traseiro"}


def axle_margins(laps: list[LapAnalysis]) -> dict[str, float | None]:
    """Menor folga no asfalto de cada eixo (mm) em todas as curvas, fases e voltas."""
    out: dict[str, float | None] = {"front": None, "rear": None}
    for l in laps:
        for cs in l.corners:
            for p in cs.phases.values():
                for axle, v in (("front", p.front_clearance_mm), ("rear", p.rear_clearance_mm)):
                    if v is not None and (out[axle] is None or v < out[axle]):
                        out[axle] = v
    return out


def stop_contact(laps: list[LapAnalysis]) -> dict[str, bool]:
    """Alguma roda do eixo chegou ao batente (packer) em alguma volta."""
    out = {"front": False, "rear": False}
    for l in laps:
        for cs in l.corners:
            for p in cs.phases.values():
                for axle, idx in AXLE_WHEELS.items():
                    if any(p.packer_frac[i] > 0 for i in idx):
                        out[axle] = True
    return out


def find_opportunities(
    laps: list[LapAnalysis],
    problems: list[Problem],
    base_doc: SvmDocument,
    ranges: dict[tuple[str, str], KnownRange],
    settings: CoachSettings,
    proposals: list[Proposal] | tuple = (),
) -> list[Proposal]:
    """proposals: o que já está proposto; uma oportunidade nunca mexe numa chave que uma proposta já mexe."""
    taken = {(c.section, c.key) for p in proposals for c in p.changes}
    felt = [(p.phase, INTENT_SIGN[p.kind]) for p in problems if p.source == "sensacao" and p.kind in INTENT_SIGN]
    reserved = _reserved(problems)  # eixos com problema de assoalho
    out: list[Proposal] = []

    margins = axle_margins(laps)
    need = settings.floor_min_mm + settings.opportunity_margin_mm
    front, rear = margins["front"], margins["rear"]
    if (
        front is not None and rear is not None and front >= need and rear >= need
        and not ({"front_ride", "rear_ride"} & reserved)
        and _fits("ride_pair", -1, base_doc, ranges)
        and not taken & set(PARAMS["ride_pair"].keys)
    ):
        reason = (f"folga mínima {front:.0f} mm na frente e {rear:.0f} mm atrás (limite {settings.floor_min_mm:.0f} mm): "
                  "dá para descer o carro 1 clique nos dois eixos")
        out.append(build_proposal("ride_pair", -1, base_doc, [reason], [], [], "oportunidade", 0.0))

    kerbs = kerb_by_corner(laps)
    contact = stop_contact(laps)
    for axle, param in (("front", "front_spring"), ("rear", "rear_spring")):
        if param in reserved or contact[axle] or taken & set(PARAMS[param].keys):
            continue
        if not all(is_calm(k, settings) for (_, a), k in kerbs.items() if a == axle):
            continue
        if not _fits(param, 1, base_doc, ranges) or _contradicts(param, 1, felt):
            continue
        reason = f"sem contato com o batente e zebras calmas no eixo {AXLE_NAME[axle]}"
        out.append(build_proposal(param, 1, base_doc, [reason], [], [], "oportunidade", 0.0))
    return out[: min(MAX_OPPORTUNITIES, settings.max_changes)]
