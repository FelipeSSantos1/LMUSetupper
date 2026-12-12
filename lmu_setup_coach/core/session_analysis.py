"""Análise de uma sessão gravada: voltas válidas, mapa de curvas e métricas por curva."""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .atomic import atomic_write_text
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
_LOCK = threading.Lock()
_CACHE_FILE: Path | None = None
_CACHE_VERSION = 1


def use_length_cache(cache_file: Path | None) -> None:
    """Liga (ou, com None, desliga) a gravação em disco dos comprimentos das voltas.

    Junta ao cache em memória o que o arquivo já tem; arquivo ausente, ilegível ou de outra versão é ignorado.
    """
    global _CACHE_FILE
    with _LOCK:
        _CACHE_FILE = None if cache_file is None else Path(cache_file)
        if _CACHE_FILE is None:
            return
        try:
            data = json.loads(_CACHE_FILE.read_text("utf-8"))
            if data["version"] != _CACHE_VERSION:
                return
            loaded = {(str(p), int(m), int(s)): float(n) for p, m, s, n in data["laps"]}
        except (OSError, ValueError, KeyError, TypeError):
            return
        _LENGTHS.update(loaded)


def _save_length_cache() -> None:
    with _LOCK:
        if _CACHE_FILE is None:
            return
        keep = []
        for (p, m, s), n in _LENGTHS.items():
            try:
                st = Path(p).stat()
            except OSError:
                continue
            if st.st_mtime_ns == m and st.st_size == s:  # arquivo regravado: a entrada antiga sai
                keep.append([p, m, s, n])
        target = _CACHE_FILE
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(target, json.dumps({"version": _CACHE_VERSION, "laps": keep}))
    except OSError:
        pass


def _lap_length(path: Path) -> tuple[float, bool]:
    """Distância percorrida na volta (sem a cabeça atrasada), guardada por arquivo e data de gravação.
    Devolve (metros, calculada agora)."""
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size)
    with _LOCK:
        if key in _LENGTHS:
            return _LENGTHS[key], False
    length = load_lap(path).length
    with _LOCK:
        _LENGTHS[key] = length
    return length, True


def short_laps(session_dir: Path, laps: list[dict]) -> dict[int, float]:
    """Voltas marcadas completas que percorreram bem menos que a pista (ex.: parou depois da linha e foi
    para a garagem, e o gravador antigo fechou isso como uma volta de 6 s). Devolve {volta: metros}."""
    session_dir = Path(session_dir)
    lengths: dict[int, float] = {}
    computed = False
    for l in laps:
        if l.get("complete") and not l.get("invalid"):
            try:
                lengths[l["lap"]], fresh = _lap_length(session_dir / l["file"])
            except Exception:  # noqa: BLE001 - sondagem best-effort: volta ilegível conta como válida
                continue
            computed = computed or fresh
    if computed:
        _save_length_cache()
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
