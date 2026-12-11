import csv
import json

from lmu_setup_coach.core.lap_recorder import LapRecorder
from lmu_setup_coach.core.telemetry import Sample, SessionInfo

INFO = SessionInfo("Corvette #81", "Corvette Z06 GT3.R", "GT3", "Bahrain International Circuit")


def _s(t, lap, dist, in_pits=False):
    z4 = (0.0, 0.0, 0.0, 0.0)
    return Sample(t, lap, dist, False, in_pits, 0.0, 0.0, 50.0, 1.0, 0.0, 0.0,
                  z4, 0.05, 0.07, z4, 0.0, 0.0, 0.0, z4, 0.0, 0.0)


def _feed_lap(rec, lap, t0, in_pits_mid=False, start_dist=0.0):
    for i in range(10):
        rec.feed(INFO, _s(t0 + i * 0.5, lap, start_dist + i * 500.0, in_pits=in_pits_mid and i == 5))


def _session(tmp_path):
    (d,) = [p for p in tmp_path.iterdir() if p.is_dir()]
    return d, json.loads((d / "session.json").read_text("utf-8"))


def test_laps_written_and_timed(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0)
    _feed_lap(rec, 2, 100.0)
    _feed_lap(rec, 3, 200.0)
    d, sess = _session(tmp_path)
    assert (d / "lap_001.csv").exists() and (d / "lap_002.csv").exists()
    laps = {l["lap"]: l for l in sess["laps"]}
    assert laps[1]["complete"] and laps[1]["lap_time"] == 100.0
    rec.close()
    _, sess = _session(tmp_path)
    laps = {l["lap"]: l for l in sess["laps"]}
    assert laps[3]["complete"] is False and laps[3]["lap_time"] is None
    assert sess["vehicle_name"] == "Corvette #81"


def test_csv_expands_wheels(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0)
    rec.close()
    d, _ = _session(tmp_path)
    with open(d / "lap_001.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 10
    assert {"ride_height_fl", "ride_height_rr", "slip_angle_rl"} <= set(rows[0])


def test_pit_visit_marks_incomplete(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0)
    _feed_lap(rec, 2, 100.0, in_pits_mid=True)
    _feed_lap(rec, 3, 200.0)
    _, sess = _session(tmp_path)
    laps = {l["lap"]: l for l in sess["laps"]}
    assert laps[2]["complete"] is False


def test_recording_started_mid_lap_is_incomplete(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0, start_dist=2000.0)
    _feed_lap(rec, 2, 100.0)
    _, sess = _session(tmp_path)
    assert {l["lap"]: l for l in sess["laps"]}[1]["complete"] is False


def test_same_lap_number_after_garage_return_is_split(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0)
    for i in range(5):  # metade da volta 2
        rec.feed(INFO, _s(100.0 + i * 0.5, 2, i * 500.0))
    # foi para a garagem (sem amostras) e voltou 60 s depois, mesma volta 2, do início
    for i in range(10):
        rec.feed(INFO, _s(200.0 + i * 0.5, 2, i * 500.0))
    rec.feed(INFO, _s(300.0, 3, 0.0))
    d, sess = _session(tmp_path)
    lap2 = [l for l in sess["laps"] if l["lap"] == 2]
    assert len(lap2) == 2
    assert lap2[0]["complete"] is False
    assert lap2[1]["complete"] is True and lap2[1]["lap_time"] == 100.0
    assert (d / "lap_002_b.csv").exists()


def test_lap_dist_drop_in_same_lap_is_split(tmp_path):
    rec = LapRecorder(tmp_path)
    for i in range(5):
        rec.feed(INFO, _s(i * 0.5, 0, 1000.0 + i * 20.0))
    rec.feed(INFO, _s(2.5, 0, 5.0))  # reinício na mesma volta 0, sem lacuna de tempo
    rec.close()
    _, sess = _session(tmp_path)
    assert len(sess["laps"]) == 2


def test_lap_reset_never_overwrites(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0)
    _feed_lap(rec, 2, 100.0)
    _feed_lap(rec, 1, 200.0)  # sessão reiniciada
    rec.close()
    d, sess = _session(tmp_path)
    assert (d / "lap_001.csv").exists() and (d / "lap_001_b.csv").exists()
    lap2 = [l for l in sess["laps"] if l["lap"] == 2][0]
    assert lap2["complete"] is False
    assert len(sess["laps"]) == 3
