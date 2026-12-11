import json
import shutil
from pathlib import Path

import pytest

from lmu_setup_coach.core import setup_store
from lmu_setup_coach.core.setup_store import (
    ChangeRecord,
    base_name,
    next_version_stem,
    save_new_version,
)
from lmu_setup_coach.core.svm import read_svm

FIX = Path(__file__).parent.parent / "fixtures" / "sample.svm"


@pytest.mark.parametrize(
    "stem,existing,expected",
    [
        ("Monza_Quali", [], "Monza_Quali_V2"),
        ("Monza_Quali", ["Monza_Quali_V2"], "Monza_Quali_V3"),
        ("Monza_Quali_V3", ["Monza_Quali", "Monza_Quali_V2", "Monza_Quali_V3"], "Monza_Quali_V4"),
        ("X", ["X_V2", "X_V5"], "X_V6"),
        ("HYMO 1.4.3 Z06 BAH ER", ["HYMO 1.4.3 Z06 BAH ER_V2"], "HYMO 1.4.3 Z06 BAH ER_V3"),
        ("X_v2", ["X_v2"], "X_V3"),
        ("X", ["XY_V9", "X_V2"], "X_V3"),
    ],
)
def test_next_version_stem(stem, existing, expected):
    assert next_version_stem(stem, existing) == expected


def test_base_name():
    assert base_name("Monza_Quali_V12") == "Monza_Quali"
    assert base_name("Monza_Quali") == "Monza_Quali"


def test_save_new_version(tmp_path):
    base = tmp_path / "HYMO 1.4.3 Z06 BAH ER.svm"
    shutil.copyfile(FIX, base)
    ch = [ChangeRecord("SUSPENSION", "FrontAntiSway", 13, 12, "teste", ["C5"], "manual")]
    p = save_new_version(base, ch)
    assert p.name == "HYMO 1.4.3 Z06 BAH ER_V2.svm"
    assert read_svm(p).get("SUSPENSION", "FrontAntiSway").index == 12
    meta = json.loads(p.with_suffix(".json").read_text("utf-8"))
    assert meta["base"] == base.name and meta["changes"][0]["new_index"] == 12
    assert base.read_bytes() == FIX.read_bytes()
    assert save_new_version(base, ch).name.endswith("_V3.svm")


def test_case_insensitive_names(tmp_path):
    base = tmp_path / "foo.svm"
    shutil.copyfile(FIX, base)
    (tmp_path / "Foo_V3.svm").write_text("x", "utf-8")
    ch = [ChangeRecord("SUSPENSION", "FrontAntiSway", 13, 12, "t", [], "manual")]
    assert save_new_version(base, ch).name == "foo_V4.svm"


def test_orphan_json_is_skipped(tmp_path):
    base = tmp_path / "X.svm"
    shutil.copyfile(FIX, base)
    (tmp_path / "X_V6.json").write_text("{}", "utf-8")  # .svm apagado pelo usuário
    ch = [ChangeRecord("SUSPENSION", "FrontAntiSway", 13, 12, "t", [], "manual")]
    assert save_new_version(base, ch).name == "X_V7.svm"


def test_never_overwrites(tmp_path, monkeypatch):
    base = tmp_path / "X.svm"
    shutil.copyfile(FIX, base)
    (tmp_path / "X_V2.svm").write_text("original", "utf-8")
    monkeypatch.setattr(setup_store, "next_version_stem", lambda stem, existing: "X_V2")
    ch = [ChangeRecord("SUSPENSION", "FrontAntiSway", 13, 12, "teste", [], "manual")]
    with pytest.raises(FileExistsError):
        save_new_version(base, ch)
    assert (tmp_path / "X_V2.svm").read_text("utf-8") == "original"


def test_save_with_displays(tmp_path):
    import shutil
    from pathlib import Path as _P

    from lmu_setup_coach.core.setup_store import ChangeRecord, save_new_version

    base = tmp_path / "Base.svm"
    shutil.copyfile(_P(__file__).parent.parent / "fixtures" / "wg_loaded.svm", base)
    out = save_new_version(
        base,
        [ChangeRecord("SUSPENSION", "FrontAntiSway", 10, 9, "teste", [], "regra")],
        {("SUSPENSION", "FrontAntiSway"): "P9"},
    )
    assert out.name == "Base_V2.svm"
    assert "FrontAntiSwaySetting=9//P9" in out.read_text("utf-8")


def test_sidecar_has_intents(tmp_path):
    base = tmp_path / "X.svm"
    shutil.copyfile(FIX, base)
    ch = [ChangeRecord("SUSPENSION", "FrontAntiSway", 13, 12, "teste", ["C5 entrada"], "manual")]
    intents = [{"corner": 5, "phase": "entrada", "kind": "mais_rotacao"}]
    p = save_new_version(base, ch, intents=intents)
    assert json.loads(p.with_suffix(".json").read_text("utf-8"))["intents"] == intents


def test_sidecar_intents_default_empty(tmp_path):
    base = tmp_path / "X.svm"
    shutil.copyfile(FIX, base)
    ch = [ChangeRecord("SUSPENSION", "FrontAntiSway", 13, 12, "teste", [], "manual")]
    p = save_new_version(base, ch)
    assert json.loads(p.with_suffix(".json").read_text("utf-8"))["intents"] == []
