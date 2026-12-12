from pathlib import Path

from lmu_setup_coach.core.diagnosis import Problem
from lmu_setup_coach.core.rules import PARAMS, propose, validate
from lmu_setup_coach.core.settings import CoachSettings
from lmu_setup_coach.core.setup_ranges import KnownRange
from lmu_setup_coach.core.svm import read_svm

DOC = read_svm(Path(__file__).parent.parent / "fixtures" / "wg_loaded.svm")
S = CoachSettings()


def R(lo, hi):
    return KnownRange(lo, hi, 1, {})


RANGES = {
    ("SUSPENSION", "FrontAntiSway"): R(0, 28),
    ("SUSPENSION", "RearAntiSway"): R(0, 15),
    ("CONTROLS", "RearBrake"): R(0, 56),
    ("DRIVELINE", "DiffPreload"): R(0, 40),
    ("REARWING", "RW"): R(0, 8),
    ("CONTROLS", "TractionControlMap"): R(0, 10),
    ("FRONTLEFT", "RideHeight"): R(0, 20),
    ("FRONTRIGHT", "RideHeight"): R(0, 20),
}


def P(kind, corner=1, phase="meio", source="dados", vmin=120.0, category=None):
    cat = category or {"folga_dianteira": "assoalho", "folga_traseira": "assoalho", "patinacao": "tracao"}.get(kind, "balanco")
    return Problem(cat, corner, phase, kind, source, 2.0 if source == "sensacao" else 1.0, f"ev{corner}", vmin)


def by_param(props):
    return {p.param: p for p in props}


def test_entry_understeer_moves_brake_bias_back():
    (p,) = propose([P("mais_rotacao", phase="entrada")], DOC, RANGES, S)
    assert p.param == "brake_bias" and p.delta == 1
    assert [(c.section, c.key, c.old_index, c.new_index, c.origin) for c in p.changes] == [
        ("CONTROLS", "RearBrake", 30, 31, "regra")
    ]
    assert p.reasons == ["C1 entrada: ev1"]


def test_at_limit_falls_to_next_candidate():
    ranges = dict(RANGES)
    ranges[("SUSPENSION", "FrontAntiSway")] = R(10, 28)  # atual 10: não pode amolecer
    ranges[("SUSPENSION", "RearAntiSway")] = R(0, 20)
    (p,) = propose([P("mais_rotacao")], DOC, ranges, S)
    assert p.param == "rear_arb" and p.changes[0].new_index == 16
    ranges[("SUSPENSION", "RearAntiSway")] = R(0, 15)
    assert propose([P("mais_rotacao")], DOC, ranges, S) == []


def test_unknown_or_single_value_range_is_skipped():
    ranges = dict(RANGES)
    del ranges[("CONTROLS", "RearBrake")]
    (p,) = propose([P("mais_rotacao", phase="entrada")], DOC, ranges, S)
    assert p.param == "front_arb"
    ranges[("SUSPENSION", "FrontAntiSway")] = R(10, 10)
    assert [x.param for x in propose([P("mais_rotacao", phase="entrada")], DOC, ranges, S)] == ["diff_preload"]


def test_opposite_votes_cancel():
    props = propose([P("mais_rotacao", corner=1), P("menos_rotacao", corner=2)], DOC, RANGES, S)
    assert props == []


def test_feeling_blocks_contrary_change():
    props = propose(
        [P("mais_rotacao", corner=5, phase="entrada", source="sensacao"), P("menos_rotacao", corner=7, phase="entrada")],
        DOC, RANGES, S,
    )
    assert [(p.param, p.delta) for p in props] == [("brake_bias", 1)]


def test_floor_first_and_max_three():
    problems = [
        P("patinacao", corner=2, phase="saida"),
        P("mais_rotacao", corner=3, phase="entrada"),
        P("mais_rotacao", corner=4, phase="saida"),
        P("folga_dianteira", corner=5),
        P("mais_rotacao", corner=6, phase="meio"),
    ]
    props = propose(problems, DOC, RANGES, S)
    assert len(props) == 3
    assert props[0].param == "front_ride"
    assert {c.key for c in props[0].changes} == {"RideHeight"}
    assert {c.section for c in props[0].changes} == {"FRONTLEFT", "FRONTRIGHT"}


