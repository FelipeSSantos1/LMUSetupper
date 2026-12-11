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
