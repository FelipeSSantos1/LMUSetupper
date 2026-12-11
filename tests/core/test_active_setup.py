import copy
import json
import shutil
from pathlib import Path

import pytest

from lmu_setup_coach.core.active_setup import (
    SetupWatcher,
    identify_files,
    setup_id,
    setup_values,
)
from lmu_setup_coach.core.garage_client import GarageUnavailable
from lmu_setup_coach.core.setup_keymap import garage_to_svm

FIXT = Path(__file__).parent.parent / "fixtures"
GARAGE = json.loads((FIXT / "garage_wg.json").read_text("utf-8"))
TRACK = "Watkins Glen International"


def _values(g=GARAGE):
    return setup_values(garage_to_svm(g))


@pytest.fixture
def root(tmp_path):
    d = tmp_path / TRACK
    d.mkdir()
    shutil.copyfile(FIXT / "wg_loaded.svm", d / "wg_loaded.svm")
    text = (FIXT / "wg_loaded.svm").read_text("utf-8")
    (d / "other.svm").write_text(text.replace("FrontAntiSwaySetting=10//P10", "FrontAntiSwaySetting=9//P9"), "utf-8")
    return tmp_path


def test_identify_loaded_file(root):
    assert [p.name for p in identify_files(_values(), root / TRACK)] == ["wg_loaded.svm"]


def test_identical_copies_are_ambiguous(root):
    shutil.copyfile(root / TRACK / "wg_loaded.svm", root / TRACK / "wg_copy.svm")
    files = identify_files(_values(), root / TRACK)
    assert [p.name for p in files] == ["wg_copy.svm", "wg_loaded.svm"]


def test_fuel_does_not_change_setup_id():
    g = copy.deepcopy(GARAGE)
    g["VM_FUEL_LEVEL"]["value"] += 10
    assert setup_id(_values(g)) == setup_id(_values())
    g["VM_FRONT_ANTISWAY"]["value"] -= 1
    assert setup_id(_values(g)) != setup_id(_values())


def test_watcher_keeps_last_setup_on_404(root):
    answers = [GarageUnavailable("404"), GARAGE, GarageUnavailable("404")]

    def fake_fetch():
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    w = SetupWatcher(root, fetch=fake_fetch, clock=lambda: 1.0)
    assert w.poll(TRACK) is None
    active = w.poll(TRACK)
    assert active.label == "wg_loaded" and not active.ambiguous
    assert w.poll(TRACK) is active


def test_labels(root):
    shutil.copyfile(root / TRACK / "wg_loaded.svm", root / TRACK / "wg_copy.svm")
    w = SetupWatcher(root, fetch=lambda: GARAGE, clock=lambda: 1.0)
    a = w.poll(TRACK)
    assert a.ambiguous and a.label == "wg_copy (ou outros 1)"
    w2 = SetupWatcher(root, fetch=lambda: GARAGE, clock=lambda: 1.0)
    assert w2.poll("Pista Sem Pasta").label == "setup sem arquivo"