def test_two_clicks_when_three_votes():
    (p,) = propose([P("mais_rotacao", corner=c, phase="entrada") for c in (1, 2, 3)], DOC, RANGES, S)
    assert p.param == "brake_bias" and p.delta == 2 and p.changes[0].new_index == 32
    assert len(p.reasons) == 3


def test_high_speed_wing_only():
    (p,) = propose([P("menos_rotacao", vmin=120.0)], DOC, RANGES, S)
    assert p.param != "rear_wing"
    (p,) = propose([P("menos_rotacao", vmin=200.0)], DOC, RANGES, S)
    assert p.param == "rear_wing" and p.delta == 1


def test_validate_catches_out_of_range():
    (p,) = propose([P("mais_rotacao", phase="entrada")], DOC, RANGES, S)
    assert validate([p], DOC, RANGES, [], S) == []
    p.changes[0].new_index = 99
    assert validate([p], DOC, RANGES, [], S)


def test_param_table_matches_plan():
    assert PARAMS["rear_arb"].rotation == {"entrada": 1, "meio": 1, "saida": 1}
    assert PARAMS["brake_bias"].keys == (("CONTROLS", "RearBrake"),)


def test_feeling_blocks_candidate_from_other_phase():
    # Dados pedem menos rotação na saída; rear_arb − tiraria rotação também na entrada,
    # onde o piloto sentiu understeer -> pula para tc_map +.
    props = propose(
        [P("mais_rotacao", corner=5, phase="entrada", source="sensacao"), P("menos_rotacao", corner=7, phase="saida")],
        DOC, RANGES, S,
    )
    assert by_param(props).keys() == {"brake_bias", "tc_map"}


def test_feeling_wins_over_many_opposite_data():
    problems = [P("mais_rotacao", corner=1, phase="entrada", source="sensacao")] + [
        P("menos_rotacao", corner=c, phase="entrada") for c in (2, 3, 4)
    ]
    assert [(p.param, p.delta) for p in propose(problems, DOC, RANGES, S)] == [("brake_bias", 1)]


# ---------- catálogo ampliado: toe, camber, dampers, molas e packers ----------

from lmu_setup_coach.core.rules import CANDIDATES, INTENT_SIGN, Proposal  # noqa: E402
from lmu_setup_coach.core.setup_store import ChangeRecord  # noqa: E402


def test_every_damper_of_each_axle_is_in_the_catalog():
    names = {"slow_bump": "SlowBump", "fast_bump": "FastBump", "slow_rebound": "SlowRebound", "fast_rebound": "FastRebound"}
    for axle, side in (("front", "FRONT"), ("rear", "REAR")):
        for name, key in names.items():
            assert PARAMS[f"{axle}_{name}"].keys == ((f"{side}LEFT", key), (f"{side}RIGHT", key))


def test_toe_and_camber_keys():
    assert PARAMS["front_toe"].keys == (("SUSPENSION", "FrontToeIn"),)
    assert PARAMS["rear_toe"].keys == (("SUSPENSION", "RearToeIn"),)
    assert PARAMS["front_camber"].keys == (("FRONTLEFT", "Camber"), ("FRONTRIGHT", "Camber"))
    assert PARAMS["rear_camber"].keys == (("REARLEFT", "Camber"), ("REARRIGHT", "Camber"))


def test_springs_and_packers_now_have_a_rotation_effect():
    for name in ("front_spring", "rear_spring", "front_packer", "rear_packer"):
        assert PARAMS[name].rotation, name
    # eixo dianteiro mais duro = menos rotação; traseiro mais duro = mais rotação
    assert PARAMS["front_spring"].rotation["meio"] < 0 < PARAMS["rear_spring"].rotation["meio"]


def test_every_candidate_matches_the_rotation_map():
    for (kind, phase), cands in CANDIDATES.items():
        for param, delta in cands:
            assert param in PARAMS, (kind, phase, param)
            if kind in INTENT_SIGN:
                assert PARAMS[param].rotation.get(phase, 0) * delta == INTENT_SIGN[kind], (kind, phase, param, delta)


def test_entry_understeer_falls_to_front_toe_when_the_common_levers_are_spent():
    ranges = {**RANGES, ("CONTROLS", "RearBrake"): R(30, 30), ("SUSPENSION", "FrontAntiSway"): R(10, 10),
              ("DRIVELINE", "DiffPreload"): R(11, 11), ("SUSPENSION", "FrontToeIn"): R(5, 9)}
    (p,) = propose([P("mais_rotacao", phase="entrada")], DOC, ranges, S)
    assert p.param == "front_toe" and p.delta == -1
    assert [(c.section, c.key, c.old_index, c.new_index) for c in p.changes] == [("SUSPENSION", "FrontToeIn", 7, 6)]


