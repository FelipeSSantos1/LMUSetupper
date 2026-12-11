import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from lmu_setup_coach.core.feelings import set_feeling
from lmu_setup_coach.core.known_ranges import save_rest_ranges
from lmu_setup_coach.core.neutral_zone import NeutralZone, zone_path
from lmu_setup_coach.core.settings import CoachSettings
from lmu_setup_coach.core.setup_keymap import garage_to_svm
from lmu_setup_coach.core.suggest import apply, resolve_base, suggest_for_session
from lmu_setup_coach.core.svm import read_svm
from tests.core.test_session_analysis import TRACK, make_session

FIXT = Path(__file__).parent.parent / "fixtures"
LABEL = "FSS Corvette 1.5.0"


@pytest.fixture
def env(tmp_path):
    session = make_session(tmp_path)
    # duas voltas válidas iguais (a 2ª era incompleta no make_session)
    meta = json.loads((session / "session.json").read_text("utf-8"))
    meta["laps"][1].update(complete=True, lap_time=108.5, setup_id="abc", setup_label=LABEL)
    meta["vehicle_model"] = "Chevrolet Corvette Z06 LMGT3."
    (session / "session.json").write_text(json.dumps(meta), "utf-8")
    setups = tmp_path / "setups"
    (setups / TRACK).mkdir(parents=True)
    shutil.copyfile(FIXT / "wg_loaded.svm", setups / TRACK / f"{LABEL}.svm")
    app = tmp_path / "app"
    cls = read_svm(FIXT / "wg_loaded.svm").vehicle_class
    save_rest_ranges(app, cls, garage_to_svm(json.loads((FIXT / "garage_wg.json").read_text("utf-8"))))
    return session, app, CoachSettings(setups_root=str(setups)), setups


def test_resolve_base_refuses_ambiguous(tmp_path):
    for label in (None, "setup sem arquivo", "x (ou outros 1)", "nao existe"):
        with pytest.raises(ValueError):
            resolve_base(tmp_path, TRACK, label)


def test_suggest_real_session(env):
    session, app, settings, _ = env
    set_feeling(session, 1, 1, "entrada", "understeer")
    r = suggest_for_session(session, app, settings)
    assert r.setup_label == LABEL and r.laps_used == 2
    assert len(r.proposals) <= settings.max_changes
    bb = [p for p in r.proposals if p.param == "brake_bias"]
    assert bb and bb[0].delta in (1, 2)  # 2 quando os dados também pedem (3+ votos)
    assert bb[0].changes[0].new_index == 30 + bb[0].delta
    assert any("C1 entrada: você: understeer" in x for x in bb[0].reasons)
    assert zone_path(app, "Chevrolet Corvette Z06 LMGT3.", TRACK).exists()
    assert any("zona neutra" in w for w in r.warnings)


def test_nothing_to_change(env):
    session, app, settings, _ = env
    NeutralZone("Chevrolet Corvette Z06 LMGT3.", TRACK, 0.5, 5.0, LABEL, 2).save(
        zone_path(app, "Chevrolet Corvette Z06 LMGT3.", TRACK)
    )
    r = suggest_for_session(session, app, replace(settings, floor_min_mm=0.0, wheelspin_max=1.0))
    assert r.proposals == []


def test_apply_writes_readable_version(env):
    session, app, settings, setups = env
    set_feeling(session, 1, 1, "entrada", "understeer")
    r = suggest_for_session(session, app, settings)
    out = apply(r, app, settings)
    assert out == setups / TRACK / f"{LABEL}_V2.svm"
    text = out.read_text("utf-8")
    bb = next(p for p in r.proposals if p.param == "brake_bias")
    assert f"RearBrakeSetting={30 + bb.delta}" in text
    assert (setups / TRACK / f"{LABEL}_V2.json").exists()


def test_apply_refuses_changed_base(env):
    session, app, settings, setups = env
    set_feeling(session, 1, 1, "entrada", "understeer")
    r = suggest_for_session(session, app, settings)
    base = setups / TRACK / f"{LABEL}.svm"
    base.write_text(base.read_text("utf-8").replace("RearBrakeSetting=30", "RearBrakeSetting=33"), "utf-8")
    with pytest.raises(ValueError, match="mudou"):
        apply(r, app, settings)
    assert not (setups / TRACK / f"{LABEL}_V2.svm").exists()
