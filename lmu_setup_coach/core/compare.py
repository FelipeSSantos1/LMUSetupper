"""Comparação de duas versões de setup: consistência, intenções cumpridas e veredito."""

from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from .corner_stats import PHASE_LABEL
from .kerb import KerbMedian, kerb_by_corner
from .neutral_zone import NeutralZone, zone_path
from .session_analysis import LapAnalysis, analyze_session
from .settings import CoachSettings
from .versions import VersionInfo, list_versions

PHASES = ("entrada", "meio", "saida")
Verdict = Literal["melhor", "pior", "inconclusivo"]


@dataclass
class CornerMetrics:
    min_speed_std_kmh: float | None
    brake_point_std_m: float | None
    balance_by_phase: dict[str, float | None]


@dataclass
class VersionMetrics:
    laps: int
    lap_std_s: float | None
    best_lap_s: float | None
    corners: dict[int, CornerMetrics]


@dataclass
class IntentCheck:
    corner: int
    phase: str
    kind: str
    shift_deg: float | None
    ok: bool | None  # None = sem dados para conferir


@dataclass
class KerbCheck:
    corner: int
    axle: str  # "front" | "rear"
    old_vert: float | None  # mediana do p95 da aceleração vertical filtrada, m/s²
    new_vert: float | None
    ok: bool | None  # None = sem zebra suficiente nos dois lados para conferir


@dataclass
class Comparison:
    verdict: Verdict
    reasons: list[str]
    warnings: list[str]
    old: VersionMetrics
    new: VersionMetrics
    intent_checks: list[IntentCheck]
    kerb_checks: list[KerbCheck] = field(default_factory=list)
    old_label: str | None = None
    new_label: str | None = None


def _clean(xs) -> list[float]:
    return [float(x) for x in xs if x is not None and math.isfinite(float(x))]


def _std(xs) -> float | None:
    c = _clean(xs)
    return statistics.stdev(c) if len(c) >= 2 else None


def _mean(xs) -> float | None:
    c = _clean(xs)
    return statistics.fmean(c) if c else None


def version_metrics(laps: list[LapAnalysis]) -> VersionMetrics:
    times = _clean(l.lap_time for l in laps)
    per_corner: dict[int, dict] = {}
    for l in laps:
        for c in l.corners:
            d = per_corner.setdefault(c.corner, {"speed": [], "brake": [], "bal": {p: [] for p in PHASES}})
            speeds = _clean(ph.min_speed_kmh for ph in c.phases.values())
            if speeds:
                d["speed"].append(min(speeds))
            d["brake"].append(c.brake_point_m)
            for p in PHASES:
                if p in c.phases:
                    d["bal"][p].append(c.phases[p].balance_deg)
    corners = {
        n: CornerMetrics(_std(d["speed"]), _std(d["brake"]), {p: _mean(v) for p, v in d["bal"].items()})
        for n, d in per_corner.items()
    }
    return VersionMetrics(len(laps), _std(times), min(times) if times else None, corners)


def _condition_warnings(old: list[dict | None], new: list[dict | None], s: CoachSettings) -> list[str]:
    o = [c for c in old if c]
    n = [c for c in new if c]
    if not o or not n:
        return ["sem dados de condição (combustível, temperatura, pressão) em uma das versões: "
                "compare com cuidado"]
    out = []

    def mean(cs, key):
        return statistics.fmean(c[key] for c in cs if c.get(key) is not None)

    checks = [
        ("fuel_l", s.compare_tol_fuel_l, "combustível médio diferente: {a:.1f} L × {b:.1f} L"),
        ("track_c", s.compare_tol_track_c, "temperatura da pista diferente: {a:.1f} °C × {b:.1f} °C"),
        ("press_front_kpa", s.compare_tol_press_kpa, "pressão dos pneus dianteiros diferente: {a:.0f} × {b:.0f} kPa"),
        ("press_rear_kpa", s.compare_tol_press_kpa, "pressão dos pneus traseiros diferente: {a:.0f} × {b:.0f} kPa"),
    ]
    for key, tol, text in checks:
        try:
            a, b = mean(o, key), mean(n, key)
        except statistics.StatisticsError:
            continue
        if abs(a - b) > tol:
            out.append(text.format(a=a, b=b))
    return out


