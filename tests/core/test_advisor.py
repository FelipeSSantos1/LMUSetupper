import json

import pytest

from lmu_setup_coach.core import advisor
from lmu_setup_coach.core.advisor import SYSTEM_PROMPT, build_request, parse_response
from lmu_setup_coach.core.feelings import set_feeling
from lmu_setup_coach.core.rules import PARAMS, _fits
from lmu_setup_coach.core.suggest import suggest_for_session
from tests.core.test_suggest import LABEL, env  # noqa: F401  (fixture)


@pytest.fixture
def result(env):  # noqa: F811
    session, app, settings, _ = env
    set_feeling(session, 1, 1, "entrada", "understeer")
    set_feeling(session, 1, 3, "meio", "understeer")
    return suggest_for_session(session, app, settings), settings


def _answer(*changes):
    return json.dumps({"changes": list(changes)})


def _change(param, delta, reason="porque sim", corners=("C3 meio",)):
    return {"param": param, "delta": delta, "reason": reason, "corners": list(corners)}


def test_suggest_result_keeps_laps_car_and_track(result):
    r, _ = result
    assert len(r.laps) == r.laps_used == 2
    assert r.car == "Chevrolet Corvette Z06 LMGT3." and r.track


def test_request_has_no_paths_names_or_raw_samples(result, env):  # noqa: F811
    r, settings = result
    session, app, _, setups = env
    text = json.dumps(build_request(r, settings), ensure_ascii=False)
    for forbidden in ("\\", str(session.parent), str(setups), "felip", ".svm", LABEL, "C:/"):
        assert forbidden not in text, forbidden
    assert text.count(",") < 6000  # nada de arrays de amostras
    assert SYSTEM_PROMPT and "\\" not in SYSTEM_PROMPT


def test_request_summarises_each_corner_and_phase(result):
    r, settings = result
    req = build_request(r, settings)
    c1 = next(c for c in req["corners"] if c["corner"] == 1)
    assert set(c1["phases"]) == {"entrada", "meio", "saida"}
    assert {"balance_deg", "side", "min_speed_kmh", "wheelspin_max", "floor_clearance_mm"} <= set(c1["phases"]["entrada"])
    assert {"corner": 1, "phase": "entrada", "felt": "understeer"} in req["feelings"]
    assert req["limits"] == {"max_changes": settings.max_changes, "allowed_deltas": [-2, -1, 1, 2]}
    assert req["zone"]["low"] < req["zone"]["high"]


def test_catalog_lists_only_viable_params_with_range(result):
    r, settings = result
    cat = build_request(r, settings)["catalog"]
    assert cat and {c["param"] for c in cat} <= set(PARAMS)
    for item in cat:
        assert _fits(item["param"], 1, r.base_doc, r.ranges) or _fits(item["param"], -1, r.base_doc, r.ranges)
        assert item["current"] and item["clicks_up"] >= 0 and item["clicks_down"] >= 0
    brake = next(c for c in cat if c["param"] == "brake_bias")
    assert brake["effect_of_plus_1"] == {"entrada": "mais rotação"}


def test_parse_accepts_fenced_and_wrapped_json(result):
    r, settings = result
    body = _answer(_change("front_arb", -1))
    plain, e0 = parse_response(body, r, settings)
    fenced, e1 = parse_response(f"```json\n{body}\n```", r, settings)
    wrapped, e2 = parse_response(f"Claro! Aqui vai:\n{body}\nEspero ter ajudado.", r, settings)
    assert not (e0 or e1 or e2)
    assert [p.param for p in plain] == [p.param for p in fenced] == [p.param for p in wrapped] == ["front_arb"]


def test_parse_builds_changes_for_every_key_of_the_param(result):
    r, settings = result
    props, errors = parse_response(_answer(_change("front_ride", 1, corners=())), r, settings)
    assert len(props) == 1 and len(props[0].changes) == 2
    for c in props[0].changes:
        assert c.origin == "ia" and c.new_index == c.old_index + 1
        assert c.old_index == r.base_doc.get(c.section, c.key).index
    assert not errors


def test_parse_links_problems_so_unaddressed_works(result):
    r, settings = result
    props, errors = parse_response(_answer(_change("front_arb", -1, corners=["C3 meio"])), r, settings)
    assert not errors
    assert any(p.corner == 3 and p.phase == "meio" and p.source == "sensacao" for p in props[0].sources)
    assert props[0].category == "balanco"
    other, _ = parse_response(_answer(_change("front_arb", -1, corners=["C99 meio"])), r, settings)
    assert other[0].sources == [] and other[0].category == "balanco"


