import json

from lmu_setup_coach.core.session_meta import read_meta, set_excluded


def _session(tmp_path):
    d = tmp_path / "s"
    d.mkdir()
    laps = [{"lap": 1, "file": "lap_001.csv", "complete": True, "invalid": False, "lap_time": 100.0},
            {"lap": 2, "file": "lap_002.csv", "complete": True, "invalid": False, "lap_time": 101.0}]
    (d / "session.json").write_text(json.dumps({"track_name": "T", "laps": laps}), "utf-8")
    return d


def test_excluded_lap_reads_as_invalid_with_a_reason(tmp_path):
    d = _session(tmp_path)
    set_excluded(d, 2, True)
    laps = {l["lap"]: l for l in read_meta(d)["laps"]}
    assert laps[1]["invalid"] is False and laps[1].get("excluded") is not True
    assert laps[2]["invalid"] is True and laps[2]["excluded"] is True
    assert laps[2]["invalid_reason"] == "excluída por você"


def test_restoring_brings_the_lap_back_exactly(tmp_path):
    d = _session(tmp_path)
    set_excluded(d, 2, True)
    set_excluded(d, 2, False)
    laps = {l["lap"]: l for l in read_meta(d)["laps"]}
    assert laps[2]["invalid"] is False and laps[2].get("excluded") is not True
    assert not (d / "excluded_laps.json").exists() or json.loads((d / "excluded_laps.json").read_text("utf-8"))["laps"] == []


def test_recorder_rewriting_session_json_does_not_lose_exclusions(tmp_path):
    d = _session(tmp_path)
    set_excluded(d, 1, True)
    meta = json.loads((d / "session.json").read_text("utf-8"))
    (d / "session.json").write_text(json.dumps(meta), "utf-8")  # o gravador regrava o arquivo
    assert next(l for l in read_meta(d)["laps"] if l["lap"] == 1)["excluded"] is True


def test_broken_exclusion_file_is_ignored(tmp_path):
    d = _session(tmp_path)
    (d / "excluded_laps.json").write_text("{nao eh json", "utf-8")
    assert all(not l.get("excluded") for l in read_meta(d)["laps"])