def test_mid_corner_oversteer_can_reach_front_camber_on_both_wheels():
    ranges = {("FRONTLEFT", "Camber"): R(20, 35), ("FRONTRIGHT", "Camber"): R(20, 35)}
    (p,) = propose([P("menos_rotacao", phase="meio")], DOC, ranges, S)
    assert p.param == "front_camber" and p.delta == 1
    assert sorted((c.section, c.old_index, c.new_index) for c in p.changes) == [("FRONTLEFT", 30, 31), ("FRONTRIGHT", 30, 31)]


def test_rules_use_the_fast_dampers_only_for_kerbs():
    for (kind, _), cands in CANDIDATES.items():
        fast = {p for p, _ in cands if "fast_" in p}
        assert (kind.startswith("zebra_")) == bool(fast), kind  # no balanço ficam os slow


def test_validate_blocks_a_new_param_against_a_feeling():
    ranges = {**RANGES, ("FRONTLEFT", "Spring"): R(0, 5), ("FRONTRIGHT", "Spring"): R(0, 5)}
    changes = [ChangeRecord(s, "Spring", 3, 4, "x", [], "ia") for s in ("FRONTLEFT", "FRONTRIGHT")]
    prop = Proposal("front_spring", "Mola dianteira", 1, changes, ["x"], 0.0)
    felt = [P("mais_rotacao", phase="meio", source="sensacao")]  # quer mais rotação; mola dura = menos
    assert any("contraria" in e for e in validate([prop], DOC, ranges, felt, S))
    assert validate([prop], DOC, ranges, [P("menos_rotacao", phase="meio", source="sensacao")], S) == []


# ---------- correções da revisão: folga do chão x balanço, dampers, sinais fixos ----------

FRONT_FLOOR_RANGES = {
    ("FRONTLEFT", "RideHeight"): R(0, 0), ("FRONTRIGHT", "RideHeight"): R(0, 0),
    ("FRONTLEFT", "Packer"): R(0, 15), ("FRONTRIGHT", "Packer"): R(0, 15),
    ("FRONTLEFT", "Spring"): R(0, 5), ("FRONTRIGHT", "Spring"): R(0, 5),
}


def test_floor_fix_is_not_blocked_or_reversed_by_a_felt_understeer():
    problems = [P("folga_dianteira", corner=5, phase="saida"),
                P("mais_rotacao", corner=1, phase="entrada", source="sensacao"),
                P("mais_rotacao", corner=2, phase="meio", source="sensacao")]
    props = propose(problems, DOC, FRONT_FLOOR_RANGES, S)
    assert [(p.param, p.delta, p.category) for p in props] == [("front_packer", 1, "assoalho")]


def test_floor_fix_is_not_cancelled_by_a_data_balance_vote():
    problems = [P("folga_dianteira", corner=5, phase="saida"), P("mais_rotacao", corner=1, phase="entrada")]
    props = propose(problems, DOC, FRONT_FLOOR_RANGES, S)
    assert [(p.param, p.delta) for p in props] == [("front_packer", 1)]


def test_rear_floor_is_protected_the_same_way():
    ranges = {("REARLEFT", "RideHeight"): R(17, 17), ("REARRIGHT", "RideHeight"): R(17, 17),
              ("REARLEFT", "Packer"): R(0, 16), ("REARRIGHT", "Packer"): R(0, 16)}
    problems = [P("folga_traseira", corner=5, phase="saida"), P("menos_rotacao", corner=2, phase="meio", source="sensacao")]
    props = propose(problems, DOC, ranges, S)
    assert [(p.param, p.delta) for p in props] == [("rear_packer", 1)]


def _prop(param, delta, keys, old, category="balanco"):
    changes = [ChangeRecord(s, k, old, old + delta, "x", [], "ia") for s, k in keys]
    return Proposal(param, PARAMS[param].label, delta, changes, ["x"], 0.0, category)


