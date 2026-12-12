"""Configurações do coach (limites ajustáveis), lidas de app_dir/settings.json."""

from __future__ import annotations

import json
import re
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
    ai_provider: str = "claude_cli"  # claude_cli | deepseek | gemini (a chave fica no cofre, não aqui)
    ai_model: str = ""  # vazio = o padrão do provedor
    ai_timeout_s: int = 120
    # Comparação de versões
    compare_min_laps: int = 4  # voltas válidas mínimas de cada lado
    compare_std_drop_frac: float = 0.10  # queda do desvio do tempo de volta para contar como mais consistente
    compare_tol_fuel_l: float = 10.0  # diferença de combustível médio que gera aviso
    compare_tol_track_c: float = 5.0
    compare_tol_press_kpa: float = 15.0
    compare_kerb_tol_frac: float = 0.05  # a zebra só conta como pior se subir mais que isso
    # Zebras e oportunidades (medidas em Watkins Glen: C5 chega a 0,25 m/s e 3,9 m/s²; as outras ficam abaixo)
    kerb_vert_max: float = 3.5  # m/s²: aceleração vertical (p95) acima disso = zebra forte
    kerb_vel_max: float = 0.20  # m/s: velocidade da suspensão (p95) acima disso = zebra forte
    kerb_min_laps: int = 2  # voltas que precisam tocar a zebra para virar problema
    kerb_calm_factor: float = 0.7  # zebra "calma" = abaixo desta fração dos limites
    opportunity_margin_mm: float = 6.0  # folga acima de floor_min_mm para oferecer descer o carro


# Nome de modelo vai para a linha de comando do Claude CLI: só caracteres que nenhum shell interpreta.
MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9._:/\-\[\]]{0,100}$")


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
    if "ai_provider" in kwargs:
        from .llm.base import PROVIDERS

        if kwargs["ai_provider"] not in PROVIDERS:
            raise ValueError(f"settings.json: valor inválido para ai_provider: {kwargs['ai_provider']!r}")
    if "ai_model" in kwargs and not MODEL_NAME_RE.match(kwargs["ai_model"]):
        raise ValueError(f"settings.json: valor inválido para ai_model: {kwargs['ai_model']!r}")
    return CoachSettings(**kwargs)
