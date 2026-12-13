"""Orquestra as Sugestões de uma sessão: análise -> zona neutra -> diagnóstico -> regras."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .active_setup import INDEX_MISMATCH_KEYS
from .diagnosis import DERIVED_VERSION, Problem, calibration_laps, diagnose, felt_map, select_laps
from .feelings import load_feelings
from .kerb import kerb_by_corner, kerb_rows
from .known_ranges import known_ranges
from .neutral_zone import NeutralZone, compute_zone, zone_path
from .opportunities import axle_margins, find_opportunities
from .rules import Proposal, propose, validate
from .session_analysis import LapAnalysis, analyze_session
from .session_meta import read_meta
from .settings import CoachSettings
from .setup_ranges import KnownRange
from .setup_store import save_new_version
from .svm import SvmDocument, read_svm


@dataclass
class SuggestResult:
    setup_label: str | None
    laps_used: int
    zone: NeutralZone
    problems: list[Problem]
    proposals: list[Proposal]
    base_path: Path
    base_doc: SvmDocument = field(repr=False)
    ranges: dict[tuple[str, str], KnownRange] = field(repr=False)
    warnings: list[str]
    floor_min_mm: float | None
    wheelspin_max: float | None
    # Para o advisor (IA): as voltas usadas e a identificação do carro/pista.
    laps: list[LapAnalysis] = field(default_factory=list, repr=False)
    car: str = ""
    track: str = ""
    # Curvas e fases que o piloto marcou como boas ("ok"): o app não mexe por causa delas.
    felt_ok: list[tuple[int, str]] = field(default_factory=list)
    # Zebras por curva e eixo (linhas de kerb.kerb_rows), para a página e a IA.
    kerb: list[dict] = field(default_factory=list)
    # Oportunidades (lista separada dos problemas) e a folga mínima de cada eixo, em mm.
    opportunities: list[Proposal] = field(default_factory=list)
    margins: dict[str, float | None] = field(default_factory=dict)


def resolve_base(setups_root: Path, track: str, label: str | None) -> Path:
    if not label or label == "setup sem arquivo":
        raise ValueError("o setup das voltas não tem arquivo .svm identificado; use --base")
    if " (ou outros " in label:
        raise ValueError(f"mais de um .svm tem os valores de '{label}'; escolha com --base")
    path = Path(setups_root) / track / f"{label}.svm"
    if not path.exists():
        raise ValueError(f"arquivo do setup não encontrado: {path}; use --base")
    return path


def check_base_matches_laps(base_doc: SvmDocument, base: Path, recorded: dict[str, int]) -> None:
    """O .svm base precisa ter os valores com que as voltas foram feitas."""
    for name, idx in recorded.items():
        section, key = name.split(".", 1)
        if key in INDEX_MISMATCH_KEYS:
            continue
        line = base_doc.get(section, key)
        if line is not None and line.index != idx:
            raise ValueError(
                f"{base.name} não tem os valores usados nas voltas ({name}: arquivo {line.index}, "
                f"voltas {idx}); o arquivo foi alterado depois ou é outro setup — use --base com o certo"
            )


def unaddressed(result: "SuggestResult") -> list[Problem]:
    """Problemas que nenhuma proposta atende (no limite, sem faixa, cortados pelo máximo
    de mudanças ou anulados por um pedido oposto)."""
    covered = [id(p) for prop in result.proposals for p in prop.sources]
    return [p for p in result.problems if id(p) not in covered]


def _session_meta(session_dir: Path) -> dict:
    return read_meta(session_dir)


def selected_laps(session_dir: Path, app_dir: Path) -> tuple[dict, list[LapAnalysis], list[str]]:
    meta, laps, warnings = _all_laps(session_dir, app_dir)
    return meta, select_laps(laps), warnings


def _all_laps(session_dir: Path, app_dir: Path) -> tuple[dict, list[LapAnalysis], list[str]]:
    meta = _session_meta(session_dir)
    _, laps, warnings = analyze_session(session_dir, app_dir)
    return meta, laps, warnings


def calibrate(session_dir: Path, app_dir: Path, settings: CoachSettings) -> NeutralZone:
    meta, analyzed, _ = _all_laps(session_dir, app_dir)
    laps = calibration_laps(analyzed)
    zone = compute_zone(laps, meta.get("vehicle_model", "carro"), meta["track_name"], settings)
    zone.save(zone_path(app_dir, zone.car, zone.track))
    return zone


def suggest_for_session(
    session_dir: Path, app_dir: Path, settings: CoachSettings, base_override: Path | None = None
) -> SuggestResult:
    meta, all_laps, warnings = _all_laps(session_dir, app_dir)
    laps = select_laps(all_laps)
    if not laps:
        raise ValueError("nenhuma volta válida nesta sessão")
    track, car = meta["track_name"], meta.get("vehicle_model", "carro")
    label = laps[-1].setup_label
    base = Path(base_override) if base_override else resolve_base(Path(settings.setups_root), track, label)
    if not base.exists():
        raise ValueError(f"arquivo base não encontrado: {base}")
    base_doc = read_svm(base)
    recorded = (meta.get("setups") or {}).get(laps[-1].setup_id or "")
    if recorded:
        check_base_matches_laps(base_doc, base, recorded)
    else:
        warnings.append(f"não foi possível conferir se {base.name} é o setup das voltas (gravação sem os valores)")

    zp = zone_path(app_dir, car, track)
    if zp.exists():
        zone = NeutralZone.load(zp)
    else:
        # Mesma regra do Calibrar: as voltas do setup base da sessão, mesmo que uma
        # _V2 tenha vindo depois. Nunca a régua de uma versão derivada.
        no_zone = f"não há zona neutra para {car} em {track}; calibre numa sessão do setup base original"
        try:
            cal = calibration_laps(all_laps)
        except ValueError:
            raise ValueError(f"{no_zone} (esta só tem versões _V2, _V3…)") from None
        if cal and cal[-1].setup_id == laps[-1].setup_id and DERIVED_VERSION.search(base.stem):
            raise ValueError(f"{no_zone} (não de um {base.stem[-3:]})")
        zone = compute_zone(cal, car, track, settings)
        zone.save(zp)
        warnings.append(
            f"zona neutra criada com {len(cal)} voltas de {cal[-1].setup_label or 'setup desconhecido'} "
            f"({zone.describe()}); para uma régua melhor, calibre com mais voltas do setup base"
        )

    feelings = load_feelings(session_dir)
    problems = diagnose(laps, zone, feelings, settings)
    with_kerb = {c for c, _ in kerb_by_corner(laps)}
    for (c, ph), f in sorted(felt_map(laps, feelings).items()):
        if ph == "zebra" and f == "instavel" and c not in with_kerb:
            warnings.append(f"C{c}: você marcou instável na zebra, mas não há dados de zebra nessa curva nas voltas "
                            "analisadas; o app não sabe qual eixo ajustar")
    ranges = known_ranges(app_dir, Path(settings.setups_root), base_doc.vehicle_class)
    proposals = propose(problems, base_doc, ranges, settings)
    margins = axle_margins(laps)
    opportunities = find_opportunities(laps, problems, base_doc, ranges, settings, proposals)
    errors = validate(proposals, base_doc, ranges, problems, settings, margins=margins)
    errors += validate(opportunities, base_doc, ranges, problems, settings, margins=margins)
    if errors:  # as regras nunca deveriam gerar isso
        raise RuntimeError("proposta inválida: " + "; ".join(errors))

    phases = [p for l in laps for cs in l.corners for p in cs.phases.values()]
    floors = [p.floor_clearance_mm for p in phases if p.floor_clearance_mm is not None]
    # Mesma medida do diagnóstico: mediana entre as voltas, por curva; mostra a pior curva.
    by_corner: dict[int, list[float]] = {}
    for l in laps:
        for cs in l.corners:
            w = cs.phases["saida"].wheelspin_max
            if w is not None:
                by_corner.setdefault(cs.corner, []).append(w)
    spins = [float(np.median(v)) for v in by_corner.values()]
    return SuggestResult(
        setup_label=label,
        laps_used=len(laps),
        zone=zone,
        problems=problems,
        proposals=proposals,
        base_path=base,
        base_doc=base_doc,
        ranges=ranges,
        warnings=warnings,
        floor_min_mm=min(floors) if floors else None,
        wheelspin_max=max(spins) if spins else None,
        laps=laps,
        car=car,
        track=track,
        felt_ok=sorted(k for k, v in felt_map(laps, feelings).items() if v == "neutro"),
        kerb=kerb_rows(laps, settings),
        opportunities=opportunities,
        margins=margins,
    )


def balance_intents(proposals: list[Proposal]) -> list[dict]:
    """Intenções de rotação (curva, fase, tipo) que motivaram as propostas, sem repetir."""
    seen: dict[tuple[int, str, str], dict] = {}
    for prop in proposals:
        for pr in prop.sources:
            if pr.category == "balanco":
                seen.setdefault((pr.corner, pr.phase, pr.kind),
                                {"corner": pr.corner, "phase": pr.phase, "kind": pr.kind})
    return list(seen.values())


def kerb_intents(proposals: list[Proposal]) -> list[dict]:
    """Curvas de zebra que motivaram as propostas: a comparação confere se a zebra acalmou."""
    seen: dict[tuple[int, str], dict] = {}
    for prop in proposals:
        for pr in prop.sources:
            if pr.category == "zebra":
                seen.setdefault((pr.corner, pr.kind), {"corner": pr.corner, "phase": "zebra", "kind": pr.kind})
    return list(seen.values())


def apply(result: SuggestResult, app_dir: Path, settings: CoachSettings) -> Path:
    if not result.proposals:
        raise ValueError("nada a gravar: nenhuma mudança proposta")
    current = read_svm(result.base_path)
    changes = [c for p in result.proposals for c in p.changes]
    for c in changes:
        line = current.get(c.section, c.key)
        if line is None or line.index != c.old_index:
            raise ValueError(f"o setup base mudou desde a análise ({c.section}.{c.key}); rode suggest de novo")
    displays = {}
    for c in changes:
        r = result.ranges.get((c.section, c.key))
        text = r.displays.get(c.new_index) if r else None
        if text:
            displays[(c.section, c.key)] = text
    return save_new_version(result.base_path, changes, displays, intents=balance_intents(result.proposals) + kerb_intents(result.proposals))


KIND_TEXT = {
    "mais_rotacao": "mais rotação",
    "menos_rotacao": "menos rotação",
    "folga_dianteira": "folga dianteira",
    "folga_traseira": "folga traseira",
    "patinacao": "patinação",
    "zebra_dianteira": "zebra na dianteira",
    "zebra_traseira": "zebra na traseira",
}


def setting_text(ranges, doc: SvmDocument, section: str, key: str, index: int) -> str:
    """Texto legível de um clique (o que a garagem mostra), ou #índice se não for conhecido."""
    r = ranges.get((section, key))
    if r and r.displays.get(index):
        return r.displays[index]
    line = doc.get(section, key)
    if line is not None and line.index == index and line.display:
        return line.display
    return f"#{index}"


