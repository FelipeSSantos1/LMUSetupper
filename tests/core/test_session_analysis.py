import gzip
import json
import shutil
from pathlib import Path

import pytest

from lmu_setup_coach.core import session_analysis as sa
from lmu_setup_coach.core.session_analysis import analyze_session, short_laps, use_length_cache

REAL = Path(__file__).parent.parent / "fixtures" / "wg_lap.csv.gz"
TRACK = "Watkins Glen International"


def make_session(root: Path) -> Path:
    s = root / "sess"
    s.mkdir()
    with gzip.open(REAL, "rb") as src, open(s / "lap_001.csv", "wb") as dst:
        shutil.copyfileobj(src, dst)
    shutil.copyfile(s / "lap_001.csv", s / "lap_002.csv")
    shutil.copyfile(s / "lap_001.csv", s / "lap_003.csv")
    laps = [
        {"lap": 1, "file": "lap_001.csv", "complete": True, "invalid": False, "lap_time": 108.42,
         "setup_id": "abc", "setup_label": "FSS Corvette 1.5.0"},
        {"lap": 2, "file": "lap_002.csv", "complete": False, "invalid": False, "lap_time": None},
        {"lap": 3, "file": "lap_003.csv", "complete": True, "invalid": True, "lap_time": 107.0},
    ]
    meta = {"vehicle_name": "x", "vehicle_model": "y", "vehicle_class": "GT3", "track_name": TRACK, "laps": laps}
    (s / "session.json").write_text(json.dumps(meta), "utf-8")
    return s


def test_only_valid_complete_laps(tmp_path):
    tm, laps, _ = analyze_session(make_session(tmp_path), tmp_path / "app")
    assert [l.lap for l in laps] == [1]
    assert laps[0].setup_label == "FSS Corvette 1.5.0"
    assert laps[0].lap_time == pytest.approx(108.42)
    assert len(laps[0].corners) == len(tm.corners) >= 8


def test_track_map_saved_and_reused(tmp_path):
    app = tmp_path / "app"
    tm1, _, _ = analyze_session(make_session(tmp_path), app)
    saved = app / "tracks" / "Watkins_Glen_International.json"
    assert saved.exists()
    before = saved.read_bytes()
    tm2, _, _ = analyze_session(tmp_path / "sess", app)
    assert saved.read_bytes() == before
    assert tm2 == tm1


def test_missing_setup_fields_are_none(tmp_path):
    s = make_session(tmp_path)
    meta = json.loads((s / "session.json").read_text("utf-8"))
    del meta["laps"][0]["setup_id"], meta["laps"][0]["setup_label"]
    (s / "session.json").write_text(json.dumps(meta), "utf-8")
    _, laps, _ = analyze_session(s, tmp_path / "app")
    assert laps[0].setup_label is None


def test_lap_of_other_length_is_skipped(tmp_path):
    # Final #3: mapa de outra configuração da pista (mesmo nome) não é aplicado em silêncio.
    from lmu_setup_coach.core.track_map import Corner, TrackMap, track_map_path

    app = tmp_path / "app"
    TrackMap(TRACK, 3400.0, [Corner(1, 100, 150, 200)]).save(track_map_path(app, TRACK))
    tm, laps, warnings = analyze_session(make_session(tmp_path), app)
    assert laps == []
    assert any("comprimento" in w for w in warnings)


def test_map_without_corners_is_not_saved(tmp_path):
    s = make_session(tmp_path)
    import csv as _csv
    rows = list(_csv.DictReader(open(s / "lap_001.csv", encoding="utf-8")))
    for r in rows:
        r["accel_lat"] = "0.0"
    with open(s / "lap_001.csv", "w", newline="", encoding="utf-8") as f:
        w = _csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    app = tmp_path / "app"
    _, laps, warnings = analyze_session(s, app)
    assert not (app / "tracks").exists()
    assert warnings


