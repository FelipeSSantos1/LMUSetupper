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


def test_saved_after_identification_is_found(tmp_path):
    # Final #1: ajuste sem arquivo, depois "Save" -> na leitura seguinte o arquivo aparece.
    (tmp_path / TRACK).mkdir()
    w = SetupWatcher(tmp_path, fetch=lambda: GARAGE, clock=lambda: 1.0)
    assert w.poll(TRACK).label == "setup sem arquivo"
    shutil.copyfile(FIXT / "wg_loaded.svm", tmp_path / TRACK / "saved.svm")
    assert w.poll(TRACK).label == "saved"


def test_poll_without_track_resolves_later(root):
    # Final #2: REST lido antes de haver telemetria (track desconhecida).
    w = SetupWatcher(root, fetch=lambda: GARAGE, clock=lambda: 1.0)
    a = w.poll(None)
    assert a is not None and a.files == ()
    assert w.poll(TRACK).label == "wg_loaded"


def test_compound_change_is_new_setup():
    # Final minor #5: trocar o composto é outra versão de setup.
    g = copy.deepcopy(GARAGE)
    g["WM_COMPOUND-W_FL"]["value"] = 2
    assert setup_id(_values(g)) != setup_id(_values())


def test_identify_ignores_compound(root):
    g = copy.deepcopy(GARAGE)
    for w in ("FL", "FR", "RL", "RR"):
        g[f"WM_COMPOUND-W_{w}"]["value"] = 1  # REST "Medium" = 1, .svm = 0
    assert [p.name for p in identify_files(_values(g), root / TRACK)] == ["wg_loaded.svm"]


def test_background_poller_never_blocks(root):
    # Gravação real: com o carro na pista o REST fica pendurado ~0,3 s a cada consulta,
    # abrindo buracos na telemetria. A consulta roda em outra thread.
    import threading
    import time

    from lmu_setup_coach.core.active_setup import BackgroundSetupPoller

    release = threading.Event()

    def slow_fetch():
        release.wait(5)
        return GARAGE

    poller = BackgroundSetupPoller(SetupWatcher(root, fetch=slow_fetch, clock=lambda: 1.0), period=0.01)
    poller.start()
    try:
        poller.set_track(TRACK)
        t0 = time.perf_counter()
        for _ in range(100):
            assert poller.latest() is None  # REST ainda pendurado: nada bloqueia
        assert time.perf_counter() - t0 < 0.1
        release.set()
        deadline = time.perf_counter() + 2
        while (poller.latest() is None or poller.latest().label != "wg_loaded") and time.perf_counter() < deadline:
            time.sleep(0.01)  # a 1ª leitura pode ter saído antes de a pista ser conhecida
        assert poller.latest().label == "wg_loaded"
    finally:
        release.set()
        poller.stop()


def test_watcher_calls_on_garage(root):
    calls = []
    answers = [GarageUnavailable("404"), GARAGE]

    def fake_fetch():
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    w = SetupWatcher(root, fetch=fake_fetch, clock=lambda: 1.0, on_garage=lambda m, f: calls.append((m, f)))
    w.poll(TRACK)
    assert calls == []
    w.poll(TRACK)
    assert len(calls) == 1
    mapped, files = calls[0]
    assert mapped[("SUSPENSION", "FrontAntiSway")].index == 10
    assert [p.name for p in files] == ["wg_loaded.svm"]


def test_on_garage_error_does_not_stop_tracking(root):
    def boom(mapped, files):
        raise PermissionError("cars/x.json em uso")

    w = SetupWatcher(root, fetch=lambda: GARAGE, clock=lambda: 1.0, on_garage=boom)
    active = w.poll(TRACK)
    assert active is not None and [p.name for p in active.files] == ["wg_loaded.svm"]