def _intent_checks(old, new, intents, halfwidth) -> list[IntentCheck]:
    out = []
    for i in intents:
        corner, phase, kind = int(i["corner"]), i["phase"], i["kind"]
        o = old.corners.get(corner)
        n = new.corners.get(corner)
        a = o.balance_by_phase.get(phase) if o else None
        b = n.balance_by_phase.get(phase) if n else None
        if a is None or b is None:
            out.append(IntentCheck(corner, phase, kind, None, None))
            continue
        shift = b - a
        # mais_rotacao quer o balanço descendo (rumo a oversteer); menos_rotacao, subindo.
        went_right_way = -shift if kind == "mais_rotacao" else shift
        out.append(IntentCheck(corner, phase, kind, shift, went_right_way > -halfwidth))
    return out


AXLE_OF_KIND = {"zebra_dianteira": "front", "zebra_traseira": "rear"}


def _kerb_checks(intents, old: dict, new: dict, s: CoachSettings) -> list[KerbCheck]:
    """Só confere; nunca muda o veredito: a zebra de uma curva varia com a linha que o piloto fez."""
    out: list[KerbCheck] = []
    seen: set[tuple[int, str]] = set()
    for i in intents:
        axle = AXLE_OF_KIND.get(i.get("kind"))
        if i.get("phase") != "zebra" or axle is None:
            continue
        key = (int(i["corner"]), axle)
        if key in seen:
            continue
        seen.add(key)
        o, n = old.get(key), new.get(key)
        if o is None or n is None or o.laps < s.kerb_min_laps or n.laps < s.kerb_min_laps:
            out.append(KerbCheck(key[0], axle, o.vert if o else None, n.vert if n else None, None))
            continue
        out.append(KerbCheck(key[0], axle, o.vert, n.vert, n.vert <= o.vert * (1 + s.compare_kerb_tol_frac)))
    return out


def compare_versions(
    old: VersionMetrics,
    new: VersionMetrics,
    intents: list[dict],
    zone: NeutralZone | None,
    conditions_old: list[dict | None],
    conditions_new: list[dict | None],
    settings: CoachSettings,
    kerb_old: dict[tuple[int, str], KerbMedian] | None = None,
    kerb_new: dict[tuple[int, str], KerbMedian] | None = None,
) -> Comparison:
    reasons: list[str] = []
    warnings = _condition_warnings(conditions_old, conditions_new, settings)
    halfwidth = zone.halfwidth_deg if zone else settings.neutral_min_halfwidth_deg
    checks = _intent_checks(old, new, [i for i in intents if i.get("phase") in PHASES], halfwidth)
    kerb = _kerb_checks(intents, kerb_old or {}, kerb_new or {}, settings)

    def done(verdict: Verdict) -> Comparison:
        return Comparison(verdict, reasons, warnings, old, new, checks, kerb)

    need = settings.compare_min_laps
    if old.laps < need or new.laps < need:
        reasons.append(f"poucas voltas válidas: versão antiga {old.laps}, nova {new.laps}; mínimo {need} de cada lado")
        return done("inconclusivo")

    lap_a = None
    if old.lap_std_s and new.lap_std_s is not None:
        drop = (old.lap_std_s - new.lap_std_s) / old.lap_std_s
        lap_a = drop >= settings.compare_std_drop_frac
        reasons.append(f"desvio do tempo de volta {old.lap_std_s:.2f} s → {new.lap_std_s:.2f} s ({-drop * 100:+.0f}%)")

    compared = improved = 0
    for n in sorted(set(old.corners) & set(new.corners)):
        o, c = old.corners[n], new.corners[n]
        dec = inc = known = 0
        for x, y in ((o.min_speed_std_kmh, c.min_speed_std_kmh), (o.brake_point_std_m, c.brake_point_std_m)):
            if x is None or y is None:
                continue
            known += 1
            dec += y < x
            inc += y > x
        if known:
            compared += 1
            improved += dec > inc
    corner_a = None
    if compared:
        corner_a = improved > compared / 2
        reasons.append(f"{improved} de {compared} curvas ficaram mais consistentes (velocidade mínima e ponto de frenagem)")

    a = None if lap_a is None and corner_a is None else bool(lap_a or corner_a)
    for ck in checks:
        if ck.ok is False:
            reasons.append(f"C{ck.corner} {PHASE_LABEL.get(ck.phase, ck.phase)}: o balanço andou {ck.shift_deg:+.2f}° contra o que você pediu")
        elif ck.ok is True:
            reasons.append(f"C{ck.corner} {PHASE_LABEL.get(ck.phase, ck.phase)}: balanço {ck.shift_deg:+.2f}° na direção pedida")
        else:
            reasons.append(f"C{ck.corner} {PHASE_LABEL.get(ck.phase, ck.phase)}: sem dados para conferir a intenção")
    if not checks:
        reasons.append("nenhuma intenção de balanço registrada nessa versão")
    b = all(ck.ok is not False for ck in checks)

    if a is None:
        reasons.append("dados insuficientes para medir consistência")
        return done("inconclusivo")
    if a and b:
        return done("melhor")
    if not a and not b:
        return done("pior")
    return done("inconclusivo")


