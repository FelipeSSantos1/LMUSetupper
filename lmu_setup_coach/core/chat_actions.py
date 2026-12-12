"""Ações que a IA propõe no chat: separar do texto e conferir cada uma sozinha."""

from __future__ import annotations

import re

from .advisor import _extract_json, build_proposals
from .feelings import FEELINGS, PHASES, ZEBRA, ZEBRA_FEELINGS
from .rules import Proposal
from .settings import CoachSettings
from .suggest import SuggestResult

MAX_ACTIONS = 6
BLOCK = re.compile(r"```(?:acoes|json)[^\S\n]*\n(.*?)(?:```|\Z)", re.DOTALL | re.IGNORECASE)
NOT_READ = "não consegui ler as ações"


def split_reply(text: str) -> tuple[str, list | None, str | None]:
    """(resposta sem o bloco, lista crua de ações ou None, nota). Nunca levanta exceção."""
    text = text or ""
    m = BLOCK.search(text)
    if m is None:
        return text.strip(), None, None
    answer = (text[: m.start()] + text[m.end():]).strip()
    obj = _extract_json(m.group(1))
    items = obj.get("actions") if isinstance(obj, dict) else None
    if not isinstance(items, list):
        return answer or text.strip(), None, NOT_READ  # sem outro texto, o bloco ilegível vira a resposta
    if len(items) > MAX_ACTIONS:
        return answer, items[:MAX_ACTIONS], f"li só as primeiras {MAX_ACTIONS} ações; ignorei {len(items) - MAX_ACTIONS}"
    return answer, items, None


def _int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def check_feeling(raw: dict, *, corners: set[int], valid_laps: set[int], open_lap: int | None) -> dict:
    corner, phase, feeling, lap = raw.get("corner"), raw.get("phase"), raw.get("feeling"), raw.get("lap")
    if not _int(corner) or corner not in corners:
        raise ValueError(f"a curva {corner!r} não existe nesta sessão")
    if phase not in (*PHASES, ZEBRA):
        raise ValueError(f"fase inválida: {phase!r}")
    allowed = ZEBRA_FEELINGS if phase == ZEBRA else FEELINGS
    if not isinstance(feeling, str) or feeling not in allowed:
        raise ValueError(f"sensação inválida para {phase}: {feeling!r}")
    if lap is None:
        if open_lap in valid_laps:
            lap = open_lap
        elif valid_laps:
            lap = max(valid_laps)
        else:
            raise ValueError("a sessão não tem volta válida para marcar")
    elif not _int(lap) or lap not in valid_laps:
        raise ValueError(f"a volta {lap!r} não é uma volta válida desta sessão")
    return {"lap": lap, "corner": corner, "phase": phase, "feeling": feeling}


def check_change(raw: dict, result: SuggestResult, settings: CoachSettings) -> Proposal:
    if not isinstance(raw, dict):
        raise ValueError("ação de mudança inválida")
    proposals, errors = build_proposals([raw], result, settings, origin="chat")
    if errors or not proposals:
        raise ValueError(errors[0] if errors else "mudança recusada")
    return proposals[0]
