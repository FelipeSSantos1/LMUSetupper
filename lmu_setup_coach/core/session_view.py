"""Visões de uma sessão gravada, prontas para virar JSON (lista, resumo, detalhe, minimapa)."""

from __future__ import annotations

import json
import math
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from .diagnosis import calibration_laps
from .feelings import load_feelings
from .lap_data import LapData, load_lap
from .neutral_zone import NeutralZone, zone_path
from .session_analysis import LapAnalysis, analyze_session, short_laps
from .session_meta import SessionBusy, read_meta  # noqa: F401  (SessionBusy é re-exportado)
from .corner_stats import phase_bounds
from .track_map import TrackMap
from .virtual_lap import virtual_lap

PHASES = ("entrada", "meio", "saida")


def _num(v) -> float | None:
    if v is None:
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def _started(name: str) -> str | None:
    try:
        return datetime.strptime(name[:15], "%Y%m%d_%H%M%S").isoformat()
    except ValueError:
        return None


def _is_valid(lap: dict) -> bool:
    return bool(lap.get("complete")) and not lap.get("invalid")


def list_sessions(recordings_dir: Path) -> list[dict]:
    root = Path(recordings_dir)
    if not root.is_dir():
        return []
    items = []
    for d in sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True):
        try:
            meta = read_meta(d)
        except (OSError, SessionBusy):
            continue
        laps = meta.get("laps", [])
        short = short_laps(d, laps)
        valid = [l for l in laps if _is_valid(l) and l.get("lap") not in short]
        by_setup: dict[str | None, int] = {}
        for l in valid:
            by_setup[l.get("setup_label")] = by_setup.get(l.get("setup_label"), 0) + 1
        items.append({
            "id": d.name,
            "started": _started(d.name),
            "track": meta.get("track_name"),
            "car": meta.get("vehicle_name"),
            "laps_total": len(laps),
            "laps_valid": len(valid),
            "setups": sorted({l["setup_label"] for l in laps if l.get("setup_label")}),
            # Setup de cada volta válida (na ordem em que apareceram): o que a página mostra sob a sessão.
            "setup_laps": [{"label": k, "laps": n} for k, n in by_setup.items()],
        })
    return items


def _zone(meta: dict, app_dir: Path) -> NeutralZone | None:
    p = zone_path(app_dir, meta.get("vehicle_model", "carro"), meta["track_name"])
    return NeutralZone.load(p) if p.exists() else None


def build_minimap(lap: LapData, track_map: TrackMap, max_points: int = 300) -> dict:
    x, y = lap["pos_x"], lap["pos_z"]
    min_x, max_y = float(np.min(x)), float(np.max(y))
    span = max(float(np.max(x)) - min_x, max_y - float(np.min(y))) or 1.0
    scale = 1000.0 / span

    def tf(px: float, py: float) -> list[float]:
        # No jogo x cresce para a direita e z para a frente (norte); no SVG o y cresce para baixo.
        # Sem inverter o z o mapa sai espelhado (uma curva à direita aparece à esquerda).
        return [round((px - min_x) * scale, 1), round((max_y - py) * scale, 1)]

    idx = np.searchsorted(lap.dist, np.linspace(0.0, lap.length, max_points))
    idx = np.unique(np.clip(idx, 0, len(x) - 1))
    corners = [
        {"n": c.number, **dict(zip("xy", tf(float(np.interp(c.apex, lap.dist, x)),
                                              float(np.interp(c.apex, lap.dist, y))))),
         "phases": {k: [round(a, 1), round(b, 1)] for k, (a, b) in phase_bounds(c).items()}}
        for c in track_map.corners
    ]
    return {
        "points": [tf(float(x[i]), float(y[i])) for i in idx],
        "dist": [round(float(lap.dist[i]), 1) for i in idx],
        "length": round(float(lap.length), 1),
        "corners": corners,
    }


