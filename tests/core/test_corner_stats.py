import math
from pathlib import Path

import pytest

from lmu_setup_coach.core.corner_stats import corner_stats, packer_limits
from lmu_setup_coach.core.lap_data import load_lap
from lmu_setup_coach.core.track_map import TrackMap, detect_corners
from tests.synth import make_lap, write_csv

REAL = Path(__file__).parent.parent / "fixtures" / "wg_lap.csv.gz"
W = ("fl", "fr", "rl", "rr")


def _analyze(rows, tmp_path, name="lap.csv"):
    lap = load_lap(write_csv(rows, tmp_path / name))
    tm = TrackMap("synth", lap.length, detect_corners(lap))
    return lap, tm, corner_stats(lap, tm, packer_limits([lap]))


def test_balance_understeer_positive(tmp_path):
    _, _, stats = _analyze(make_lap(slip_front_deg=4.0, slip_rear_deg=2.0), tmp_path)
    assert stats[0].phases["meio"].balance_deg == pytest.approx(2.0, abs=0.05)


def test_balance_oversteer_negative(tmp_path):
    _, _, stats = _analyze(make_lap(slip_front_deg=2.0, slip_rear_deg=4.0), tmp_path)
    assert stats[0].phases["meio"].balance_deg == pytest.approx(-2.0, abs=0.05)


def test_min_speed_and_brake_point(tmp_path):
    _, tm, stats = _analyze(make_lap(), tmp_path)
    assert stats[0].phases["meio"].min_speed_kmh == pytest.approx(25 * 3.6, abs=2)
    # frenagem começa 60 m antes da entrada (200 m), apex em 250 m -> ~ -110 m
    assert stats[0].brake_point_m == pytest.approx(-110, abs=10)


def test_floor_clearance_ignores_kerbs(tmp_path):
    rows = make_lap()
    lap0 = load_lap(write_csv(rows, tmp_path / "a.csv"))
    for r, d in zip(rows, lap0.dist):
        if 245 <= d <= 255:  # meio da C1: carro baixo, mas em cima da zebra
            r["front_ride_height"] = 0.002
            r["surface_rl"] = 5
        if 230 <= d < 245:
            r["front_ride_height"] = 0.018
    _, _, stats = _analyze(rows, tmp_path, "b.csv")
    assert stats[0].phases["meio"].floor_clearance_mm == pytest.approx(18.0, abs=0.5)


def test_floor_clearance_none_when_all_kerb(tmp_path):
    rows = make_lap()
    for r in rows:
        r["surface_fl"] = 5
    _, _, stats = _analyze(rows, tmp_path)
    assert stats[0].phases["entrada"].floor_clearance_mm is None


def test_wheelspin_on_exit(tmp_path):
    rows = make_lap()
    lap0 = load_lap(write_csv(rows, tmp_path / "a.csv"))
    for r, d in zip(rows, lap0.dist):
        if 270 <= d <= 300:
            r["wheel_speed_rl"] = r["wheel_speed_rr"] = 1.10 * r["speed"]
    _, _, stats = _analyze(rows, tmp_path, "b.csv")
    assert stats[0].phases["saida"].wheelspin_max == pytest.approx(0.10, abs=0.01)
    assert stats[0].phases["meio"].wheelspin_max is None


def test_wheelspin_none_without_columns(tmp_path):
    rows = make_lap()
    for r in rows:
        for w in W:
            del r[f"wheel_speed_{w}"]
            del r[f"long_ground_vel_{w}"]
    _, _, stats = _analyze(rows, tmp_path)
    assert stats[0].phases["saida"].wheelspin_max is None


def test_packer_fraction(tmp_path):
    rows = make_lap()
    lap0 = load_lap(write_csv(rows, tmp_path / "a.csv"))
    for r, d in zip(rows, lap0.dist):
        if 240 <= d <= 260:
            r["susp_deflection_fl"] = 0.042  # no batente
    _, _, stats = _analyze(rows, tmp_path, "b.csv")
    assert stats[0].phases["meio"].packer_frac[0] > 0.5
    assert stats[0].phases["meio"].packer_frac[1] == 0.0


def test_real_lap_sane():
    lap = load_lap(REAL)
    tm = TrackMap("Watkins Glen International", lap.length, detect_corners(lap))
    stats = corner_stats(lap, tm, packer_limits([lap]))
    assert len(stats) == len(tm.corners)
    for cs in stats:
        speeds = [p.min_speed_kmh for p in cs.phases.values()]
        assert 60 <= min(speeds) <= 260, cs
        for p in cs.phases.values():
            assert p.balance_deg is None or math.isfinite(p.balance_deg)