@pytest.mark.parametrize("text", [
    "", "não sei", "{}", '{"changes": 5}', '{"changes": "x"}', "[1, 2]", "```json\n```",
    _answer({"param": "front_arb", "delta": "+1", "reason": "x", "corners": []}),
    _answer(_change("front_arb", 3)),
    _answer(_change("front_arb", 0)),
    _answer(_change("front_arb", True)),
    _answer(_change("front_arb", 1.5)),
    _answer(_change("inexistente", 1)),
    _answer(_change("front_arb", 1), _change("front_arb", -1)),
    _answer({"param": "front_arb", "delta": 1, "corners": []}),
    _answer({"param": "front_arb", "delta": 1, "reason": "", "corners": []}),
    _answer({"delta": 1, "reason": "x"}),
    _answer("texto solto"),
    _answer(None),
])
def test_parse_errors_never_raise(result, text):
    r, settings = result
    props, errors = parse_response(text, r, settings)
    assert errors and isinstance(props, list)
    assert all(isinstance(e, str) and e for e in errors)


def test_empty_changes_list_is_valid(result):
    r, settings = result
    assert parse_response(_answer(), r, settings) == ([], [])


def test_validator_errors_are_reported(result):
    r, settings = result
    # C1 entrada: o piloto sentiu understeer (quer mais rotação); menos balanço para trás contraria
    _, errors = parse_response(_answer(_change("brake_bias", -1, corners=["C1 entrada"])), r, settings)
    assert any("contraria" in e for e in errors)
    four = _answer(*[_change(p, 1, corners=()) for p in ("front_arb", "rear_arb", "tc_map", "diff_preload")])
    _, errors = parse_response(four, r, settings)
    assert any("máximo" in e for e in errors)


def test_validator_rejects_out_of_range_step(result):
    from dataclasses import replace

    r, settings = result
    key = ("CONTROLS", "TractionControlMap")
    cur = r.base_doc.get(*key).index
    tight = replace(r, ranges={**r.ranges, key: replace(r.ranges[key], max_index=cur)})
    _, errors = parse_response(_answer(_change("tc_map", 1, corners=())), tight, settings)
    assert any("fora da faixa" in e for e in errors)
    _, errors = parse_response(_answer(_change("tc_map", 1, corners=())), r, settings)
    assert not errors


def test_module_exposes_outcome_type():
    out = advisor.AdvisorOutcome([], "regras", "nota")
    assert (out.proposals, out.origin, out.note) == ([], "regras", "nota")


# ---------- ask: nova tentativa e queda para as regras ----------

from lmu_setup_coach.core.advisor import ask  # noqa: E402
from lmu_setup_coach.core.llm.base import ProviderError  # noqa: E402


class ScriptedProvider:
    id = "falso"

    def __init__(self, *script):
        self.script = list(script)
        self.calls = []

    def complete(self, system, user):
        self.calls.append((system, user))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


GOOD = _answer(_change("front_arb", -1))
BAD = _answer(_change("inexistente", 1))


def test_valid_first_answer_is_used(result):
    r, settings = result
    p = ScriptedProvider(GOOD)
    out = ask(p, r, settings)
    assert out.origin == "ia" and out.note is None and [x.param for x in out.proposals] == ["front_arb"]
    assert len(p.calls) == 1


def test_invalid_then_valid_retries_once_with_errors_in_prompt(result):
    r, settings = result
    p = ScriptedProvider(BAD, GOOD)
    out = ask(p, r, settings)
    assert out.origin == "ia" and len(p.calls) == 2
    second = json.loads(p.calls[1][1])
    assert second["errors"] and any("inexistente" in e for e in second["errors"])
    assert "previous_answer" in second and "catalog" in second  # o pedido original segue junto


def test_two_invalid_answers_fall_back_to_rules_with_note(result):
    r, settings = result
    out = ask(ScriptedProvider(BAD, BAD), r, settings)
    assert out.origin == "regras" and out.proposals == r.proposals
    assert "fora das regras" in out.note and "inexistente" in out.note


