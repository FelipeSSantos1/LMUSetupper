import json
import math
import shutil
from pathlib import Path

import pytest

from lmu_setup_coach.core.feelings import set_feeling
from lmu_setup_coach.core.lap_data import load_lap
from lmu_setup_coach.core.neutral_zone import NeutralZone, zone_path
from lmu_setup_coach.core.session_analysis import analyze_session
from lmu_setup_coach.core.session_view import (
    SessionBusy,
    build_minimap,
    lap_detail,
    list_sessions,
    session_overview,
)
from tests.core.test_session_analysis import TRACK, _add_short_old_lap, make_session


def _meta(root: Path, name: str, **extra) -> Path:
    d = root / name
    d.mkdir(parents=True)
    meta = {"vehicle_name": "Corvette", "vehicle_model": "y", "vehicle_class": "GT3",
            "track_name": "Bahrain", "laps": [
                {"lap": 1, "file": "lap_001.csv", "complete": True, "invalid": False,
                 "lap_time": 100.0, "setup_label": "A"},
                {"lap": 2, "file": "lap_002.csv", "complete": False, "invalid": False, "lap_time": None},
            ], **extra}
    (d / "session.json").write_text(json.dumps(meta), "utf-8")
    return d


def test_list_sessions_newest_first_and_skips_broken(tmp_path):
    rec = tmp_path / "rec"
    _meta(rec, "20261211_100000_Bahrain_Corvette")
    _meta(rec, "20261211_120000_Bahrain_Corvette")
    (rec / "20261211_130000_sem_json").mkdir()
    broken = rec / "20261211_140000_truncado"
    broken.mkdir()
    (broken / "session.json").write_text('{"vehicle_name": "x", "lap', "utf-8")
    items = list_sessions(rec)
    assert [i["id"] for i in items] == ["20261211_120000_Bahrain_Corvette", "20261211_100000_Bahrain_Corvette"]
    first = items[0]
    assert first["track"] == "Bahrain" and first["car"] == "Corvette"
    assert first["laps_total"] == 2 and first["laps_valid"] == 1
    assert first["setups"] == ["A"]
    assert first["started"].startswith("2026-12-11T12:00:00")


def test_list_sessions_missing_dir(tmp_path):
    assert list_sessions(tmp_path / "nada") == []


def test_overview_lists_all_laps_with_valid_flag(tmp_path):
    s = make_session(tmp_path)
    ov = session_overview(s, tmp_path / "app")
    assert [l["valid"] for l in ov["laps"]] == [True, False, False]
    assert ov["track"] == TRACK and ov["id"] == "sess"
    assert len(ov["corners"]) >= 8
    assert {"n", "start", "apex", "end"} <= set(ov["corners"][0])
    assert 0 < len(ov["minimap"]["points"]) <= 300
    assert ov["zone"] is None


def test_overview_reports_zone(tmp_path):
    s = make_session(tmp_path)
    app = tmp_path / "app"
    NeutralZone("y", TRACK, 0.5, 0.4, "Base", 5).save(zone_path(app, "y", TRACK))
    z = session_overview(s, app)["zone"]
    assert z["low"] == pytest.approx(0.1) and z["high"] == pytest.approx(0.9)
    assert z["text"] == "+0.10°..+0.90°" and z["laps"] == 5 and z["source_setup"] == "Base"


def test_lap_detail_side_follows_zone(tmp_path):
    s = make_session(tmp_path)
    app = tmp_path / "app"
    assert all(
        ph["side"] is None
        for c in lap_detail(s, app, 1)["corners"] for ph in c["phases"].values()
    )
    zone = NeutralZone("y", TRACK, 0.0, 0.5, "Base", 5)
    zone.save(zone_path(app, "y", TRACK))
    detail = lap_detail(s, app, 1)
    assert detail["lap_time"] == pytest.approx(108.42) and detail["setup_label"] == "FSS Corvette 1.5.0"
    seen = 0
    for c in detail["corners"]:
        assert set(c["phases"]) == {"entrada", "meio", "saida"}
        for ph in c["phases"].values():
            if ph["balance_deg"] is None:
                assert ph["side"] is None
            else:
                assert ph["side"] == zone.side(ph["balance_deg"])
                seen += 1
    assert seen > 0