_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def estimate_setting_text(
    ranges, section: str, key: str, index: int, extra: dict[int, str] | None = None
) -> str | None:
    """Texto estimado de um clique que o app nunca viu, a partir dos que ele conhece ("≈2.5 deg", "≈P6").

    Só estima quando todos os textos conhecidos têm a mesma forma (mesmo texto em volta dos números) e cada
    número cresce numa reta exata (dentro do arredondamento mostrado) por pelo menos 3 pontos conhecidos.
    Senão devolve None: nunca inventa.
    """
    r = ranges.get((section, key))
    points = {**(r.displays if r else {}), **(extra or {})}
    if len(points) < 3 or index in points:  # com 2 pontos a reta não tem como ser conferida
        return None
    parsed = {i: (_NUMBER.sub("\0", t), _NUMBER.findall(t)) for i, t in points.items()}
    template = next(iter(parsed.values()))[0]
    count = len(next(iter(parsed.values()))[1])
    if count == 0 or any(tpl != template or len(nums) != count for tpl, nums in parsed.values()):
        return None
    ordered = sorted(parsed)
    lo, hi = ordered[0], ordered[-1]
    values = []
    for pos in range(count):
        decimals = max(len(n.split(".")[1]) if "." in n else 0 for _, nums in parsed.values() for n in [nums[pos]])
        slope = (float(parsed[hi][1][pos]) - float(parsed[lo][1][pos])) / (hi - lo)
        base = float(parsed[lo][1][pos])
        tol = 0.5 * 10 ** -decimals + 1e-9
        if any(abs(base + slope * (i - lo) - float(parsed[i][1][pos])) > tol for i in ordered):
            return None
        values.append(f"{base + slope * (index - lo):.{decimals}f}")
    out = template
    for v in values:
        out = out.replace("\0", v, 1)
    return "≈" + out