def test_provider_error_falls_back_without_retry(result):
    r, settings = result
    p = ScriptedProvider(ProviderError("DeepSeek: limite de uso atingido (429)."))
    out = ask(p, r, settings)
    assert len(p.calls) == 1 and out.origin == "regras" and out.proposals == r.proposals
    assert out.note == "DeepSeek: limite de uso atingido (429)."


def test_unexpected_exception_also_falls_back(result):
    r, settings = result
    out = ask(ScriptedProvider(RuntimeError("quebrou")), r, settings)
    assert out.origin == "regras" and "quebrou" in out.note


def test_empty_changes_is_a_valid_answer(result):
    r, settings = result
    out = ask(ScriptedProvider(_answer()), r, settings)
    assert out.origin == "ia" and out.proposals == [] and out.note == "A IA não viu nada a mudar."


def test_ai_never_contradicts_a_feeling_even_if_asked_to(result):
    r, settings = result
    against = _answer(_change("brake_bias", -1, corners=["C1 entrada"]))
    out = ask(ScriptedProvider(against, against), r, settings)
    assert out.origin == "regras" and "contraria" in out.note
    assert all(p.param != "brake_bias" or p.delta > 0 for p in out.proposals)


def test_prompt_sent_twice_has_no_private_data(result, env):  # noqa: F811
    r, settings = result
    session, app, _, setups = env
    p = ScriptedProvider(BAD, BAD)
    ask(p, r, settings)
    for system, user in p.calls:
        for forbidden in (str(session.parent), str(setups), "felip", ".svm", LABEL, "C:/"):
            assert forbidden not in user and forbidden not in system, forbidden


def test_previous_answer_is_cut_to_2000_chars(result):
    r, settings = result
    p = ScriptedProvider("x" * 5000, GOOD)
    ask(p, r, settings)
    assert len(json.loads(p.calls[1][1])["previous_answer"]) <= 2000


def test_system_prompt_is_the_same_on_both_tries(result):
    r, settings = result
    p = ScriptedProvider(BAD, GOOD)
    ask(p, r, settings)
    assert p.calls[0][0] == p.calls[1][0] == SYSTEM_PROMPT


def test_catalog_offers_the_new_params_with_their_effect(result):
    r, settings = result
    cat = {c["param"]: c for c in build_request(r, settings)["catalog"]}
    for name in ("front_slow_bump", "rear_slow_rebound", "front_fast_bump", "rear_fast_rebound", "front_camber"):
        assert name in cat, name
    assert cat["front_slow_bump"]["effect_of_plus_1"] == {"entrada": "menos rotação"}
    assert cat["rear_slow_bump"]["effect_of_plus_1"] == {"saida": "mais rotação"}
    assert cat["rear_slow_rebound"]["effect_of_plus_1"] == {"entrada": "menos rotação"}
    assert cat["front_camber"]["effect_of_plus_1"] == {"meio": "menos rotação"}


def test_request_side_follows_the_majority_vote_not_the_median(result):
    r, settings = result
    req = build_request(r, settings)
    for c in req["corners"]:
        for ph in c["phases"].values():
            assert "votes" in ph and set(ph["votes"]) == {"understeer", "oversteer", "neutro"}


def test_parse_accepts_a_damper_change_for_both_wheels(result):
    r, settings = result
    props, errors = parse_response(_answer(_change("front_slow_bump", -1, corners=["C1 entrada"])), r, settings)
    assert not errors and [p.param for p in props] == ["front_slow_bump"]
    assert sorted(c.section for c in props[0].changes) == ["FRONTLEFT", "FRONTRIGHT"]
    assert all(c.key == "SlowBump" for c in props[0].changes)


def test_system_prompt_warns_about_toe_camber_and_springs():
    low = SYSTEM_PROMPT.lower()
    assert "toe" in low and "camber" in low and "mola" in low
    assert "fast" in low  # os fast pouco mexem no balanço


def _summary_with(r, balances):
    import dataclasses
    from tests.core.helpers import corner, lap, phase
    laps = [lap(i, [corner(1, meio=phase(b))]) for i, b in enumerate(balances, start=1)]
    return advisor._corner_summary(dataclasses.replace(r, laps=laps))[0]["phases"]["meio"]


def test_side_is_the_majority_vote_even_when_the_median_disagrees(result):
    r, _ = result
    hi, lo = r.zone.high, r.zone.low
    m = _summary_with(r, [hi + 10, lo - 1])  # mediana cai em understeer, mas o voto empata
    assert m["votes"] == {"understeer": 1, "oversteer": 1, "neutro": 0}
    assert m["side"] == "neutro"
    assert m["balance_deg"] == pytest.approx((hi + 10 + lo - 1) / 2, abs=0.01)


