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
    r = suggest_for_session(session, app, replace(settings, floor_min_mm=0.0, wheelspin_max=1.0,
                                                   kerb_vert_max=99.0, kerb_vel_max=99.0))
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


def _store_values(session, values):
    meta = json.loads((session / "session.json").read_text("utf-8"))
    meta["setups"] = {"abc": values}
    (session / "session.json").write_text(json.dumps(meta), "utf-8")


def test_base_edited_after_driving_is_refused(env):
    session, app, settings, setups = env
    _store_values(session, {"CONTROLS.RearBrake": 30, "SUSPENSION.FrontAntiSway": 10})
    suggest_for_session(session, app, settings)  # bate: ok
    base = setups / TRACK / f"{LABEL}.svm"
    base.write_text(base.read_text("utf-8").replace("RearBrakeSetting=30", "RearBrakeSetting=33"), "utf-8")
    with pytest.raises(ValueError, match="CONTROLS.RearBrake"):
        suggest_for_session(session, app, settings)


def test_base_check_also_applies_to_override(env, tmp_path):
    session, app, settings, _ = env
    _store_values(session, {"CONTROLS.RearBrake": 30})
    other = tmp_path / "Outro.svm"
    other.write_text((FIXT / "wg_loaded.svm").read_text("utf-8").replace("RearBrakeSetting=30", "RearBrakeSetting=12"), "utf-8")
    with pytest.raises(ValueError, match="não tem os valores"):
        suggest_for_session(session, app, settings, other)


def test_old_session_without_values_warns(env):
    session, app, settings, _ = env
    r = suggest_for_session(session, app, settings)
    assert any("não foi possível conferir" in w for w in r.warnings)


def test_no_zone_from_derived_version(env):
    session, app, settings, setups = env
    v2 = setups / TRACK / f"{LABEL}_V2.svm"
    shutil.copyfile(setups / TRACK / f"{LABEL}.svm", v2)
    with pytest.raises(ValueError, match="calibre numa sessão do setup base"):
        suggest_for_session(session, app, settings, v2)
    assert not zone_path(app, "Chevrolet Corvette Z06 LMGT3.", TRACK).exists()


def test_unknown_setup_needs_base(env):
    session, app, settings, _ = env
    meta = json.loads((session / "session.json").read_text("utf-8"))
    for l in meta["laps"]:
        l["setup_id"] = l["setup_label"] = None
    (session / "session.json").write_text(json.dumps(meta), "utf-8")
    with pytest.raises(ValueError, match="--base"):
        suggest_for_session(session, app, settings)


def test_unaddressed_problems_are_reported(env):
    session, app, settings, _ = env
    from lmu_setup_coach.core.suggest import unaddressed

    set_feeling(session, 1, 1, "entrada", "understeer")
    r = suggest_for_session(session, app, replace(settings, max_changes=1))
    left = unaddressed(r)
    assert left and all(p not in r.proposals[0].sources for p in left)


def test_balance_intents_only_and_deduplicated():
    from lmu_setup_coach.core.diagnosis import Problem
    from lmu_setup_coach.core.rules import Proposal
    from lmu_setup_coach.core.suggest import balance_intents

    bal = Problem("balanco", 3, "meio", "menos_rotacao", "sensacao", 1.0, "x", None)
    floor = Problem("assoalho", 2, "entrada", "folga_dianteira", "dados", 1.0, "y", 15.0)
    props = [
        Proposal("a", "A", 1, [], [], 1.0, "balanco", [bal, floor]),
        Proposal("b", "B", 1, [], [], 1.0, "balanco", [bal]),
    ]
    assert balance_intents(props) == [{"corner": 3, "phase": "meio", "kind": "menos_rotacao"}]


def test_apply_records_balance_intents(env):
    session, app, settings, setups = env
    set_feeling(session, 1, 1, "entrada", "understeer")
    r = suggest_for_session(session, app, settings)
    out = apply(r, app, settings)
    intents = json.loads(out.with_suffix(".json").read_text("utf-8"))["intents"]
    assert {"corner": 1, "phase": "entrada", "kind": "mais_rotacao"} in intents
    assert all(i["kind"] in ("mais_rotacao", "menos_rotacao") for i in intents)


def test_suggest_reports_margins_kerb_and_opportunities(env):
    session, app, settings, _ = env
    calm = replace(settings, kerb_vert_max=99.0, kerb_vel_max=99.0)
    r = suggest_for_session(session, app, calm)
    assert set(r.margins) == {"front", "rear"} and all(v is None or v > 0 for v in r.margins.values())
    assert isinstance(r.kerb, list) and all({"corner", "axle", "vel", "vert", "laps", "strong"} <= set(k) for k in r.kerb)
    assert r.opportunities, "sem zebra forte nem batente, a mola deve aparecer como oportunidade"
    assert {p.category for p in r.opportunities} == {"oportunidade"}
    assert not ({p.param for p in r.proposals} & {p.param for p in r.opportunities})
    strong = suggest_for_session(session, app, replace(settings, kerb_vert_max=0.01, kerb_vel_max=0.001))
    assert not [p for p in strong.opportunities if p.param.endswith("_spring")]  # zebra forte: nada de mola dura


