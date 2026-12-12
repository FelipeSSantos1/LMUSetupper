"""O que o piloto sentiu, por volta, curva e fase (session_dir/feelings.json)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Literal

from .atomic import atomic_write_text

Feeling = Literal["understeer", "oversteer", "neutro", "instavel"]  # neutro = "ok": a fase foi boa
Intent = Literal["mais_rotacao", "menos_rotacao"]
FEELINGS = ("understeer", "oversteer", "neutro")
PHASES = ("entrada", "meio", "saida")
ZEBRA = "zebra"  # "fase" especial: como o carro ficou na zebra da curva (instavel ou neutro = ok)
ZEBRA_FEELINGS = ("instavel", "neutro")

Feelings = dict[int, dict[int, dict[str, Feeling]]]


def _path(session_dir: Path) -> Path:
    return Path(session_dir) / "feelings.json"


def _read_json(p: Path) -> dict:
    """Um leitor pode pegar o arquivo no instante da troca (PermissionError no Windows)."""
    for attempt in range(6):
        try:
            return json.loads(p.read_text("utf-8"))
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.02)


def load_feelings(session_dir: Path) -> Feelings:
    p = _path(session_dir)
    if not p.exists():
        return {}
    raw = _read_json(p)
    return {int(lap): {int(c): dict(ph) for c, ph in corners.items()} for lap, corners in raw.items()}


def set_feeling(session_dir: Path, lap: int, corner: int, phase: str, feeling: Feeling | None) -> None:
    if phase not in (*PHASES, ZEBRA):
        raise ValueError(f"fase inválida: {phase}")
    allowed = ZEBRA_FEELINGS if phase == ZEBRA else FEELINGS
    if feeling is not None and feeling not in allowed:
        raise ValueError(f"sensação inválida para {phase}: {feeling}")
    data = load_feelings(session_dir)
    if feeling is None:
        data.get(lap, {}).get(corner, {}).pop(phase, None)
    else:
        data.setdefault(lap, {}).setdefault(corner, {})[phase] = feeling
    # remove vazios
    data = {l: {c: ph for c, ph in cs.items() if ph} for l, cs in data.items()}
    data = {l: cs for l, cs in data.items() if cs}
    raw = {str(l): {str(c): ph for c, ph in sorted(cs.items())} for l, cs in sorted(data.items())}
    atomic_write_text(_path(session_dir), json.dumps(raw, ensure_ascii=False, indent=2))


def intent_of(feeling: Feeling) -> Intent | None:
    """O que a sensação pede; 'neutro' não pede nada (e vale mais que os dados da fase)."""
    if feeling in ("neutro", "instavel"):
        return None
    return "mais_rotacao" if feeling == "understeer" else "menos_rotacao"