def test_lap_detail_includes_feeling(tmp_path):
    s = make_session(tmp_path)
    app = tmp_path / "app"
    set_feeling(s, 1, 5, "entrada", "understeer")
    c5 = next(c for c in lap_detail(s, app, 1)["corners"] if c["n"] == 5)
    assert c5["phases"]["entrada"]["feeling"] == "understeer"
    assert c5["phases"]["meio"]["feeling"] is None


@pytest.mark.parametrize("lap", [3, 2, 99])
def test_lap_detail_rejects_invalid_lap(tmp_path, lap):
    s = make_session(tmp_path)
    with pytest.raises(LookupError):
        lap_detail(s, tmp_path / "app", lap)


def test_minimap_is_normalized_and_closed(tmp_path):
    s = make_session(tmp_path)
    tm, laps, _ = analyze_session(s, tmp_path / "app")
    lap = load_lap(s / laps[0].file, track_length=tm.length)
    mm = build_minimap(lap, tm, max_points=200)
    pts = mm["points"]
    assert 50 < len(pts) <= 200
    assert all(0 <= x <= 1000 and 0 <= y <= 1000 for x, y in pts)
    assert max(max(x for x, _ in pts), max(y for _, y in pts)) == pytest.approx(1000, abs=1)
    assert math.dist(pts[0], pts[-1]) < 50
    assert [c["n"] for c in mm["corners"]] == [c.number for c in tm.corners]
    assert all(0 <= c["x"] <= 1000 and 0 <= c["y"] <= 1000 for c in mm["corners"])


def test_views_are_strict_json(tmp_path):
    s = make_session(tmp_path)
    app = tmp_path / "app"
    json.dumps(session_overview(s, app), allow_nan=False)
    json.dumps(lap_detail(s, app, 1), allow_nan=False)


