"""Prompt e contexto do chat. O provedor recebe só estatísticas: sem caminhos, arquivos nem nomes."""

from __future__ import annotations

import json
from pathlib import Path

from .advisor import _corner_summary, _num, build_request
from .feelings import load_feelings
from .session_view import _zone, session_overview
from .settings import CoachSettings
from .suggest import SuggestResult, selected_laps, suggest_for_session

CHAT_SYSTEM_PROMPT = """Você é um engenheiro de pista de GT3 conversando em português com um piloto que faz o ajuste fino de um setup que já é bom.
Responda em texto corrido, curto e direto. Use só o que está em "context" (resumo por curva e fase, sensações, voltas da sessão, zebras, folgas e o catálogo de ajustes). Se o contexto não mostra a resposta, diga "não sei" e diga o que ajudaria; nunca invente números.
Termos: understeer e oversteer em inglês. Em "balance_deg", positivo é understeer e negativo é oversteer; "side" compara com a zona neutra do piloto. "feelings_by_lap" é o que o piloto marcou, por volta, curva e fase ("zebra" = como o carro ficou na zebra daquela curva).
Nunca contrarie uma sensação do piloto. Prioridade: assoalho (folga no chão), depois zebra marcada como instável (risco de sair da pista), depois balanço, depois tração. A altura do carro só desce em par ("ride_pair").
Você pode propor ações, sempre opcionais: o piloto confirma cada uma com um clique. Para propor, termine a resposta com um bloco assim e nada depois dele:
```acoes
{"actions": [{"kind": "feeling", "corner": 7, "phase": "meio", "feeling": "oversteer"}, {"kind": "change", "param": "front_fast_bump", "delta": -1, "reason": "motivo curto", "corners": ["C5 zebra"]}]}
```
- "feeling": marca uma sensação. phase é entrada, meio, saida ou zebra; feeling é understeer, oversteer ou neutro (para zebra: instavel ou neutro). "lap" é opcional (sem ele vale a volta aberta na tela).
- "change": muda um ajuste. Use só ids de "catalog"; delta é -2, -1, 1 ou 2 cliques; no máximo "limits.max_changes" mudanças; "reason" em português; "corners" no formato "C<número> <entrada|meio|saida|zebra>".
- Sem "catalog" (setup não identificado) não proponha mudanças de setup.
- Não repita no bloco o que já está feito; sem ação a propor, não escreva o bloco."""


def chat_context(
    session_dir: Path, app_dir: Path, settings: CoachSettings, open_lap: int | None
) -> tuple[dict, SuggestResult | None]:
    """(contexto para o provedor, resultado das sugestões ou None quando o setup não foi identificado)."""
    overview = session_overview(session_dir, app_dir)
    tags: dict[str, str] = {}

    def tag(l: dict) -> str | None:
        key = l.get("setup_id") or l.get("setup_label")
        if not key:
            return None
        return tags.setdefault(key, f"setup {chr(ord('A') + len(tags))}")

    session_laps = [
        {"lap": l["lap"], "lap_time": l["lap_time"], "valid": l["valid"], "setup": tag(l)} for l in overview["laps"]
    ]
    feelings = {
        str(lap): {f"C{c}": dict(ph) for c, ph in sorted(corners.items())}
        for lap, corners in sorted(load_feelings(session_dir).items())
    }
    try:
        result = suggest_for_session(session_dir, app_dir, settings)
        ctx = build_request(result, settings)
    except ValueError:
        result = None
        meta, laps, _ = selected_laps(session_dir, app_dir)
        zone = _zone(meta, app_dir)
        ctx = {
            "car": meta.get("vehicle_model", "carro"),
            "track": meta["track_name"],
            "laps_used": len(laps),
            "zone": None if zone is None else {"low": _num(zone.low), "high": _num(zone.high)},
            "corners": _corner_summary(laps, zone),
            "catalog": [],
            "setup_note": "setup não identificado: não proponha mudanças de setup",
        }
    ctx.update({"session_laps": session_laps, "open_lap": open_lap, "feelings_by_lap": feelings})
    return ctx, result


def build_chat_prompt(context: dict, history: list[dict], question: str) -> str:
    return json.dumps({"context": context, "history": history, "question": question}, ensure_ascii=False)
