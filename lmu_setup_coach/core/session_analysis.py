"""Análise de uma sessão gravada: voltas válidas, mapa de curvas e métricas por curva."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .corner_stats import CornerStats, corner_stats, packer_limits
from .lap_data import LapData, fresh_length, load_lap
from .lap_recorder import LAP_COVER_FRAC, MIN_LAP_M
from .session_meta import read_meta
from .track_map import TrackMap, detect_corners, track_map_path

LENGTH_TOLERANCE = 0.015  # volta com comprimento 1,5% diferente = outro traçado
MIN_CORNERS = 3  # menos que isso: a volta de referência não serve para o mapa


@dataclass
class LapAnalysis:
    lap: int
    file: str
    lap_time: float | None
    setup_label: str | None
    corners: list[CornerStats]
    setup_id: str | None = None


_LENGTHS: dict[tuple[str, int, int], float] = {}


def _lap_length(path: Path) -> float:
    """Distância percorrida na volta (sem a cabeça atrasada), guardada por arquivo e data de gravação."""
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _LENGTHS:
        _LENGTHS[key] = load_lap(path).length
    return _LENGTHS[key]


def short_laps(session_dir: Path, laps: list[dict]) -> dict[int, float]:
    """Voltas marcadas completas que percorreram bem menos que a pista (ex.: parou depois da linha e foi
    para a garagem, e o gravador antigo fechou isso como uma volta de 6 s). Devolve {volta: metros}."""
    session_dir = Path(session_dir)
    lengths: dict[int, float] = {}
    for l in laps:
        if l.get("complete") and not l.get("invalid"):
            try:
                lengths[l["lap"]] = _lap_length(session_dir / l["file"])
            except (OSError, ValueError, KeyError):
                continue
    longest = max(lengths.values(), default=0.0)
    floor = max(MIN_LAP_M, LAP_COVER_FRAC * longest)
    return {n: m for n, m in lengths.items() if m < floor}


def analyze_session(
    session_dir: Path, app_dir: Path
) -> tuple[TrackMap, list[LapAnalysis], list[str]]:
    """Devolve (mapa da pista, voltas analisadas, avisos)."""
    session_dir = Path(session_dir)
    meta = read_meta(session_dir)
    track = meta["track_name"]
    valid = [l for l in meta["laps"] if l.get("complete") and not l.get("invalid")]
    warnings: list[str] = []
    short = short_laps(session_dir, meta["laps"])
    for l in valid:
        if l["lap"] in short:
            warnings.append(f"Volta {l['lap']} ignorada: percorreu só {short[l['lap']]:.0f} m (volta incompleta).")
    valid = [l for l in valid if l["lap"] not in short]

    map_path = track_map_path(app_dir, track)
    track_map = TrackMap.load(map_path) if map_path.exists() else None

    if track_map is None and valid:
        # Mapa novo a partir da volta mais rápida (a mais limpa, em geral).
        fastest = min(valid, key=lambda l: l["lap_time"] or float("inf"))
        ref = load_lap(session_dir / fastest["file"])
        candidate = TrackMap(track, ref.length, detect_corners(ref))
        if len(candidate.corners) >= MIN_CORNERS:
            candidate.save(map_path)
            track_map = candidate
        else:
            warnings.append(
                f"Volta {fastest['lap']}: só {len(candidate.corners)} curvas detectadas; mapa da pista não criado."
            )
    if track_map is None:
        return TrackMap(track, 0.0, []), [], warnings

    loaded: list[tuple[dict, LapData]] = []
    for l in valid:
        lap = load_lap(session_dir / l["file"], track_length=track_map.length)
        measured = fresh_length(lap["lap_dist"])
        if abs(measured - track_map.length) > LENGTH_TOLERANCE * track_map.length:
            warnings.append(
                f"Volta {l['lap']} ignorada: comprimento {measured:.0f} m diferente do mapa "
                f"({track_map.length:.0f} m) — outro traçado com o mesmo nome?"
            )
            continue
        loaded.append((l, lap))

    # Batentes por versão de setup: um setup com packer diferente não contamina o outro.
    by_setup: dict[object, list[LapData]] = {}
    for l, lap in loaded:
        by_setup.setdefault(l.get("setup_id"), []).append(lap)
    packers = {sid: packer_limits(laps) for sid, laps in by_setup.items()}

    out = [
        LapAnalysis(
            lap=l["lap"],
            file=l["file"],
            lap_time=l.get("lap_time"),
            setup_label=l.get("setup_label"),
            corners=corner_stats(lap, track_map, packers[l.get("setup_id")]),
            setup_id=l.get("setup_id"),
        )
        for l, lap in loaded
    ]
    return track_map, out, warnings
