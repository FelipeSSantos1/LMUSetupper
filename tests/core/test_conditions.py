import json
from dataclasses import replace

from lmu_setup_coach.core.lap_recorder import LapRecorder, lap_conditions
from tests.core.test_lap_recorder import INFO, _s


def _cond_sample(t, lap, dist, i):
    return replace(
        _s(t, lap, dist),
        fuel=40.0 if i < 5 else 38.0,
        track_temp=30.0,
        ambient_temp=22.0,
        tire_pressure=(170.0, 170.0, 180.0, 180.0),
    )


def _session_laps(tmp_path):
    (d,) = [p for p in tmp_path.iterdir() if p.is_dir()]
    return json.loads((d / "session.json").read_text("utf-8"))["laps"]


def test_lap_conditions_are_means(tmp_path):
    rec = LapRecorder(tmp_path)
    for i in range(10):
        rec.feed(INFO, _cond_sample(i * 0.5, 1, i * 500.0, i))
    rec.feed(INFO, _cond_sample(100.0, 2, 0.0, 0))
    rec.close()
    laps = {l["lap"]: l for l in _session_laps(tmp_path)}
    assert laps[1]["conditions"] == {
        "fuel_l": 39.0, "track_c": 30.0, "ambient_c": 22.0,
        "press_front_kpa": 170.0, "press_rear_kpa": 180.0,
    }


def test_conditions_absent_when_samples_have_no_data(tmp_path):
    rec = LapRecorder(tmp_path)
    for i in range(10):
        rec.feed(INFO, _s(i * 0.5, 1, i * 500.0))
    rec.feed(INFO, _s(100.0, 2, 0.0))
    rec.close()
    laps = {l["lap"]: l for l in _session_laps(tmp_path)}
    assert laps[1]["conditions"] is None
    assert lap_conditions([]) is None