def test_non_finite_balances_are_not_counted_as_votes(result):
    r, _ = result
    m = _summary_with(r, [r.zone.high + 1, float("nan"), float("inf")])
    assert m["votes"] == {"understeer": 1, "oversteer": 0, "neutro": 0} and m["side"] == "understeer"


def test_request_lists_the_phases_the_pilot_marked_ok(result):
    import dataclasses

    r, settings = result
    req = build_request(dataclasses.replace(r, felt_ok=[(7, "entrada"), (2, "saida")]), settings)
    assert req["felt_ok"] == [{"corner": 7, "phase": "entrada"}, {"corner": 2, "phase": "saida"}]


def test_request_drops_data_problems_that_a_feeling_overrides_in_the_same_phase(result):
    import dataclasses

    from tests.core.test_rules import P

    r, settings = result
    problems = [P("mais_rotacao", corner=1, phase="meio"),
                P("menos_rotacao", corner=7, phase="meio", source="sensacao")]
    req = build_request(dataclasses.replace(r, problems=problems), settings)
    assert [(p["corner"], p["phase"], p["kind"]) for p in req["problems"]] == [(7, "meio", "menos_rotacao")]


def test_system_prompt_says_feelings_decide_the_phase_and_ok_marks_are_respected():
    low = SYSTEM_PROMPT.lower()
    assert "felt_ok" in low
    assert "a sensação decide" in low


# --- zebra e margens (Plano 7) --------------------------------------------------


def test_request_carries_kerb_and_margins_without_private_data(result):
    r, settings = result
    req = build_request(r, settings)
    assert req["kerb"] and {"corner", "axle", "susp_vel_ms", "vertical_ms2", "laps", "strong"} <= set(req["kerb"][0])
    assert set(req["margins"]) == {"front_mm", "rear_mm", "floor_min_mm", "needed_mm"}
    assert req["margins"]["needed_mm"] == settings.floor_min_mm + settings.opportunity_margin_mm
    text = json.dumps(req, ensure_ascii=False)
    for forbidden in ("\\", "felip", ".svm", "C:/"):
        assert forbidden not in text


def test_system_prompt_explains_zebra_and_pair_only_ride_height():
    assert "zebra_" in SYSTEM_PROMPT and "fast bump" in SYSTEM_PROMPT and "mais macio" in SYSTEM_PROMPT
    assert "ride_pair" in SYSTEM_PROMPT and "só desce em par" in SYSTEM_PROMPT and "needed_mm" in SYSTEM_PROMPT


def test_ai_cannot_lower_a_single_axle_or_the_pair_without_margin(result):
    r, settings = result
    for answer in (_change("front_ride", -1, corners=()), _change("rear_ride", -1, corners=())):
        _, errors = parse_response(_answer(answer), r, settings)
        assert any("só desce em par" in e for e in errors), answer
    r.margins = {"front": 16.0, "rear": 19.0}  # a volta real de Watkins: abaixo de 21 mm
    _, errors = parse_response(_answer(_change("ride_pair", -1, corners=())), r, settings)
    assert any("sem folga" in e for e in errors)


def test_ai_zebra_change_is_linked_to_the_kerb_problem(result):
    from lmu_setup_coach.core.diagnosis import Problem

    r, settings = result
    r.problems = [*r.problems, Problem("zebra", 5, "zebra", "zebra_dianteira", "dados", 1.0, "zebra C5", 120.0)]
    props, errors = parse_response(_answer(_change("front_fast_bump", -1, corners=["C5 zebra"])), r, settings)
    assert errors == [], errors
    assert len(props) == 1 and props[0].category == "zebra" and props[0].sources[0].kind == "zebra_dianteira"


def test_build_proposals_marks_origin_chat(result):
    from lmu_setup_coach.core.advisor import build_proposals

    r, settings = result
    props, errors = build_proposals([_change("front_arb", -1, corners=["C3 meio"])], r, settings, origin="chat")
    assert errors == [] and props
    assert all(c.origin == "chat" for p in props for c in p.changes)
    props, _ = build_proposals([_change("front_arb", -1, corners=["C3 meio"])], r, settings)
    assert all(c.origin == "ia" for p in props for c in p.changes)