def test_truncated_session_json_raises_session_busy(tmp_path):
    s = make_session(tmp_path)
    text = (s / "session.json").read_text("utf-8")
    (s / "session.json").write_text(text[: len(text) // 2], "utf-8")
    with pytest.raises(SessionBusy):
        session_overview(s, tmp_path / "app")
    with pytest.raises(SessionBusy):
        lap_detail(s, tmp_path / "app", 1)


def test_unreadable_session_json_is_busy(tmp_path, monkeypatch):
    s = make_session(tmp_path)
    real = Path.read_text

    def flaky(self, *a, **k):
        if self.name == "session.json":
            raise PermissionError("em uso")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", flaky)
    with pytest.raises(SessionBusy):
        session_overview(s, tmp_path / "app")


def test_old_short_lap_is_shown_invalid_and_does_not_draw_the_minimap(tmp_path):
    from tests.core.test_session_analysis import _add_short_old_lap

    s = make_session(tmp_path)
    _add_short_old_lap(s)
    ov = session_overview(s, tmp_path / "app")
    assert [(l["lap"], l["valid"]) for l in ov["laps"]] == [(1, True), (2, False), (3, False), (4, False)]
    pts = ov["minimap"]["points"]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    assert max(xs) - min(xs) > 300 and max(ys) - min(ys) > 300  # um circuito, não uma linha reta


def test_virtual_detail_needs_two_laps_and_has_the_lap_detail_shape(tmp_path):
    from lmu_setup_coach.core.session_view import virtual_detail

    s = make_session(tmp_path)
    with pytest.raises(ValueError, match="pelo menos 2"):
        virtual_detail(s, tmp_path / "app")  # só a volta 1 é válida
    meta = json.loads((s / "session.json").read_text("utf-8"))
    meta["laps"][2].update(invalid=False, setup_id="abc", setup_label="FSS Corvette 1.5.0")  # a volta 3 passa a valer
    (s / "session.json").write_text(json.dumps(meta), "utf-8")
    v = virtual_detail(s, tmp_path / "app")
    single = lap_detail(s, tmp_path / "app", 1)
    assert v["virtual"] is True and v["laps"] == [1, 3] and v["lap"] is None
    assert [c["n"] for c in v["corners"]] == [c["n"] for c in single["corners"]]
    assert set(v["corners"][0]["phases"]["meio"]) >= set(single["corners"][0]["phases"]["meio"])
    json.dumps(v, allow_nan=False)  # JSON estrito, como o resto


def test_minimap_is_not_mirrored_north_is_up_and_east_is_right():
    import numpy as np
    from lmu_setup_coach.core.lap_data import LapData
    from lmu_setup_coach.core.track_map import Corner, TrackMap

    # O carro anda 500 m para o norte (z cresce) e faz uma curva à DIREITA, seguindo 500 m para o leste (x cresce).
    z = np.concatenate([np.arange(0.0, 501.0, 10.0), np.full(50, 500.0)])
    x = np.concatenate([np.zeros(51), np.arange(10.0, 501.0, 10.0)])
    lap = LapData({"pos_x": x, "pos_z": z}, np.arange(len(x)) * 10.0, 1000.0)
    mm = build_minimap(lap, TrackMap("t", 1000.0, [Corner(1, 400.0, 500.0, 600.0)]))
    pts = mm["points"]
    assert pts[0][1] > pts[-1][1]   # começa embaixo da tela e termina no alto: o norte fica em cima
    assert pts[-1][0] > pts[0][0]   # e termina à direita: o leste fica à direita (uma curva à direita continua à direita)
    c = mm["corners"][0]
    assert c["x"] == pytest.approx(0.0, abs=5) and c["y"] == pytest.approx(min(y for _, y in pts), abs=5)


def test_list_sessions_tells_which_setup_each_valid_lap_used(tmp_path):
    laps = [
        {"lap": 1, "file": "lap_001.csv", "complete": True, "invalid": False, "lap_time": 100.0, "setup_label": "A"},
        {"lap": 2, "file": "lap_002.csv", "complete": True, "invalid": False, "lap_time": 99.0, "setup_label": "A"},
        {"lap": 3, "file": "lap_003.csv", "complete": True, "invalid": False, "lap_time": 98.0, "setup_label": "B"},
        {"lap": 4, "file": "lap_004.csv", "complete": False, "invalid": False, "lap_time": None, "setup_label": "C"},
        {"lap": 5, "file": "lap_005.csv", "complete": True, "invalid": True, "lap_time": 97.0, "setup_label": "D"},
        {"lap": 6, "file": "lap_006.csv", "complete": True, "invalid": False, "lap_time": 96.0, "setup_label": None},
    ]
    _meta(tmp_path / "rec", "20261211_100000_Bahrain_Corvette", laps=laps)
    (item,) = list_sessions(tmp_path / "rec")
    # só as voltas válidas contam; a volta incompleta (C) e a inválida (D) não mostram o setup delas
    assert item["setup_laps"] == [{"label": "A", "laps": 2}, {"label": "B", "laps": 1}, {"label": None, "laps": 1}]


def test_list_sessions_does_not_count_short_laps(tmp_path):
    s = make_session(tmp_path)
    _add_short_old_lap(s)
    (item,) = list_sessions(tmp_path)
    assert item["laps_total"] == 4 and item["laps_valid"] == 1
    assert item["setup_laps"] == [{"label": "FSS Corvette 1.5.0", "laps": 1}]


def test_list_sessions_counts_a_lap_whose_file_is_missing(tmp_path):
    s = make_session(tmp_path)
    (s / "lap_001.csv").unlink()
    (item,) = list_sessions(tmp_path)
    assert item["laps_valid"] == 1


@pytest.mark.parametrize("content", ["", "lap_dist,speed\n"])
def test_list_sessions_counts_a_lap_whose_file_is_empty_or_header_only(tmp_path, content):
    s = make_session(tmp_path)
    (s / "lap_001.csv").write_text(content, "utf-8")
    (item,) = list_sessions(tmp_path)
    assert item["laps_valid"] == 1


def test_minimap_sends_distance_and_phase_bounds(tmp_path):
    s = make_session(tmp_path)
    tm, laps, _ = analyze_session(s, tmp_path / "app")
    lap = load_lap(s / laps[0].file, track_length=tm.length)
    mm = build_minimap(lap, tm, max_points=200)
    assert len(mm["dist"]) == len(mm["points"])
    assert mm["dist"] == sorted(mm["dist"]) and mm["dist"][0] == pytest.approx(0, abs=1)
    assert mm["length"] == pytest.approx(lap.length, abs=1)
    for c, corner in zip(mm["corners"], tm.corners):
        assert c["phases"]["entrada"][0] == pytest.approx(corner.start, abs=0.05)
        assert c["phases"]["saida"][1] == pytest.approx(corner.end, abs=0.05)
        assert c["phases"]["entrada"][1] == pytest.approx(c["phases"]["meio"][0])