def test_apply_saves_only_the_proposals_given(env):
    session, app, settings, setups = env
    calm = replace(settings, kerb_vert_max=99.0, kerb_vel_max=99.0)
    r = suggest_for_session(session, app, calm)
    opp = r.opportunities[0]
    path = apply(replace(r, proposals=[opp]), app, calm)
    saved = read_svm(path)
    for c in opp.changes:
        assert saved.get(c.section, c.key).index == c.new_index


def test_kerb_intents_come_from_the_zebra_proposals_only():
    from lmu_setup_coach.core.diagnosis import Problem
    from lmu_setup_coach.core.rules import Proposal
    from lmu_setup_coach.core.suggest import kerb_intents

    z = Problem("zebra", 5, "zebra", "zebra_dianteira", "dados", 1.0, "x", 100.0)
    b = Problem("balanco", 1, "entrada", "mais_rotacao", "dados", 1.0, "y", 100.0)
    props = [Proposal("front_fast_bump", "x", -1, [], [], 1.0, "zebra", [z, z]),
             Proposal("brake_bias", "y", 1, [], [], 1.0, "balanco", [b])]
    assert kerb_intents(props) == [{"corner": 5, "phase": "zebra", "kind": "zebra_dianteira"}]


def test_apply_saves_the_kerb_intents_in_the_version_json(env):
    session, app, settings, setups = env
    from lmu_setup_coach.core.diagnosis import Problem
    from lmu_setup_coach.core.rules import build_proposal

    r = suggest_for_session(session, app, replace(settings, kerb_vert_max=99.0, kerb_vel_max=99.0))
    base = read_svm(r.base_path)
    z = Problem("zebra", 5, "zebra", "zebra_dianteira", "dados", 1.0, "zebra C5", 120.0)
    prop = build_proposal("brake_bias", 1, base, ["C5 zebra: x"], ["C5 zebra"], [z], "zebra", 1.0)
    path = apply(replace(r, proposals=[prop]), app, settings)
    intents = json.loads(path.with_suffix(".json").read_text("utf-8"))["intents"]
    assert {"corner": 5, "phase": "zebra", "kind": "zebra_dianteira"} in intents


# --- texto das sugestões: valor estimado e "posição" (em vez de "#n") ---------------


def _doc_with(display, index):
    class L:  # só o que setting_text lê
        pass

    class D:
        def get(self, s, k):
            l = L()
            l.index, l.display = index, display
            return l

    return D()


def test_estimate_extends_a_linear_display_scale():
    from lmu_setup_coach.core.setup_ranges import KnownRange
    from lmu_setup_coach.core.suggest import estimate_setting_text

    r = {("S", "K"): KnownRange(0, 9, 3, {0: "0.5 deg", 4: "4.5 deg", 6: "6.5 deg"})}
    assert estimate_setting_text(r, "S", "K", 2) == "≈2.5 deg"
    assert estimate_setting_text(r, "S", "K", 9) == "≈9.5 deg"
    arb = {("S", "K"): KnownRange(0, 29, 3, {10: "P10", 7: "P7", 8: "P8"})}
    assert estimate_setting_text(arb, "S", "K", 6) == "≈P6"


def test_estimate_refuses_what_it_cannot_prove():
    from lmu_setup_coach.core.setup_ranges import KnownRange
    from lmu_setup_coach.core.suggest import estimate_setting_text

    nonlinear = {("S", "K"): KnownRange(0, 9, 3, {0: "1.0 deg", 4: "4.5 deg", 6: "9.0 deg"})}
    assert estimate_setting_text(nonlinear, "S", "K", 2) is None
    assert estimate_setting_text({("S", "K"): KnownRange(0, 9, 1, {4: "4.5 deg"})}, "S", "K", 2) is None  # 1 ponto
    two = {("S", "K"): KnownRange(0, 9, 2, {4: "4.5 deg", 6: "6.5 deg"})}
    assert estimate_setting_text(two, "S", "K", 2) is None  # 2 pontos não provam a reta
    two_numbers = {("S", "K"): KnownRange(0, 9, 3, {0: "49.1:50.9", 1: "48.8:51.2", 2: "48.5:51.5"})}
    assert estimate_setting_text(two_numbers, "S", "K", 3) == "≈48.2:51.8"  # cada número na sua escala
    uneven = {("S", "K"): KnownRange(0, 9, 3, {1: "48.8:51.2", 2: "48.5:51.5", 3: "48.0:52.0"})}
    assert estimate_setting_text(uneven, "S", "K", 4) is None
    mixed = {("S", "K"): KnownRange(0, 9, 2, {1: "P1", 2: "2 deg"})}
    assert estimate_setting_text(mixed, "S", "K", 3) is None
    assert estimate_setting_text({}, "S", "K", 3) is None


