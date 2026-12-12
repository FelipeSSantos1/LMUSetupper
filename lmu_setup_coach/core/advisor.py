"""Pedido à IA e leitura da resposta.

A IA só recebe estatísticas por curva, as sensações e um catálogo de ajustes; devolve
{"changes": [{"param", "delta", "reason", "corners"}]}. O app monta os ChangeRecord a partir do
setup base e confere tudo com rules.validate: a IA nunca inventa chave de setup nem grava arquivo.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Literal

import numpy as np

from .neutral_zone import vote_side
from .rules import CATEGORY_ORDER, PARAMS, Proposal, _drop_opposed, _fits, validate
from .settings import CoachSettings
from .setup_store import ChangeRecord
from .suggest import SuggestResult, setting_text

ALLOWED_DELTAS = [-2, -1, 1, 2]
PHASES = ("entrada", "meio", "saida")
CORNER_REF = re.compile(r"C(\d+)\s+(entrada|meio|saida|zebra)", re.IGNORECASE)

SYSTEM_PROMPT = """Você é um engenheiro de pista de GT3 ajudando um piloto a fazer o ajuste fino de um setup que já é bom.
Responda SOMENTE com um objeto JSON, sem texto fora dele, neste formato:
{"changes": [{"param": "<id do catálogo>", "delta": <-2, -1, 1 ou 2>, "reason": "<motivo curto em português>", "corners": ["C5 entrada"]}]}
Regras:
- Use apenas ids de "catalog". delta é a quantidade de cliques (positivo = índice maior); cada parâmetro aparece no máximo uma vez.
- No máximo "limits.max_changes" mudanças, pequenas. Se nada precisa mudar, responda {"changes": []}.
- "effect_of_plus_1" diz o que +1 clique faz em cada fase da curva; invertido para -1.
- Nunca contrarie uma sensação do piloto ("feelings"): understeer pede mais rotação, oversteer pede menos rotação.
- Quando a sensação do piloto numa fase contraria os dados de outras curvas, a sensação decide a direção da fase: atenda-a se houver um ajuste viável no catálogo, mesmo que isso mexa em curvas que os dados mostram de outro lado. "problems" já vem sem os dados que uma sensação anulou.
- Uma sensação com "phase": "zebra" é o piloto dizendo que o carro ficou instável na zebra dessa curva: ela vale mais que os dados e vira um problema "zebra_dianteira" ou "zebra_traseira" em "problems"; atenda-a com o fast bump ou fast rebound mais macio do eixo.
- Uma zebra marcada como instável pelo piloto é risco de sair da pista: ela vem antes do balanço e da tração (só a folga do chão vem antes).
- "felt_ok" lista as curvas e fases que o piloto marcou como boas: não mexa em nada por causa delas, mesmo que os dados mostrem um desvio.
- Em "balance_deg", positivo é understeer e negativo é oversteer; "side" já compara com a zona neutra do piloto.
- Em "corners", "side" é o lado que o piloto fez na maioria das voltas e "votes" conta as voltas de cada lado; "balance_deg" é a mediana.
- Prioridade: assoalho (folga no chão) primeiro, depois balanço, depois tração.
- Prefira barras, balanço de freio, diferencial e asa. Toe, camber e molas mudam também desgaste, temperatura dos pneus e plataforma aerodinâmica, que você não vê: use-os só quando os comuns não servirem. Os dampers "fast" mexem mais em zebras e ondulações do que no balanço; os "slow" são os de balanço.
- Em "problems", um "kind" que começa com "zebra_" (zebra_dianteira ou zebra_traseira) pede o fast bump ou o fast rebound mais macio (delta -1) do eixo afetado; use "corners": ["C<número> zebra"]. "kerb" mostra, por curva e eixo, a velocidade da suspensão e a aceleração vertical na zebra ("strong" = acima do limite).
- A altura do carro só desce em par: use "ride_pair" com delta -1, e só se "margins" mostrar folga mínima de pelo menos "needed_mm" na frente e na traseira. Nunca baixe "front_ride" ou "rear_ride" sozinhos: isso muda o rake.
- "corners" lista as curvas e fases que motivam a mudança, no formato "C<número> <entrada|meio|saida>"."""


@dataclass
class AdvisorOutcome:
    proposals: list[Proposal]
    origin: Literal["ia", "regras"]
    note: str | None = None


def _num(v) -> float | None:
    if v is None:
        return None
    f = float(v)
    return round(f, 2) if np.isfinite(f) else None


def _median(values) -> float | None:
    vals = [v for v in values if v is not None and np.isfinite(v)]
    return _num(np.median(vals)) if vals else None


def _corner_summary(result: SuggestResult) -> list[dict]:
    numbers = sorted({cs.corner for lap in result.laps for cs in lap.corners})
    out = []
    for n in numbers:
        phases = {}
        for ph in PHASES:
            stats = [cs.phases[ph] for lap in result.laps for cs in lap.corners if cs.corner == n]
            balance = _median(s.balance_deg for s in stats)
            floors = [s.floor_clearance_mm for s in stats if s.floor_clearance_mm is not None]
            side, votes = vote_side([s.balance_deg for s in stats if s.balance_deg is not None and np.isfinite(s.balance_deg)], result.zone)
            phases[ph] = {
                "balance_deg": balance,
                "side": side,
                "votes": votes,
                "min_speed_kmh": _median(s.min_speed_kmh for s in stats),
                "wheelspin_max": _median(s.wheelspin_max for s in stats),
                "floor_clearance_mm": _num(min(floors)) if floors else None,
            }
        out.append({"corner": n, "phases": phases})
    return out


def _catalog(result: SuggestResult) -> list[dict]:
    out = []
    for param, info in PARAMS.items():
        if not (_fits(param, 1, result.base_doc, result.ranges) or _fits(param, -1, result.base_doc, result.ranges)):
            continue
        section, key = info.keys[0]
        line = result.base_doc.get(section, key)
        rng = result.ranges[(section, key)]
        out.append({
            "param": param,
            "label": info.label,
            "current": setting_text(result.ranges, result.base_doc, section, key, line.index),
            "clicks_up": min(2, max(0, rng.max_index - line.index)),
            "clicks_down": min(2, max(0, line.index - rng.min_index)),
            "effect_of_plus_1": {ph: "mais rotação" if s > 0 else "menos rotação" for ph, s in info.rotation.items()},
            "high_speed_only": info.high_speed_only,
        })
    return out


def build_request(result: SuggestResult, settings: CoachSettings) -> dict:
    """Só estatísticas: sem caminhos, nomes de arquivo, nome de usuário nem amostras."""
    return {
        "car": result.car,
        "track": result.track,
        "laps_used": result.laps_used,
        "zone": {"low": _num(result.zone.low), "high": _num(result.zone.high)},
        "corners": _corner_summary(result),
        "feelings": [
            {"corner": p.corner, "phase": p.phase, "felt": p.evidence.removeprefix("você: ")}
            for p in result.problems if p.source == "sensacao"
        ],
        "felt_ok": [{"corner": c, "phase": ph} for c, ph in result.felt_ok],
        "problems": [
            {"corner": p.corner, "phase": p.phase, "kind": p.kind, "source": p.source, "evidence": p.evidence}
            for p in _drop_opposed(result.problems)
        ],
        "kerb": [
            {"corner": k["corner"], "axle": k["axle"], "susp_vel_ms": _num(k["vel"]), "vertical_ms2": _num(k["vert"]),
             "laps": k["laps"], "strong": k["strong"]}
            for k in result.kerb
        ],
        "margins": {
            "front_mm": _num(result.margins.get("front")), "rear_mm": _num(result.margins.get("rear")),
            "floor_min_mm": settings.floor_min_mm, "needed_mm": settings.floor_min_mm + settings.opportunity_margin_mm,
        },
        "catalog": _catalog(result),
        "limits": {"max_changes": settings.max_changes, "allowed_deltas": ALLOWED_DELTAS},
    }


def _extract_json(text: str):
    """Primeiro objeto JSON do texto (tolera cercas ```json e frases em volta)."""
    decoder = json.JSONDecoder()
    for m in re.finditer(r"\{", text or ""):
        try:
            obj, _ = decoder.raw_decode(text, m.start())
        except ValueError:
            continue
        if isinstance(obj, dict):
            return obj
    return None


def _sources(result: SuggestResult, corners) -> tuple[list, str]:
    wanted = set()
    for ref in corners:
        m = CORNER_REF.search(ref) if isinstance(ref, str) else None
        if m:
            wanted.add((int(m.group(1)), m.group(2).lower()))
    sources = [p for p in result.problems if (p.corner, p.phase) in wanted]
    category = min((p.category for p in sources), key=CATEGORY_ORDER.index) if sources else "balanco"
    return sources, category


def parse_response(
    text: str, result: SuggestResult, settings: CoachSettings
) -> tuple[list[Proposal], list[str]]:
    """(propostas montadas, erros em português). Nunca levanta exceção por texto ruim."""
    obj = _extract_json(text)
    if obj is None:
        return [], ["a resposta não tem um objeto JSON"]
    items = obj.get("changes")
    if not isinstance(items, list):
        return [], ['o JSON precisa ter a lista "changes"']
    return build_proposals(items, result, settings)


def build_proposals(
    items: list, result: SuggestResult, settings: CoachSettings, origin: Literal["ia", "chat"] = "ia"
) -> tuple[list[Proposal], list[str]]:
    """Monta e confere as mudanças pedidas (da IA das sugestões ou do chat) contra o setup base e as regras."""
    proposals: list[Proposal] = []
    errors: list[str] = []
    seen: set[str] = set()
    for i, item in enumerate(items, 1):
        where = f"mudança {i}"
        if not isinstance(item, dict):
            errors.append(f"{where}: deve ser um objeto")
            continue
        param, delta, reason = item.get("param"), item.get("delta"), item.get("reason")
        if not isinstance(param, str) or param not in PARAMS:
            errors.append(f"{where}: parâmetro desconhecido: {param!r}")
            continue
        if isinstance(delta, bool) or not isinstance(delta, int) or delta not in ALLOWED_DELTAS:
            errors.append(f"{where} ({param}): delta deve ser -2, -1, 1 ou 2")
            continue
        if not isinstance(reason, str) or not reason.strip():
            errors.append(f"{where} ({param}): falta o motivo (reason)")
            continue
        if param in seen:
            errors.append(f"{where}: o parâmetro {param} aparece mais de uma vez")
            continue
        corners = item.get("corners")
        corners = [c for c in corners if isinstance(c, str)] if isinstance(corners, list) else []
        changes = []
        for section, key in PARAMS[param].keys:
            line = result.base_doc.get(section, key)
            if line is None:
                errors.append(f"{where} ({param}): {section}.{key} não existe neste setup")
                break
            changes.append(ChangeRecord(section, key, line.index, line.index + delta, reason.strip(), corners, origin))
        else:
            seen.add(param)
            sources, category = _sources(result, corners)
            proposals.append(Proposal(param, PARAMS[param].label, delta, changes, [reason.strip()], 0.0,
                                      category, sources))

    errors += validate(proposals, result.base_doc, result.ranges, result.problems, settings, margins=result.margins)
    return proposals, errors


MAX_PREVIOUS_CHARS = 2000


def ask(provider, result: SuggestResult, settings: CoachSettings) -> AdvisorOutcome:
    """Pede as mudanças à IA. Resposta fora das regras: 1 nova tentativa com os erros; depois, as regras.

    Falha do provedor (sem rede, sem chave, limite, timeout) não tem nova tentativa: o provedor
    está ruim, então vai direto para as regras. Nunca levanta exceção.
    """
    request = build_request(result, settings)
    prompt = json.dumps(request, ensure_ascii=False)
    first_errors: list[str] = []
    for attempt in (1, 2):
        try:
            answer = provider.complete(SYSTEM_PROMPT, prompt)
        except Exception as e:  # noqa: BLE001 - ProviderError e qualquer surpresa do provedor
            return AdvisorOutcome(result.proposals, "regras", str(e) or type(e).__name__)
        proposals, errors = parse_response(answer, result, settings)
        if not errors:
            note = None if proposals else "A IA não viu nada a mudar."
            return AdvisorOutcome(proposals, "ia", note)
        if attempt == 1:
            first_errors = errors
            retry = {**request, "errors": errors, "previous_answer": (answer or "")[:MAX_PREVIOUS_CHARS]}
            prompt = json.dumps(retry, ensure_ascii=False)
    return AdvisorOutcome(
        result.proposals, "regras",
        f"A IA respondeu fora das regras ({(errors or first_errors)[0]}); mostrando as regras.",
    )
