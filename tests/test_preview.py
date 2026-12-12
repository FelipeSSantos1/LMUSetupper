import json

from lmu_setup_coach.preview import prepare_copy


def _make_source(tmp_path):
    src = tmp_path / "real"
    for name in ("20261210_100000_a", "20261211_100000_b", "20261212_100000_c"):
        (src / "recordings" / name).mkdir(parents=True)
        (src / "recordings" / name / "session.json").write_text("{}", "utf-8")
    steam = tmp_path / "steam" / "Car"
    steam.mkdir(parents=True)
    (steam / "a.svm").write_text("x", "utf-8")
    (steam / "b.txt").write_text("y", "utf-8")
    (src / "settings.json").write_text(json.dumps({"setups_root": str(tmp_path / "steam")}), "utf-8")
    return src


def test_copy_takes_recent_sessions_and_never_points_at_the_real_folders(tmp_path):
    src = _make_source(tmp_path)
    before = sorted((p, p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file())

    dest = tmp_path / "copy"
    prepare_copy(src, dest, sessions=2)

    assert sorted(p.name for p in (dest / "recordings").iterdir()) == ["20261211_100000_b", "20261212_100000_c"]
    assert json.loads((dest / "settings.json").read_text("utf-8"))["setups_root"] == str(dest / "setups")
    assert (dest / "setups" / "Car" / "a.svm").exists()
    assert not (dest / "setups" / "Car" / "b.txt").exists()
    after = sorted((p, p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file() and dest not in p.parents)
    assert after == before


def test_existing_copy_is_reused(tmp_path):
    src = _make_source(tmp_path)
    dest = tmp_path / "copy"
    prepare_copy(src, dest, sessions=1)
    other = tmp_path / "other"
    (other / "recordings" / "20270101_000000_z").mkdir(parents=True)
    prepare_copy(other, dest, sessions=1)
    assert [p.name for p in (dest / "recordings").iterdir()] == ["20261212_100000_c"]
