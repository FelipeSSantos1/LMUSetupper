import pytest

from lmu_setup_coach.core.corner_stats import PhaseStats
from lmu_setup_coach.core.diagnosis import diagnose, select_laps
from lmu_setup_coach.core.neutral_zone import NeutralZone
from lmu_setup_coach.core.settings import CoachSettings
from tests.core.helpers import corner, lap, phase

Z = NeutralZone("c", "t", 0.5, 0.3, "Base", 2)
S = CoachSettings()


def kinds(problems):
    return sorted((p.corner, p.phase, p.kind, p.source) for p in problems)


def test_understeer_from_data():
    laps = [lap(i, [corner(1, meio=phase(1.2))]) for i in (1, 2)]
    ps = diagnose(laps, Z, {}, S)
    assert kinds(ps) == [(1, "meio", "mais_rotacao", "dados")]
    assert ps[0].weight == 1.0 and ps[0].category == "balanco"
    assert "+1.2°" in ps[0].evidence


def test_single_lap_outlier_ignored():
    laps = [lap(1, [corner(1, meio=phase(1.2))]), lap(2, [corner(1, meio=phase(0.5))])]
    assert diagnose(laps, Z, {}, S) == []


def test_feeling_overrides_data():
    laps = [lap(i, [corner(1, meio=phase(1.2))]) for i in (1, 2)]
    ps = diagnose(laps, Z, {2: {1: {"meio": "oversteer"}}}, S)
    assert kinds(ps) == [(1, "meio", "menos_rotacao", "sensacao")]
    assert ps[0].weight == 2.0 and ps[0].evidence == "você: oversteer"


def test_feeling_other_setup_ignored():
    laps = [lap(1, [corner(1)], setup_id="velho"), lap(2, [corner(1)]), lap(3, [corner(1)])]
    assert diagnose(laps, Z, {1: {1: {"entrada": "understeer"}}}, S) == []


def test_select_laps_uses_last_setup():
    laps = [lap(1, [], setup_id="a"), lap(2, [], setup_id="b"), lap(3, [], setup_id="a")]
    assert [l.lap for l in select_laps(laps)] == [1, 3]


def test_floor_and_spin():
    low_front = PhaseStats(0.5, 120.0, None, 12.0, (0.0,) * 4, "front")
    spin_exit = phase(spin=0.12)
    spin_entry = phase(spin=0.12)
    laps = [lap(i, [corner(1, entrada=spin_entry, meio=low_front, saida=spin_exit)]) for i in (1, 2)]
    assert kinds(diagnose(laps, Z, {}, S)) == [
        (1, "meio", "folga_dianteira", "dados"),
        (1, "saida", "patinacao", "dados"),
    ]


def test_min_speed_of_corner():
    laps = [lap(i, [corner(1, entrada=phase(min_speed=180.0), meio=phase(1.2, min_speed=160.0), saida=phase(min_speed=170.0))]) for i in (1, 2)]
    assert diagnose(laps, Z, {}, S)[0].min_speed_kmh == pytest.approx(160.0)


def test_select_laps_unknown_setup_takes_only_trailing_unknown():
    laps = [lap(1, [], setup_id=None), lap(2, [], setup_id="a"), lap(3, [], setup_id=None), lap(4, [], setup_id=None)]
    assert [l.lap for l in select_laps(laps)] == [3, 4]


def test_neutro_mark_overrides_the_data_for_that_corner_and_phase():
    laps = [lap(i, [corner(1, entrada=phase(1.2), meio=phase(1.2))]) for i in (1, 2)]
    both = kinds(diagnose(laps, Z, {}, S))
    assert both == [(1, "entrada", "mais_rotacao", "dados"), (1, "meio", "mais_rotacao", "dados")]
    ps = diagnose(laps, Z, {2: {1: {"entrada": "neutro"}}}, S)
    assert kinds(ps) == [(1, "meio", "mais_rotacao", "dados")]  # só a fase marcada como boa some


def test_neutro_mark_does_not_block_a_change_in_that_phase():
    from lmu_setup_coach.core.rules import propose

    laps = [lap(i, [corner(1, meio=phase(1.2))]) for i in (1, 2)]
    ps = diagnose(laps, Z, {1: {1: {"meio": "neutro"}}}, S)
    assert ps == [] and propose(ps, None, {}, S) == []


def _kerb_corner(n, front=None, rear=None):
    from lmu_setup_coach.core.corner_stats import KerbStats

    c = corner(n)
    c.kerb = KerbStats(front, rear)
    return c


def test_zebra_problem_needs_two_laps_and_a_limit():
    from lmu_setup_coach.core.corner_stats import AxleKerb

    strong = AxleKerb(0.25, 4.0, 40)
    laps = [lap(i, [_kerb_corner(5, front=strong)]) for i in (1, 2, 3)]
    (p,) = diagnose(laps, Z, {}, S)
    assert (p.category, p.corner, p.phase, p.kind, p.source, p.weight) == ("zebra", 5, "zebra", "zebra_dianteira", "dados", 1.0)
    assert "0.25 m/s" in p.evidence and "3.5 m/s²" in p.evidence
    assert diagnose(laps[:1], Z, {}, S) == []  # uma volta só
    soft = AxleKerb(0.10, 1.5, 40)
    assert diagnose([lap(i, [_kerb_corner(5, front=soft)]) for i in (1, 2)], Z, {}, S) == []
    (r,) = diagnose([lap(i, [_kerb_corner(5, rear=strong)]) for i in (1, 2)], Z, {}, S)
    assert r.kind == "zebra_traseira"