# --- orquestração -----------------------------------------------------------


def previous_version(versions: list[VersionInfo], new: VersionInfo) -> VersionInfo | None:
    """A versão anterior da mesma linhagem que tem voltas (pula buracos na numeração)."""
    older = [v for v in versions if v.named and v.lineage == new.lineage and v.number < new.number and v.valid_laps]
    return max(older, key=lambda v: (v.number, v.valid_laps), default=None)


def version_laps(recordings_dir: Path, app_dir: Path, version: VersionInfo) -> list[LapAnalysis]:
    by_session: dict[str, set[int]] = {}
    for ref in version.laps:
        by_session.setdefault(ref.session, set()).add(ref.lap)
    out: list[LapAnalysis] = []
    for session, numbers in by_session.items():
        _, laps, _ = analyze_session(Path(recordings_dir) / session, app_dir)
        out += [l for l in laps if l.lap in numbers and l.setup_id == version.setup_id]
    return out


def _intents(setups_root: Path, track: str, label: str) -> list[dict]:
    p = Path(setups_root) / track / f"{label}.json"
    try:
        return list(json.loads(p.read_text("utf-8")).get("intents", []))
    except (OSError, ValueError, AttributeError):
        return []


def compare_by_id(
    recordings_dir: Path, app_dir: Path, setups_root: Path, car: str, track: str,
    old_id: str, new_id: str, settings: CoachSettings,
) -> Comparison:
    if old_id == new_id:
        raise ValueError("escolha duas versões diferentes: é a mesma nos dois lados")
    versions = list_versions(recordings_dir, car, track, setups_root)
    by_id = {v.setup_id: v for v in versions}
    old, new = by_id.get(old_id), by_id.get(new_id)
    if old is None or new is None:
        raise ValueError("versão desconhecida: nenhuma volta válida dela nesta pista e carro")
    for v in (old, new):
        if not v.named:
            raise ValueError("uma das versões está sem nome; salve-a como _Vn antes de comparar")
    zp = zone_path(app_dir, car, track)
    zone = NeutralZone.load(zp) if zp.exists() else None
    old_laps = version_laps(recordings_dir, app_dir, old)
    new_laps = version_laps(recordings_dir, app_dir, new)
    cmp = compare_versions(
        version_metrics(old_laps),
        version_metrics(new_laps),
        _intents(setups_root, track, new.label),
        zone,
        [l.conditions for l in old.laps],
        [l.conditions for l in new.laps],
        settings,
        kerb_by_corner(old_laps),
        kerb_by_corner(new_laps),
    )
    if old.lineage == new.lineage and old.number < new.number - 1:
        cmp.warnings.append(
            f"comparando V{new.number} com V{old.number}: as versões entre elas não têm voltas gravadas")
    cmp.old_label, cmp.new_label = old.label, new.label
    return cmp