def test_validate_refuses_lowering_the_axle_that_is_scraping():
    ranges = {**RANGES, **FRONT_FLOOR_RANGES}
    low = _prop("front_packer", -1, PARAMS["front_packer"].keys, 7)
    errors = validate([low], DOC, ranges, [P("folga_dianteira", corner=5, phase="saida")], S)
    assert any("folga" in e for e in errors)
    up = _prop("front_packer", 1, PARAMS["front_packer"].keys, 7, category="assoalho")
    assert validate([up], DOC, ranges, [P("folga_dianteira", corner=5, phase="saida")], S) == []


def test_validate_lets_a_floor_proposal_ignore_a_balance_feeling():
    ranges = {("REARLEFT", "Spring"): R(0, 1), ("REARRIGHT", "Spring"): R(0, 1)}
    prop = _prop("rear_spring", 1, PARAMS["rear_spring"].keys, 0, category="assoalho")
    problems = [P("folga_traseira", corner=5, phase="saida"), P("menos_rotacao", corner=2, phase="meio", source="sensacao")]
    assert validate([prop], DOC, ranges, problems, S) == []


# Sinais fixos de cada ajuste (+1 índice): um erro igual em PARAMS e CANDIDATES não passa.
EXPECTED_ROTATION = {
    "front_arb": {"entrada": -1, "meio": -1, "saida": -1}, "rear_arb": {"entrada": 1, "meio": 1, "saida": 1},
    "brake_bias": {"entrada": 1}, "diff_preload": {"entrada": -1, "saida": -1}, "rear_wing": {"meio": -1},
    "tc_map": {"saida": -1}, "front_ride": {}, "rear_ride": {}, "ride_pair": {},
    "front_packer": {"entrada": -1, "meio": -1}, "rear_packer": {"meio": 1, "saida": 1},
    "front_spring": {"meio": -1, "saida": -1}, "rear_spring": {"meio": 1, "saida": 1},
    "front_toe": {"entrada": -1}, "rear_toe": {"entrada": -1, "saida": -1},
    "front_camber": {"meio": -1}, "rear_camber": {"meio": 1, "saida": 1},
    # bump dianteiro e rebound traseiro agem na entrada (frenagem); rebound dianteiro e bump traseiro, na saída
    "front_slow_bump": {"entrada": -1}, "front_fast_bump": {"entrada": -1},
    "rear_slow_rebound": {"entrada": -1}, "rear_fast_rebound": {"entrada": -1},
    "front_slow_rebound": {"saida": 1}, "front_fast_rebound": {"saida": 1},
    "rear_slow_bump": {"saida": 1}, "rear_fast_bump": {"saida": 1},
}


def test_rotation_signs_are_pinned_for_every_param():
    assert set(EXPECTED_ROTATION) == set(PARAMS)
    for name, expected in EXPECTED_ROTATION.items():
        assert PARAMS[name].rotation == expected, name


def test_module_does_not_leak_loop_variables():
    import lmu_setup_coach.core.rules as rules
    assert not [n for n in ("_axle_name", "_side", "_sign", "_name", "_key", "_label") if hasattr(rules, n)]


def _zebra(kind="zebra_dianteira", corner=5):
    return Problem("zebra", corner, "zebra", kind, "dados", 1.0, f"zebra C{corner}", 120.0)


FAST_RANGES = {
    **RANGES,
    **{(s, f"Fast{k}"): R(0, 29) for s in ("FRONTLEFT", "FRONTRIGHT", "REARLEFT", "REARRIGHT") for k in ("Bump", "Rebound")},
}


def test_zebra_front_softens_fast_bump_one_click():
    (p,) = propose([_zebra()], DOC, FAST_RANGES, S)
    assert p.param == "front_fast_bump" and p.delta == -1 and p.category == "zebra"
    assert {c.key for c in p.changes} == {"FastBump"} and all(c.new_index == c.old_index - 1 for c in p.changes)


def test_zebra_falls_to_rebound_when_bump_contradicts_a_feeling():
    # bump mole na frente = mais rotação na entrada; o piloto sentiu oversteer na entrada
    feel = P("menos_rotacao", phase="entrada", source="sensacao")
    props = by_param(propose([_zebra(), feel], DOC, FAST_RANGES, S))
    assert "front_fast_bump" not in props and props["front_fast_rebound"].delta == -1


def test_zebra_never_takes_two_clicks():
    probs = [_zebra(corner=c) for c in (5, 6, 7)]
    (p,) = propose(probs, DOC, FAST_RANGES, S)
    assert p.delta == -1