def _add_short_old_lap(s: Path, number: int = 4) -> None:
    """Como o gravador antigo deixava: 200 m depois da linha, cabeça com a distância atrasada, 'completa'."""
    import csv as _csv

    rows = list(_csv.DictReader(open(s / "lap_001.csv", encoding="utf-8")))
    n = next(i for i, r in enumerate(rows) if float(r["lap_dist"]) >= 200)
    head = rows[:n]  # ~200 m de volta
    assert n > 10
    for r in head[:3]:
        r["lap_dist"] = "5452.1865234375"
    with open(s / f"lap_{number:03d}.csv", "w", newline="", encoding="utf-8") as f:
        w = _csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(head)
    meta = json.loads((s / "session.json").read_text("utf-8"))
    meta["laps"].append({"lap": number, "file": f"lap_{number:03d}.csv", "complete": True, "invalid": False,
                         "lap_time": 6.59, "setup_id": "abc", "setup_label": "FSS Corvette 1.5.0"})
    (s / "session.json").write_text(json.dumps(meta), "utf-8")


def test_old_short_lap_is_ignored_and_never_becomes_the_reference(tmp_path):
    s = make_session(tmp_path)
    _add_short_old_lap(s)
    tm, laps, warnings = analyze_session(s, tmp_path / "app")
    assert [l.lap for l in laps] == [1]
    assert tm.length > 5000 and len(tm.corners) >= 8  # o mapa veio da volta inteira, não da de 6,6 s
    assert any("Volta 4 ignorada" in w and "percorreu" in w for w in warnings)


def test_only_a_short_lap_gives_no_track_map(tmp_path):
    s = make_session(tmp_path)
    meta = json.loads((s / "session.json").read_text("utf-8"))
    meta["laps"] = []
    (s / "session.json").write_text(json.dumps(meta), "utf-8")
    _add_short_old_lap(s)
    tm, laps, warnings = analyze_session(s, tmp_path / "app")
    assert laps == [] and tm.corners == []
    assert not (tmp_path / "app" / "tracks").exists()


def test_lap_lengths_survive_a_restart(tmp_path, monkeypatch):
    s = make_session(tmp_path)
    _add_short_old_lap(s)
    laps = json.loads((s / "session.json").read_text("utf-8"))["laps"]
    cache = tmp_path / "app" / "cache" / "lap_lengths.json"
    try:
        use_length_cache(cache)
        first = short_laps(s, laps)
        assert cache.exists() and first.keys() == {4}
        sa._LENGTHS.clear()
        use_length_cache(cache)
        monkeypatch.setattr(sa, "load_lap", lambda *a, **k: pytest.fail("leu a volta de novo"))
        assert short_laps(s, laps) == first
    finally:
        use_length_cache(None)


def test_broken_length_cache_is_ignored(tmp_path):
    cache = tmp_path / "lap_lengths.json"
    cache.write_text("{quebrado", "utf-8")
    try:
        use_length_cache(cache)  # não lança
    finally:
        use_length_cache(None)


def test_unexpected_load_error_still_lists_the_session(tmp_path, monkeypatch):
    s = make_session(tmp_path)
    laps = json.loads((s / "session.json").read_text("utf-8"))["laps"]

    def boom(*a, **k):
        raise RuntimeError("zlib/csv qualquer")

    monkeypatch.setattr(sa, "load_lap", boom)
    assert short_laps(s, laps) == {}


def test_rewritten_lap_file_drops_its_stale_cache_entry(tmp_path):
    s = make_session(tmp_path)
    laps = json.loads((s / "session.json").read_text("utf-8"))["laps"]
    cache = tmp_path / "app" / "cache" / "lap_lengths.json"
    sa._LENGTHS.clear()
    use_length_cache(cache)
    short_laps(s, laps)
    lap_file = s / "lap_001.csv"
    old_key = next(k for k in sa._LENGTHS if k[0] == str(lap_file))
    lines = lap_file.read_bytes().splitlines(keepends=True)
    lap_file.write_bytes(b"".join(lines) + lines[-1])  # regravada: outro tamanho/data
    short_laps(s, laps)
    saved = json.loads(cache.read_text("utf-8"))["laps"]
    entries = [e for e in saved if e[0] == str(lap_file)]
    assert len(entries) == 1
    assert (entries[0][1], entries[0][2]) != (old_key[1], old_key[2])


def test_length_cache_of_another_version_is_ignored(tmp_path):
    cache = tmp_path / "lap_lengths.json"
    cache.write_text(json.dumps({"version": 99, "laps": [["x", 1, 1, 5.0]]}), "utf-8")
    sa._LENGTHS.clear()
    use_length_cache(cache)
    assert sa._LENGTHS == {}
