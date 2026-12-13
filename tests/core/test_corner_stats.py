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


def test_isolated_spike_is_not_packer(tmp_path):
    # Final #4: um pico isolado (zebra) não é batente; precisa de platô.
    rows = make_lap()
    for i, r in enumerate(rows):
        r["susp_deflection_rr"] = 0.030 + 0.002 * ((i % 50) / 50)
    rows[len(rows) // 2]["susp_deflection_rr"] = 0.060
    lap = load_lap(write_csv(rows, tmp_path / "lap.csv"))
    assert packer_limits([lap])[3] is None


def test_brake_carried_from_previous_corner_is_none(tmp_path):
    # Final minor #2: frenagem já ativa no fim da curva anterior -> ponto desconhecido.
    rows = make_lap(corners=((200.0, 300.0), (330.0, 400.0)), brake_len=60.0)
    lap0 = load_lap(write_csv(rows, tmp_path / "a.csv"))
    for r, d in zip(rows, lap0.dist):
        if 280 <= d < 330:
            r["brake"] = 0.8
        if 330 <= d <= 400 and r["accel_lat"]:
            r["accel_lat"] = -10.0  # chicane: segunda curva para o outro lado
    _, tm, stats = _analyze(rows, tmp_path, "b.csv")
    assert len(stats) == 2
    assert stats[1].brake_point_m is None


def test_wheelspin_calibrated_and_robust(tmp_path):
    # Final #5: raio estático com viés de 2% não vira patinação; um pico isolado não domina.
    rows = make_lap()
    lap0 = load_lap(write_csv(rows, tmp_path / "a.csv"))
    for i, (r, d) in enumerate(zip(rows, lap0.dist)):
        for w in W:
            r[f"wheel_speed_{w}"] = 1.02 * r["speed"]
        if 270 <= d <= 300 and i % 40 == 0:
            r["wheel_speed_rl"] = r["wheel_speed_rr"] = 2.0 * r["speed"]
    _, _, stats = _analyze(rows, tmp_path, "b.csv")
    assert stats[0].phases["saida"].wheelspin_max == pytest.approx(0.0, abs=0.01)


def test_empty_phase_min_speed_is_none(tmp_path):
    from lmu_setup_coach.core.corner_stats import _phase_stats
    import numpy as np

    lap = load_lap(write_csv(make_lap(), tmp_path / "lap.csv"))
    p = _phase_stats(lap, np.zeros(len(lap.dist), dtype=bool), "entrada", (None,) * 4)
    assert p.min_speed_kmh is None


def test_floor_axle(tmp_path):
    rows = make_lap()
    lap0 = load_lap(write_csv(rows, tmp_path / "a.csv"))
    for r, d in zip(rows, lap0.dist):
        if 245 <= d <= 255:
            r["front_ride_height"] = 0.012
            r["rear_ride_height"] = 0.030
    _, _, stats = _analyze(rows, tmp_path, "b.csv")
    assert stats[0].phases["meio"].floor_axle == "front"
    assert stats[0].phases["meio"].floor_clearance_mm == pytest.approx(12.0, abs=0.5)


def test_wheelspin_ignores_wheel_off_ground(tmp_path):
    # Dado real (WG C5): roda traseira no ar -> long_ground_vel = 0 em várias amostras.
    rows = make_lap()
    lap0 = load_lap(write_csv(rows, tmp_path / "a.csv"))
    for i, (r, d) in enumerate(zip(rows, lap0.dist)):
        if 270 <= d <= 300 and i % 3 == 0:
            r["long_ground_vel_rr"] = 0.0
    _, _, stats = _analyze(rows, tmp_path, "b.csv")
    assert stats[0].phases["saida"].wheelspin_max == pytest.approx(0.0, abs=0.01)


def _rows_with_front_kerb(tmp_path, speed=None):
    import math

    rows = make_lap()
    lap0 = load_lap(write_csv(rows, tmp_path / "a.csv"))
    for i, (r, d) in enumerate(zip(rows, lap0.dist)):
        if 235 <= d <= 265:
            r["surface_fl"] = 5
            r["accel_vert"] = 5.0 if i % 2 == 0 else -5.0
            osc = 0.030 + 0.005 * math.sin(2 * math.pi * 5.0 * r["t"])
            r["susp_deflection_fl"] = osc
            r["susp_deflection_fr"] = osc
            if speed is not None:
                r["speed"] = speed
    return rows


def test_kerb_front_only(tmp_path):
    _, _, stats = _analyze(_rows_with_front_kerb(tmp_path), tmp_path, "b.csv")
    k = stats[0].kerb
    assert k.rear is None and k.front is not None
    assert 0.10 <= k.front.susp_vel_p95 <= 0.20
    assert 4.0 <= k.front.vert_p95 <= 6.0
    assert k.front.samples >= 5


def test_kerb_none_without_kerb_or_when_slow(tmp_path):
    _, _, stats = _analyze(make_lap(), tmp_path)
    assert stats[0].kerb.front is None and stats[0].kerb.rear is None
    _, _, slow = _analyze(_rows_with_front_kerb(tmp_path, speed=10.0), tmp_path, "b.csv")
    assert slow[0].kerb.front is None and slow[0].kerb.rear is None


def test_kerb_ignores_tire_load(tmp_path):
    rows = _rows_with_front_kerb(tmp_path)
    for r in rows:
        for w in W:
            r[f"tire_load_{w}"] = 0.0  # neste build do jogo vem sempre zero
    _, _, stats = _analyze(rows, tmp_path, "b.csv")
    assert stats[0].kerb.front is not None


def test_kerb_missing_columns(tmp_path):
    rows = _rows_with_front_kerb(tmp_path)
    for r in rows:
        del r["accel_vert"]  # só a zebra usa esta coluna: o resto da análise segue funcionando
    _, _, stats = _analyze(rows, tmp_path, "b.csv")
    assert stats[0].kerb.front is None and stats[0].kerb.rear is None


def test_axle_clearance_per_axle(tmp_path):
    rows = make_lap()
    lap0 = load_lap(write_csv(rows, tmp_path / "a.csv"))
    for r, d in zip(rows, lap0.dist):
        if 235 <= d <= 265:
            r["front_ride_height"] = 0.018
            r["rear_ride_height"] = 0.025
    _, _, stats = _analyze(rows, tmp_path, "b.csv")
    meio = stats[0].phases["meio"]
    assert meio.front_clearance_mm == pytest.approx(18.0, abs=0.5)
    assert meio.rear_clearance_mm == pytest.approx(25.0, abs=0.5)
    assert meio.floor_axle == "front"


def test_phase_bounds_follow_the_mask_rule():
    from lmu_setup_coach.core.corner_stats import phase_bounds
    from lmu_setup_coach.core.track_map import Corner

    c = Corner(5, 400.0, 500.0, 700.0)  # m = 0.10 * 300 = 30
    assert phase_bounds(c) == {"entrada": (400.0, 470.0), "meio": (470.0, 530.0), "saida": (530.0, 700.0)}
