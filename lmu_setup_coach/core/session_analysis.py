"""Análise de uma sessão gravada: voltas válidas, mapa de curvas e métricas por curva."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .corner_stats import CornerStats, corner_stats, packer_limits
from .lap_data import LapData, load_lap
from .track_map import TrackMap, detect_corners, track_map_path


@dataclass
class LapAnalysis:
    lap: int
    file: str
    lap_time: float | None
    setup_label: str | None
    corners: list[CornerStats]


def analyze_session(session_dir: Path, app_dir: Path) -> tuple[TrackMap, list[LapAnalysis]]:
    session_dir = Path(session_dir)
    meta = json.loads((session_dir / "session.json").read_text("utf-8"))
    track = meta["track_name"]
    valid = [l for l in meta["laps"] if l.get("complete") and not l.get("invalid")]

    map_path = track_map_path(app_dir, track)
    track_map = TrackMap.load(map_path) if map_path.exists() else None

    loaded: list[tuple[dict, LapData]] = []
    if track_map is None and valid:
        # Mapa novo a partir da volta mais rápida (a mais limpa, em geral).
        fastest = min(valid, key=lambda l: l["lap_time"] or float("inf"))
        ref = load_lap(session_dir / fastest["file"])
        track_map = TrackMap(track, ref.length, detect_corners(ref))
        track_map.save(map_path)
    if track_map is None:
        return TrackMap(track, 0.0, []), []

    for l in valid:
        loaded.append((l, load_lap(session_dir / l["file"], track_length=track_map.length)))

    packer = packer_limits([lap for _, lap in loaded]) if loaded else None
    out = [
        LapAnalysis(
            lap=l["lap"],
            file=l["file"],
            lap_time=l.get("lap_time"),
            setup_label=l.get("setup_label"),
            corners=corner_stats(lap, track_map, packer),
        )
        for l, lap in loaded
    ]
    return track_map, out
