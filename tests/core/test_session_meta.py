import json

from lmu_setup_coach.core.session_meta import (
    delete_session, has_complete_lap, prune_empty_sessions, read_meta, set_excluded,
)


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


def _with_laps(root, name, laps):
    d = root / name
    d.mkdir(parents=True)
    (d / "session.json").write_text(json.dumps({"track_name": "T", "laps": laps}), "utf-8")
    (d / "lap_001.csv").write_text("t\n0\n", "utf-8")
    return d


def test_has_complete_lap(tmp_path):
    assert has_complete_lap(_with_laps(tmp_path, "a", [])) is False
    assert has_complete_lap(_with_laps(tmp_path, "b", [{"lap": 0, "complete": False}])) is False
    # volta completa mas inválida (corte de pista) ainda conta: a telemetria serve
    assert has_complete_lap(_with_laps(tmp_path, "c", [{"lap": 1, "complete": True, "invalid": True}])) is True
    broken = tmp_path / "d"
    broken.mkdir()
    (broken / "session.json").write_text("{pela metade", "utf-8")
    assert has_complete_lap(broken) is None
    assert has_complete_lap(tmp_path / "nao-existe") is None


def test_prune_removes_only_sessions_without_complete_laps(tmp_path):
    _with_laps(tmp_path, "vazia", [])
    _with_laps(tmp_path, "so_saida", [{"lap": 0, "complete": False}])
    _with_laps(tmp_path, "com_volta", [{"lap": 1, "complete": True}])
    _with_laps(tmp_path, "atual", [])
    (tmp_path / "sem_json").mkdir()
    removed = prune_empty_sessions(tmp_path, keep={"atual"})
    assert sorted(removed) == ["so_saida", "vazia"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["atual", "com_volta", "sem_json"]


def test_prune_without_recordings_dir(tmp_path):
    assert prune_empty_sessions(tmp_path / "nao-existe") == []


def test_delete_session_removes_the_folder_and_leaves_no_trash(tmp_path):
    d = _with_laps(tmp_path, "s", [{"lap": 1, "complete": True}])
    delete_session(d)
    assert list(tmp_path.iterdir()) == []


def test_prune_clears_leftover_trash(tmp_path):
    left = tmp_path / ".trash" / "velha"
    left.mkdir(parents=True)
    (left / "session.json").write_text("{}", "utf-8")
    prune_empty_sessions(tmp_path)
    assert not (tmp_path / ".trash").exists()