def test_zebra_ranks_after_balance_and_traction():
    from dataclasses import replace

    s1 = replace(S, max_changes=1)
    (p,) = propose([_zebra(), P("mais_rotacao", phase="entrada")], DOC, FAST_RANGES, s1)
    assert p.param == "brake_bias"


def _ride_doc(tmp_path):
    text = (Path(__file__).parent.parent / "fixtures" / "wg_loaded.svm").read_text("utf-8")
    p = tmp_path / "d.svm"
    p.write_text(text.replace("RideHeightSetting=0//5.0 cm", "RideHeightSetting=5//5.5 cm"), "utf-8")
    return read_svm(p)


def _ride_ranges():
    return {(w, "RideHeight"): R(0, 30) for w in ("FRONTLEFT", "FRONTRIGHT", "REARLEFT", "REARRIGHT")}


def test_ride_height_only_lowers_in_pair(tmp_path):
    from lmu_setup_coach.core.rules import build_proposal

    doc, rr = _ride_doc(tmp_path), _ride_ranges()
    for single in ("front_ride", "rear_ride"):
        prop = build_proposal(single, -1, doc, ["x"], [], [], "oportunidade", 0.0)
        errs = validate([prop], doc, rr, [], S, margins={"front": 30.0, "rear": 30.0})
        assert any("só desce em par" in e for e in errs), single
    pair = build_proposal("ride_pair", -1, doc, ["x"], [], [], "oportunidade", 0.0)
    assert any("sem folga" in e for e in validate([pair], doc, rr, [], S))  # margins=None
    assert any("sem folga" in e for e in validate([pair], doc, rr, [], S, margins={"front": 27.0, "rear": 18.0}))
    assert validate([pair], doc, rr, [], S, margins={"front": 27.0, "rear": 30.0}) == []


def test_raising_a_single_axle_for_the_floor_is_still_allowed(tmp_path):
    from lmu_setup_coach.core.rules import build_proposal

    doc, rr = _ride_doc(tmp_path), _ride_ranges()
    up = build_proposal("front_ride", 1, doc, ["x"], [], [], "assoalho", 0.0)
    assert validate([up], doc, rr, [], S) == []


def test_validate_refuses_two_changes_to_the_same_key(tmp_path):
    from lmu_setup_coach.core.rules import build_proposal

    doc, rr = _ride_doc(tmp_path), _ride_ranges()
    up = build_proposal("front_ride", 1, doc, ["x"], [], [], "assoalho", 0.0)
    pair = build_proposal("ride_pair", -1, doc, ["x"], [], [], "oportunidade", 0.0)
    errs = validate([up, pair], doc, rr, [], S, margins={"front": 30.0, "rear": 30.0})
    assert any("mesmo ajuste" in e for e in errs)
    assert validate([pair], doc, rr, [], S, margins={"front": 30.0, "rear": 30.0}) == []


def _felt_zebra(kind="zebra_dianteira", corner=5):
    return Problem("zebra", corner, "zebra", kind, "sensacao", 2.0, f"você: instável na zebra C{corner}", 120.0)


def test_felt_unstable_kerb_outranks_balance_and_traction():
    from dataclasses import replace

    s1 = replace(S, max_changes=1)
    (p,) = propose([_felt_zebra(), P("mais_rotacao", phase="entrada")], DOC, FAST_RANGES, s1)
    assert p.param == "front_fast_bump" and p.category == "zebra"
    (q,) = propose([_felt_zebra(), P("patinacao", phase="saida", category="tracao")], DOC, FAST_RANGES, s1)
    assert q.category == "zebra"


def test_felt_unstable_kerb_still_ranks_after_the_floor():
    from dataclasses import replace

    s1 = replace(S, max_changes=1)
    (p,) = propose([_felt_zebra(), P("folga_dianteira", phase="meio")], DOC, FAST_RANGES, s1)
    assert p.category == "assoalho"


def test_measured_kerb_without_a_feeling_keeps_the_lowest_priority():
    from dataclasses import replace

    s1 = replace(S, max_changes=1)
    (p,) = propose([_zebra(), P("mais_rotacao", phase="entrada")], DOC, FAST_RANGES, s1)
    assert p.param == "brake_bias"


def test_reasons_show_the_phase_with_accent_and_corners_keep_the_key():
    props = propose([P("mais_rotacao", phase="saida")], DOC, RANGES, S)
    assert props
    assert all(p.reasons == ["C1 saída: ev1"] and all(c.corners == ["C1 saida"] for c in p.changes) for p in props)
