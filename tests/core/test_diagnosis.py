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
    assert "+1.20°" in ps[0].evidence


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


def _kerb_laps(front=None, rear=None, n=3):
    return [lap(i, [_kerb_corner(5, front=front, rear=rear)]) for i in range(1, n + 1)]


def test_unstable_on_kerb_becomes_a_felt_problem_that_beats_calm_data():
    from lmu_setup_coach.core.corner_stats import AxleKerb

    calm = AxleKerb(0.10, 1.5, 40)
    laps = _kerb_laps(front=calm)
    felt = {1: {5: {"zebra": "instavel"}}}
    (p,) = diagnose(laps, Z, felt, S)
    assert (p.category, p.corner, p.phase, p.kind, p.source, p.weight) == ("zebra", 5, "zebra", "zebra_dianteira", "sensacao", 2.0)
    assert p.evidence.startswith("você: instável na zebra") and "0.10 m/s" in p.evidence
    assert diagnose(laps, Z, {}, S) == []  # sem a marca, a zebra calma não é problema


def test_unstable_counts_even_with_a_single_kerb_lap_and_both_axles():
    from lmu_setup_coach.core.corner_stats import AxleKerb

    laps = _kerb_laps(front=AxleKerb(0.12, 1.8, 30), rear=AxleKerb(0.30, 4.0, 30), n=1)
    ps = diagnose(laps, Z, {1: {5: {"zebra": "instavel"}}}, S)
    assert sorted(p.kind for p in ps) == ["zebra_dianteira", "zebra_traseira"] and all(p.source == "sensacao" for p in ps)


def test_ok_on_kerb_beats_strong_data():
    from lmu_setup_coach.core.corner_stats import AxleKerb

    laps = _kerb_laps(front=AxleKerb(0.25, 4.0, 40))
    assert len(diagnose(laps, Z, {}, S)) == 1
    assert diagnose(laps, Z, {1: {5: {"zebra": "neutro"}}}, S) == []


def test_unstable_without_kerb_data_makes_no_problem():
    laps = [lap(i, [corner(5)]) for i in (1, 2, 3)]
    assert diagnose(laps, Z, {1: {5: {"zebra": "instavel"}}}, S) == []


def test_zebra_feeling_does_not_disturb_the_balance_phases():
    laps = [lap(i, [corner(1, meio=phase(1.2))]) for i in (1, 2)]
    ps = diagnose(laps, Z, {1: {1: {"zebra": "neutro", "meio": "understeer"}}}, S)
    assert kinds(ps) == [(1, "meio", "mais_rotacao", "sensacao")]
