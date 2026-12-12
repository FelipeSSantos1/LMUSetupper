from lmu_setup_coach.core.corner_stats import AxleKerb, KerbStats
from lmu_setup_coach.core.kerb import KerbMedian, is_calm, is_strong, kerb_by_corner, kerb_rows
from lmu_setup_coach.core.settings import CoachSettings
from tests.core.helpers import corner, lap

S = CoachSettings()


def with_kerb(n, c, front=None, rear=None, setup_id="s1"):
    cs = corner(c)
    cs.kerb = KerbStats(front, rear)
    return lap(n, [cs], setup_id=setup_id)


def test_median_per_corner_and_axle():
    laps = [with_kerb(i, 5, front=AxleKerb(0.25, 4.0, 40)) for i in (1, 2, 3)]
    laps[1] = with_kerb(2, 5, front=AxleKerb(0.30, 4.4, 40))
    got = kerb_by_corner(laps)
    assert got == {(5, "front"): KerbMedian(0.25, 4.0, 3)}


def test_corner_without_kerb_is_absent():
    laps = [with_kerb(1, 3), with_kerb(2, 3, rear=AxleKerb(0.1, 1.5, 12))]
    assert list(kerb_by_corner(laps)) == [(3, "rear")]
    assert kerb_by_corner(laps)[(3, "rear")].laps == 1


def test_strong_and_calm_thresholds():
    assert is_strong(KerbMedian(0.25, 2.0, 3), S) and is_strong(KerbMedian(0.05, 3.6, 3), S)
    assert not is_strong(KerbMedian(0.19, 3.4, 3), S)
    assert is_calm(KerbMedian(0.10, 2.0, 3), S)
    assert not is_calm(KerbMedian(0.15, 2.0, 3), S)  # 0,15 >= 0,7 x 0,20
    assert not is_calm(KerbMedian(0.05, 2.6, 3), S)  # 2,6 >= 0,7 x 3,5


def test_rows_sorted_with_strong_flag():
    laps = [with_kerb(i, c, front=AxleKerb(0.25 if c == 5 else 0.05, 4.0 if c == 5 else 1.0, 30)) for i in (1, 2) for c in (7, 5)]
    rows = kerb_rows(laps, S)
    assert [(r["corner"], r["axle"], r["strong"], r["laps"]) for r in rows] == [(5, "front", True, 2), (7, "front", False, 2)]