def _minimap(session_dir: Path, track_map: TrackMap, laps: list[LapAnalysis]) -> dict:
    timed = [l for l in laps if l.lap_time]
    if not timed:
        return {"points": [], "dist": [], "length": 0.0, "corners": []}
    best = min(timed, key=lambda l: l.lap_time)
    return build_minimap(load_lap(session_dir / best.file, track_length=track_map.length), track_map)


def session_overview(session_dir: Path, app_dir: Path) -> dict:
    session_dir = Path(session_dir)
    meta = read_meta(session_dir)
    track_map, laps, warnings = analyze_session(session_dir, app_dir)
    short = short_laps(session_dir, meta["laps"])
    zone = _zone(meta, app_dir)
    return {
        "id": session_dir.name,
        "track": meta["track_name"],
        "car": meta.get("vehicle_name"),
        "warnings": warnings,
        "laps": [
            {"lap": l["lap"], "lap_time": _num(l.get("lap_time")), "valid": _is_valid(l) and l["lap"] not in short,
             "excluded": bool(l.get("excluded")),
             "invalid_reason": l.get("invalid_reason") or ("volta incompleta" if l["lap"] in short else None),
             "setup_id": l.get("setup_id"), "setup_label": l.get("setup_label")}
            for l in meta["laps"]
        ],
        "corners": [{"n": c.number, "start": c.start, "apex": c.apex, "end": c.end} for c in track_map.corners],
        "minimap": _minimap(session_dir, track_map, laps),
        "zone": None if zone is None else {
            "low": zone.low, "high": zone.high, "text": zone.describe(),
            "laps": zone.laps, "source_setup": zone.source_setup,
        },
        "calibration": _calibration_preview(laps),
    }


def _calibration_preview(laps: list[LapAnalysis]) -> dict:
    """Que voltas o Calibrar usaria nesta sessão, para mostrar antes de confirmar."""
    try:
        chosen = calibration_laps(laps)
    except ValueError as e:
        return {"setup": None, "laps": 0, "error": str(e)}
    return {"setup": chosen[-1].setup_label if chosen else None, "laps": len(chosen), "error": None}


def lap_detail(session_dir: Path, app_dir: Path, lap: int) -> dict:
    session_dir = Path(session_dir)
    meta = read_meta(session_dir)
    _, laps, _ = analyze_session(session_dir, app_dir)
    found = next((l for l in laps if l.lap == lap), None)
    if found is None:
        raise LookupError(f"volta {lap} não existe ou não é válida")
    zone = _zone(meta, app_dir)
    feelings = load_feelings(session_dir).get(lap, {})
    corners = []
    for cs in found.corners:
        phases = {}
        for name in PHASES:
            p = cs.phases[name]
            balance = _num(p.balance_deg)
            phases[name] = {
                "balance_deg": balance,
                "side": zone.side(balance) if zone is not None and balance is not None else None,
                "min_speed_kmh": _num(p.min_speed_kmh),
                "wheelspin_max": _num(p.wheelspin_max),
                "floor_clearance_mm": _num(p.floor_clearance_mm),
                "feeling": feelings.get(cs.corner, {}).get(name),
            }
        kerb = {a: (None if getattr(cs.kerb, a) is None else
                    {"vel": _num(getattr(cs.kerb, a).susp_vel_p95), "vert": _num(getattr(cs.kerb, a).vert_p95)})
                for a in ("front", "rear")}
        corners.append({"n": cs.corner, "brake_point_m": _num(cs.brake_point_m), "phases": phases, "kerb": kerb,
                        "zebra_feeling": feelings.get(cs.corner, {}).get("zebra")})
    return {"lap": lap, "lap_time": _num(found.lap_time), "setup_label": found.setup_label, "corners": corners}


def virtual_detail(session_dir: Path, app_dir: Path) -> dict:
    """A volta virtual da sessão (maioria por curva e fase), no formato do detalhe de uma volta."""
    session_dir = Path(session_dir)
    meta = read_meta(session_dir)
    _, laps, _ = analyze_session(session_dir, app_dir)
    return virtual_lap(laps, _zone(meta, app_dir), load_feelings(session_dir))
