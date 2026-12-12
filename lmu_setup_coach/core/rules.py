"""Regras offline: problemas por curva/fase -> até N mudanças pequenas e viáveis.

Convenções (verificadas nos .svm do Felipe): +1 índice = barra mais dura, balanço de
freio mais para trás (RearBrake), mais asa, mais preload, mais TC, mais altura/packer,
mola mais dura, damper mais duro ("0 (soft)" .. "29 (hard)"), mais toe-in (-0.12 deg ->
0.00 deg) e camber menos negativo (-2.4 deg -> -2.0 deg).

Os efeitos de rotação de barras, balanço de freio, diferencial, asa e TC vêm de conhecimento
geral de setup de GT3. Os de toe, camber, dampers, molas e packers também são teoria
(transferência de carga e grip por eixo), não saem dos dados do piloto: por isso entram
depois dos ajustes comuns na ordem de preferência, e a comparação V1 x V2 confere o resultado.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .diagnosis import Problem
from .settings import CoachSettings
from .setup_ranges import KnownRange
from .setup_store import ChangeRecord
from .svm import SvmDocument, is_adjustable

CATEGORY_ORDER = ("assoalho", "balanco", "tracao")
INTENT_SIGN = {"mais_rotacao": 1, "menos_rotacao": -1}


@dataclass(frozen=True)
class ParamInfo:
    keys: tuple[tuple[str, str], ...]
    label: str
    rotation: dict[str, int] = field(default_factory=dict)  # efeito de +1 índice por fase
    high_speed_only: bool = False


def _axle(side: str, key: str) -> tuple[tuple[str, str], ...]:
    return ((f"{side}LEFT", key), (f"{side}RIGHT", key))


PARAMS: dict[str, ParamInfo] = {
    "front_arb": ParamInfo((("SUSPENSION", "FrontAntiSway"),), "Barra estabilizadora dianteira",
                           {"entrada": -1, "meio": -1, "saida": -1}),
    "rear_arb": ParamInfo((("SUSPENSION", "RearAntiSway"),), "Barra estabilizadora traseira",
                          {"entrada": 1, "meio": 1, "saida": 1}),
    "brake_bias": ParamInfo((("CONTROLS", "RearBrake"),), "Balanço de freio (para trás)", {"entrada": 1}),
    "diff_preload": ParamInfo((("DRIVELINE", "DiffPreload"),), "Preload do diferencial",
                              {"entrada": -1, "saida": -1}),
    "rear_wing": ParamInfo((("REARWING", "RW"),), "Asa traseira", {"meio": -1}, high_speed_only=True),
    "tc_map": ParamInfo((("CONTROLS", "TractionControlMap"),), "Controle de tração", {"saida": -1}),
    "front_ride": ParamInfo(_axle("FRONT", "RideHeight"), "Altura dianteira"),
    "front_packer": ParamInfo(_axle("FRONT", "Packer"), "Packer dianteiro", {"entrada": -1, "meio": -1}),
    "front_spring": ParamInfo(_axle("FRONT", "Spring"), "Mola dianteira", {"meio": -1, "saida": -1}),
    "rear_ride": ParamInfo(_axle("REAR", "RideHeight"), "Altura traseira"),
    "rear_packer": ParamInfo(_axle("REAR", "Packer"), "Packer traseiro", {"meio": 1, "saida": 1}),
    "rear_spring": ParamInfo(_axle("REAR", "Spring"), "Mola traseira", {"meio": 1, "saida": 1}),
    # +1 = mais toe-in (menos toe-out): dianteiro responde menos na entrada, traseiro fica mais estável
    "front_toe": ParamInfo((("SUSPENSION", "FrontToeIn"),), "Toe-in dianteiro", {"entrada": -1}),
    "rear_toe": ParamInfo((("SUSPENSION", "RearToeIn"),), "Toe-in traseiro", {"entrada": -1, "saida": -1}),
    # +1 = camber menos negativo: menos grip lateral no eixo que recebe a mudança
    "front_camber": ParamInfo(_axle("FRONT", "Camber"), "Camber dianteiro", {"meio": -1}),
    "rear_camber": ParamInfo(_axle("REAR", "Camber"), "Camber traseiro", {"meio": 1, "saida": 1}),
}

# Dampers: +1 = mais duro. Um eixo com amortecimento mais duro recebe a transferência de carga
# do transiente de forma mais brusca e perde grip ali: dianteiro mais duro = menos rotação na
# entrada, traseiro mais duro = mais rotação. Os fast mexem mais em zebras e ondulações que no
# balanço; entram no catálogo da IA, mas as regras só usam os slow.
for _axle_name, _side, _sign in (("front", "FRONT", -1), ("rear", "REAR", 1)):
    for _name, _key, _label in (
        ("slow_bump", "SlowBump", "slow bump"), ("slow_rebound", "SlowRebound", "slow rebound"),
        ("fast_bump", "FastBump", "fast bump"), ("fast_rebound", "FastRebound", "fast rebound"),
    ):
        PARAMS[f"{_axle_name}_{_name}"] = ParamInfo(
            _axle(_side, _key), f"Damper {_label} {'dianteiro' if _axle_name == 'front' else 'traseiro'}",
            {"entrada": _sign},
        )

# (kind, fase) -> candidatos em ordem de preferência: (param, sinal do delta)
CANDIDATES: dict[tuple[str, str | None], list[tuple[str, int]]] = {
    ("mais_rotacao", "entrada"): [
        ("brake_bias", 1), ("front_arb", -1), ("diff_preload", -1), ("front_toe", -1),
        ("front_slow_bump", -1), ("rear_slow_bump", 1), ("front_slow_rebound", -1), ("rear_slow_rebound", 1),
        ("front_packer", -1),
    ],
    ("mais_rotacao", "meio"): [
        ("rear_wing", -1), ("front_arb", -1), ("rear_arb", 1), ("front_camber", -1), ("rear_camber", 1),
        ("rear_packer", 1), ("front_packer", -1), ("rear_spring", 1), ("front_spring", -1),
    ],
    ("mais_rotacao", "saida"): [
        ("diff_preload", -1), ("front_arb", -1), ("rear_toe", -1), ("rear_camber", 1),
        ("rear_packer", 1), ("rear_spring", 1), ("front_spring", -1),
    ],
    ("menos_rotacao", "entrada"): [
        ("brake_bias", -1), ("diff_preload", 1), ("rear_arb", -1), ("front_toe", 1), ("rear_toe", 1),
        ("front_slow_bump", 1), ("rear_slow_bump", -1), ("front_slow_rebound", 1), ("rear_slow_rebound", -1),
        ("front_packer", 1),
    ],
    ("menos_rotacao", "meio"): [
        ("rear_wing", 1), ("rear_arb", -1), ("front_arb", 1), ("front_camber", 1), ("rear_camber", -1),
        ("rear_packer", -1), ("front_packer", 1), ("rear_spring", -1), ("front_spring", 1),
    ],
    ("menos_rotacao", "saida"): [
        ("rear_arb", -1), ("tc_map", 1), ("diff_preload", 1), ("rear_toe", 1), ("rear_camber", -1),
        ("rear_packer", -1), ("rear_spring", -1), ("front_spring", 1),
    ],
    ("folga_dianteira", None): [("front_ride", 1), ("front_packer", 1), ("front_spring", 1)],
    ("folga_traseira", None): [("rear_ride", 1), ("rear_packer", 1), ("rear_spring", 1)],
    ("patinacao", None): [("tc_map", 1), ("rear_arb", -1)],
}


@dataclass
class Proposal:
    param: str
    label: str
    delta: int
    changes: list[ChangeRecord]
    reasons: list[str]
    score: float
    category: str = "balanco"
    sources: list[Problem] = field(default_factory=list)  # problemas que esta mudança atende


def _candidates(p: Problem) -> list[tuple[str, int]]:
    return CANDIDATES.get((p.kind, p.phase)) or CANDIDATES.get((p.kind, None), [])


def _fits(param: str, delta: int, doc: SvmDocument, ranges: dict[tuple[str, str], KnownRange]) -> bool:
    for key in PARAMS[param].keys:
        line = doc.get(*key)
        r = ranges.get(key)
        if line is None or not is_adjustable(line) or r is None or r.max_index <= r.min_index:
            return False
        if not r.min_index <= line.index + delta <= r.max_index:
            return False
    return True


def _contradicts(param: str, delta: int, felt: list[tuple[str, int]]) -> bool:
    rot = PARAMS[param].rotation
    for phase, sign in felt:
        effect = rot.get(phase, 0) * delta
        if effect and (effect > 0) != (sign > 0):
            return True
    return False


def _viable(param, delta, problem, doc, ranges, felt, settings) -> bool:
    info = PARAMS[param]
    if info.high_speed_only and (problem.min_speed_kmh is None or problem.min_speed_kmh < settings.high_speed_kmh):
        return False
    return _fits(param, delta, doc, ranges) and not _contradicts(param, delta, felt)


def _drop_opposed(problems: list[Problem]) -> list[Problem]:
    """Na mesma fase, pedidos opostos de rotação não cabem numa mudança global.
    Se o piloto marcou sensação na fase, decidem as sensações (os dados opostos saem);
    senão, fica o lado dos dados com mais peso. Empate descarta os dois lados."""
    keep = []
    for phase in {p.phase for p in problems if p.kind in INTENT_SIGN}:
        same = [p for p in problems if p.kind in INTENT_SIGN and p.phase == phase]
        felt = [p for p in same if p.source == "sensacao"]
        net = sum(INTENT_SIGN[p.kind] * p.weight for p in (felt or same))
        if net:
            keep += [p for p in same if INTENT_SIGN[p.kind] * net > 0]
    return [p for p in problems if p.kind not in INTENT_SIGN] + keep


def propose(
    problems: list[Problem],
    base_doc: SvmDocument,
    ranges: dict[tuple[str, str], KnownRange],
    settings: CoachSettings,
) -> list[Proposal]:
    felt = [(p.phase, INTENT_SIGN[p.kind]) for p in problems if p.source == "sensacao" and p.kind in INTENT_SIGN]
    votes: dict[tuple[str, int], list[Problem]] = {}
    for p in sorted(_drop_opposed(problems), key=lambda p: (p.corner, p.phase)):
        for param, sign in _candidates(p):
            if _viable(param, sign, p, base_doc, ranges, felt, settings):
                votes.setdefault((param, sign), []).append(p)
                break

    proposals = []
    for param in {k[0] for k in votes}:
        up, down = votes.get((param, 1), []), votes.get((param, -1), [])
        net = sum(p.weight for p in up) - sum(p.weight for p in down)
        if not net:
            continue
        sign, voters = (1, up) if net > 0 else (-1, down)
        delta = 2 * sign if len(voters) >= 3 and _fits(param, 2 * sign, base_doc, ranges) else sign
        category = min((p.category for p in voters), key=CATEGORY_ORDER.index)
        reasons = [f"C{p.corner} {p.phase}: {p.evidence}" for p in voters]
        corners = [f"C{p.corner} {p.phase}" for p in voters]
        changes = [
            ChangeRecord(s, k, base_doc.get(s, k).index, base_doc.get(s, k).index + delta,
                         "; ".join(reasons), corners, "regra")
            for s, k in PARAMS[param].keys
        ]
        proposals.append(Proposal(param, PARAMS[param].label, delta, changes, reasons, abs(net), category, voters))

    proposals.sort(key=lambda p: (CATEGORY_ORDER.index(p.category), -p.score, p.param))
    return proposals[: settings.max_changes]


def validate(
    proposals: list[Proposal],
    base_doc: SvmDocument,
    ranges: dict[tuple[str, str], KnownRange],
    felt_problems: list[Problem],
    settings: CoachSettings,
) -> list[str]:
    """Erros de uma proposta (das regras ou da IA). Lista vazia = válida."""
    errors = []
    if len(proposals) > settings.max_changes:
        errors.append(f"{len(proposals)} mudanças (máximo {settings.max_changes})")
    felt = [(p.phase, INTENT_SIGN[p.kind]) for p in felt_problems if p.source == "sensacao" and p.kind in INTENT_SIGN]
    for prop in proposals:
        if prop.param not in PARAMS:
            errors.append(f"parâmetro desconhecido: {prop.param}")
            continue
        if _contradicts(prop.param, prop.delta, felt):
            errors.append(f"{prop.label}: contraria uma sensação marcada")
        for c in prop.changes:
            line = base_doc.get(c.section, c.key)
            r = ranges.get((c.section, c.key))
            if line is None or not is_adjustable(line):
                errors.append(f"{c.section}.{c.key}: não ajustável")
            elif r is None or not r.min_index <= c.new_index <= r.max_index:
                errors.append(f"{c.section}.{c.key}: índice {c.new_index} fora da faixa")
            elif abs(c.new_index - line.index) > 2 or c.new_index == line.index:
                errors.append(f"{c.section}.{c.key}: passo {c.new_index - line.index} inválido")
    return errors
