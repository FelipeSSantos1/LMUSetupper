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
