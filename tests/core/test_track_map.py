from pathlib import Path

import pytest

from lmu_setup_coach.core.lap_data import load_lap
from lmu_setup_coach.core.track_map import Corner, TrackMap, detect_corners, track_map_path
from tests.synth import make_lap, write_csv

REAL = Path(__file__).parent.parent / "fixtures" / "wg_lap.csv.gz"


def test_synthetic_corners(tmp_path):
    lap = load_lap(write_csv(make_lap(), tmp_path / "lap.csv"))
    corners = detect_corners(lap)
    assert [c.number for c in corners] == [1, 2, 3]
    expected = [(140, 250, 300), (440, 530, 560), (740, 850, 900)]  # start (frenagem), apex, end
    for c, (s, a, e) in zip(corners, expected):
        assert c.start == pytest.approx(s, abs=10)
        assert c.apex == pytest.approx(a, abs=10)
        assert c.end == pytest.approx(e, abs=10)


def test_phases():
    c = Corner(1, 100.0, 150.0, 200.0)
    assert c.phase_of(110) == "entrada"
    assert c.phase_of(150) == "meio"
    assert c.phase_of(190) == "saida"
    assert c.phase_of(50) is None


def test_direction_change_splits_corners(tmp_path):
    rows = make_lap(corners=((200.0, 400.0),), brake_len=60.0)
    lap0 = load_lap(write_csv(rows, tmp_path / "a.csv"))
    for r, d in zip(rows, lap0.dist):
        if r["accel_lat"] and d > 300:  # segunda metade vira para o outro lado (chicane)
            r["accel_lat"] = -10.0
    corners = detect_corners(load_lap(write_csv(rows, tmp_path / "b.csv")))
    assert len(corners) == 2
    assert corners[1].start >= corners[0].end


def test_flat_out_corner_apex_is_peak_lateral(tmp_path):
    rows = make_lap(corners=((200.0, 400.0),), brake_len=1.0)
    lap0 = load_lap(write_csv(rows, tmp_path / "a.csv"))
    for r, d in zip(rows, lap0.dist):
        if 200 <= d <= 400:
            r["speed"] = 40.0 + (d - 200) * 0.05  # acelerando: menor velocidade na entrada
            r["accel_lat"] = 15.0 - abs(d - 320) * 0.05  # pico em 320 m
    lap = load_lap(write_csv(rows, tmp_path / "b.csv"))
    (c,) = detect_corners(lap)
    peak = lap.dist[int(abs(lap["accel_lat"]).argmax())]
    assert c.apex == pytest.approx(peak, abs=15)
    assert c.apex - c.start > 0.2 * (c.end - c.start)
    assert c.phase_of(c.start + 1) == "entrada"


def test_real_watkins_glen_corners_do_not_overlap():
    corners = detect_corners(load_lap(REAL))
    print("curvas detectadas:", [(c.number, round(c.start), round(c.apex), round(c.end)) for c in corners])
    assert 8 <= len(corners) <= 14
    for prev, cur in zip(corners, corners[1:]):
        assert cur.start >= prev.end
    # nenhuma "curva" engole uma sequência inteira (Esses ~600-1400 m)
    assert all(c.end - c.start < 600 for c in corners)


def test_track_map_roundtrip(tmp_path):
    tm = TrackMap("Watkins Glen International", 5446.0, [Corner(1, 100, 150, 200), Corner(2, 400, 450, 500)])
    p = track_map_path(tmp_path, tm.track_name)
    assert p == tmp_path / "tracks" / "Watkins_Glen_International.json"
    tm.save(p)
    back = TrackMap.load(p)
    assert back == tm
    assert back.corner_at(150).number == 1
    assert back.corner_at(300) is None