def test_describe_change_never_shows_a_bare_hash(env):
    session, app, settings, _ = env
    from lmu_setup_coach.core.suggest import describe_change

    r = suggest_for_session(session, app, replace(settings, kerb_vert_max=99.0, kerb_vel_max=99.0))
    for p in [*r.proposals, *r.opportunities]:
        old, new = describe_change(r, p.changes[0])
        assert not new.startswith("#") and not old.startswith("#"), (p.label, old, new)
        assert new != old


def test_unknown_new_click_says_which_position_it_came_from():
    from types import SimpleNamespace as NS

    from lmu_setup_coach.core.suggest import describe_change

    r = NS(ranges={}, base_doc=_doc_with("4.5 deg", 4))
    old, new = describe_change(r, NS(section="S", key="K", old_index=4, new_index=2))
    assert (old, new) == ("4.5 deg", "posição 2 (era 4)")


def test_unstable_on_a_corner_without_kerb_data_is_warned(env):
    session, app, settings, _ = env
    r0 = suggest_for_session(session, app, settings)
    without = next(n for n in range(1, 60) if not any(k["corner"] == n for k in r0.kerb))
    set_feeling(session, 1, without, "zebra", "instavel")
    r = suggest_for_session(session, app, settings)
    assert any(f"C{without}" in w and "zebra" in w for w in r.warnings)


# --- calibração usa o setup base, não o último setup da sessão ---------------

from lmu_setup_coach.core.suggest import calibrate, calibration_laps  # noqa: E402
from tests.core.helpers import corner, lap as mk_lap  # noqa: E402


def _laps(*specs):
    return [mk_lap(n, [corner(1)], setup_id=sid, label=label) for n, sid, label in specs]


def test_calibration_uses_base_laps_even_when_v2_came_last():
    laps = _laps((1, "a", "GO Z06"), (2, "a", "GO Z06"), (3, "b", "GO Z06_V2"), (4, "b", "GO Z06_V2"))
    assert [l.lap for l in calibration_laps(laps)] == [1, 2]


def test_calibration_takes_the_last_base_setup_when_there_are_two():
    laps = _laps((1, "a", "Outro"), (2, "c", "GO Z06"), (3, "c", "GO Z06"), (4, "b", "GO Z06_V2"))
    assert [l.lap for l in calibration_laps(laps)] == [2, 3]


def test_calibration_refuses_a_session_with_only_derived_versions():
    laps = _laps((1, "b", "GO Z06_V2"), (2, "d", "GO Z06_V3"))
    with pytest.raises(ValueError, match="setup base"):
        calibration_laps(laps)


def test_calibration_with_unknown_setups_keeps_the_old_rule():
    laps = _laps((1, None, None), (2, None, None))
    assert [l.lap for l in calibration_laps(laps)] == [1, 2]


def test_calibrate_saves_the_base_setup_as_source(env):
    session, app, settings, _ = env
    meta = json.loads((session / "session.json").read_text("utf-8"))
    extra = dict(meta["laps"][1], lap=4, setup_id="v2", setup_label=f"{LABEL}_V2")
    shutil.copyfile(session / meta["laps"][1]["file"], session / "lap_099.csv")
    extra["file"] = "lap_099.csv"
    meta["laps"].append(extra)
    (session / "session.json").write_text(json.dumps(meta), "utf-8")
    zone = calibrate(session, app, settings)
    assert zone.source_setup == LABEL


def _add_v2_lap(session, setups):
    """Sessão com as voltas do base e depois uma volta da _V2 (arquivo _V2 existe)."""
    shutil.copyfile(setups / TRACK / f"{LABEL}.svm", setups / TRACK / f"{LABEL}_V2.svm")
    meta = json.loads((session / "session.json").read_text("utf-8"))
    extra = dict(meta["laps"][1], lap=4, file="lap_099.csv", setup_id="v2", setup_label=f"{LABEL}_V2")
    shutil.copyfile(session / meta["laps"][1]["file"], session / "lap_099.csv")
    meta["laps"].append(extra)
    (session / "session.json").write_text(json.dumps(meta), "utf-8")


def test_first_suggestion_after_v2_calibrates_from_the_base_laps(env):
    session, app, settings, setups = env
    _add_v2_lap(session, setups)
    r = suggest_for_session(session, app, settings)
    zone = NeutralZone.load(zone_path(app, "Chevrolet Corvette Z06 LMGT3.", TRACK))
    assert zone.source_setup == LABEL and zone.laps == 2
    assert any("zona neutra criada com 2 voltas de " + LABEL in w for w in r.warnings)
