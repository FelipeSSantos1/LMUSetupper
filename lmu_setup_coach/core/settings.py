"""Configurações do coach (limites ajustáveis), lidas de app_dir/settings.json."""

from __future__ import annotations

import json
from dataclasses import dataclass, fields
from pathlib import Path

DEFAULT_SETUPS_ROOT = (
    r"C:\Program Files (x86)\Steam\steamapps\common\Le Mans Ultimate\UserData\player\Settings"
)


@dataclass(frozen=True)
class CoachSettings:
    floor_min_mm: float = 15.0  # folga mínima no asfalto antes de propor subir o carro
    wheelspin_max: float = 0.08  # patinação na saída (mediana) antes de propor tração
    neutral_k: float = 1.0  # largura da zona neutra em desvios padrão
    neutral_min_halfwidth_deg: float = 0.3
    max_changes: int = 3
    high_speed_kmh: float = 150.0  # curva "rápida": a asa pode entrar na proposta
    setups_root: str = DEFAULT_SETUPS_ROOT


def load_settings(app_dir: Path) -> CoachSettings:
    path = Path(app_dir) / "settings.json"
    if not path.exists():
        return CoachSettings()
    data = json.loads(path.read_text("utf-8"))
    known = {f.name: f.type for f in fields(CoachSettings)}
    kwargs = {}
    for k, v in data.items():
        if k not in known:
            continue
        default = getattr(CoachSettings, k)
        try:
            kwargs[k] = type(default)(v)
        except (TypeError, ValueError):
            raise ValueError(f"settings.json: valor inválido para {k}: {v!r}") from None
    return CoachSettings(**kwargs)