def _change_text(result: SuggestResult, change, index: int) -> str:
    text = setting_text(result.ranges, result.base_doc, change.section, change.key, index)
    if not text.startswith("#"):
        return text
    line = result.base_doc.get(change.section, change.key)
    extra = {line.index: line.display} if line is not None and line.display else None
    return estimate_setting_text(result.ranges, change.section, change.key, index, extra) or f"posição {index}"


def describe_change(result: SuggestResult, change) -> tuple[str, str]:
    """(antes, depois) em texto legível. O "depois" pode ser estimado ("≈2.5 deg") ou "posição N"."""
    old, new = _change_text(result, change, change.old_index), _change_text(result, change, change.new_index)
    if new.startswith("posição"):  # sem texto conhecido para o novo clique: diz de qual posição saiu
        new = f"{new} (era {change.old_index})"
    return old, new


def quiet_categories(result: SuggestResult, settings: CoachSettings) -> list[str]:
    """Categorias sem problema, com o número que justifica ("assoalho (folga mínima 17 mm…)")."""
    floor = "--" if result.floor_min_mm is None else f"{result.floor_min_mm:.0f} mm"
    spin = "--" if result.wheelspin_max is None else f"{result.wheelspin_max * 100:.0f}%"
    with_problem = {p.category for p in result.problems}
    quiet = []
    if "assoalho" not in with_problem:
        quiet.append(f"assoalho (folga mínima {floor}, limite {settings.floor_min_mm:.0f} mm)")
    if "balanco" not in with_problem:
        quiet.append(f"balanço (dentro da zona neutra {result.zone.describe()})")
    if "tracao" not in with_problem:
        quiet.append(f"tração (patinação máx. {spin}, limite {settings.wheelspin_max * 100:.0f}%)")
    if "zebra" not in with_problem:
        if result.kerb:
            w = max(result.kerb, key=lambda r: r["vert"])
            axle = "dianteira" if w["axle"] == "front" else "traseira"
            quiet.append(f"zebra (pior: C{w['corner']} {axle}, {w['vel']:.2f} m/s e {w['vert']:.1f} m/s²; "
                         f"limites {settings.kerb_vel_max:.2f} / {settings.kerb_vert_max:.1f})")
        else:
            quiet.append("zebra (nenhuma medida nestas voltas)")
    return quiet
