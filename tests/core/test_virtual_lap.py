import pytest

from lmu_setup_coach.core.diagnosis import diagnose
from lmu_setup_coach.core.neutral_zone import NeutralZone
from lmu_setup_coach.core.settings import CoachSettings
from lmu_setup_coach.core.virtual_lap import virtual_lap, vote_side
from tests.core.helpers import corner, lap, phase

Z = NeutralZone("c", "t", 0.5, 0.3, "Base", 2)  # neutro de +0.2° a +0.8°
S = CoachSettings()


def test_majority_wins_over_the_minority():
    side, votes = vote_side([1.2, 1.3, -0.5, 1.1], Z)  # 3 understeer, 1 oversteer
    assert side == "understeer"
    assert votes == {"understeer": 3, "oversteer": 1, "neutro": 0}


def test_a_tie_is_neutral():
    assert vote_side([1.2, -0.5], Z)[0] == "neutro"
    assert vote_side([1.2, -0.5, 0.5], Z)[0] == "neutro"  # empate de três lados


def test_no_zone_or_no_data_has_no_side():
    assert vote_side([1.2], None)[0] is None
    assert vote_side([], Z) == (None, {"understeer": 0, "oversteer": 0, "neutro": 0})


def _three_laps():
    return [
        lap(1, [corner(1, meio=phase(1.2, min_speed=100.0, spin=0.04, floor=25.0), brake=-110.0)]),
        lap(2, [corner(1, meio=phase(1.3, min_speed=110.0, spin=0.06, floor=20.0), brake=-100.0)]),
        lap(3, [corner(1, meio=phase(-0.5, min_speed=120.0, spin=0.05, floor=30.0), brake=-90.0)]),
    ]


def test_virtual_lap_votes_and_medians():
    v = virtual_lap(_three_laps(), Z, {})
    assert v["virtual"] is True and v["lap"] is None and v["laps"] == [1, 2, 3]
    assert v["setup_label"] == "Base"
    (c,) = v["corners"]
    m = c["phases"]["meio"]
    assert m["side"] == "understeer" and m["votes"] == {"understeer": 2, "oversteer": 1, "neutro": 0}
    assert m["balance_deg"] == pytest.approx(1.2)  # mediana, não a média (0.67)
    assert m["min_speed_kmh"] == pytest.approx(110.0)
    assert m["wheelspin_max"] == pytest.approx(0.05)
    assert m["floor_clearance_mm"] == pytest.approx(20.0)  # o pior caso, como no diagnóstico
    assert c["brake_point_m"] == pytest.approx(-100.0)
    assert m["laps"] == 3


def test_only_the_latest_setup_is_used():
    laps = [lap(1, [corner(1)], setup_id="velho", label="Velho"), lap(2, [corner(1)]), lap(3, [corner(1)])]
    v = virtual_lap(laps, Z, {})
    assert v["laps"] == [2, 3] and v["setup_label"] == "Base"


def test_needs_two_laps_of_the_same_setup():
    with pytest.raises(ValueError, match="pelo menos 2"):
        virtual_lap([lap(1, [corner(1)])], Z, {})
    with pytest.raises(ValueError, match="pelo menos 2"):
        virtual_lap([lap(1, [corner(1)], setup_id="a"), lap(2, [corner(1)], setup_id="b")], Z, {})


def test_without_zone_sides_are_unknown_but_numbers_are_there():
    v = virtual_lap(_three_laps(), None, {})
    m = v["corners"][0]["phases"]["meio"]
    assert m["side"] is None and m["balance_deg"] == pytest.approx(1.2)


def test_latest_feeling_among_the_laps_is_shown():
    feelings = {1: {1: {"meio": "understeer"}}, 3: {1: {"meio": "oversteer"}}, 9: {1: {"meio": "understeer"}}}
    v = virtual_lap(_three_laps(), Z, feelings)
    assert v["corners"][0]["phases"]["meio"]["feeling"] == "oversteer"  # a volta 9 não é deste conjunto
    assert v["corners"][0]["phases"]["entrada"]["feeling"] is None


def test_diagnosis_follows_the_majority_not_the_mean():
    # 3 voltas com understeer e 1 com oversteer forte: a média (0,15°) cai na zona neutra,
    # mas o que o piloto fez na maioria das vezes foi understeer.
    laps = [lap(i, [corner(1, meio=phase(b))]) for i, b in enumerate([1.2, 1.2, 1.2, -2.0], start=1)]
    ps = diagnose(laps, Z, {}, S)
    assert [(p.corner, p.phase, p.kind) for p in ps] == [(1, "meio", "mais_rotacao")]
    assert "+1.20°" in ps[0].evidence  # a mediana das voltas, não a média


def test_diagnosis_tie_is_not_a_problem():
    laps = [lap(i, [corner(1, meio=phase(b))]) for i, b in enumerate([1.2, 1.3, -2.0, -1.8], start=1)]
    assert diagnose(laps, Z, {}, S) == []
