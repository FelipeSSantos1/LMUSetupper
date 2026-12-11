import json
import shutil
import statistics
from dataclasses import replace
from pathlib import Path

import pytest

from lmu_setup_coach.core.compare import (
    compare_by_id, compare_versions, previous_version, version_metrics,
)
from lmu_setup_coach.core.neutral_zone import NeutralZone
from lmu_setup_coach.core.settings import CoachSettings
from lmu_setup_coach.core.versions import VersionInfo, list_versions
from tests.core.helpers import corner, lap, phase
from tests.core.test_versions import CAR, LABEL, TRACK, lap as lapdict, write_session

ZONE = NeutralZone("car", "track", 0.5, 0.3, "base", 4)
SET = CoachSettings()


def laps_for(times, balance=0.5, speeds=(100.0, 101.0, 99.0, 100.5), brakes=(-100.0, -101.0, -99.0, -100.5)):
    out = []
    for i, t in enumerate(times):
        c1 = corner(1, entrada=phase(balance=balance, min_speed=speeds[i % 4]), brake=brakes[i % 4])
        c2 = corner(2, meio=phase(balance=balance, min_speed=speeds[i % 4]), brake=brakes[i % 4])
        out.append(replace(lap(i + 1, [c1, c2]), lap_time=t))
    return out


def metrics(times, **kw):
    return version_metrics(laps_for(times, **kw))


def test_version_metrics_values():
    m = metrics([100.0, 101.0, 102.0, 103.0])
    assert m.laps == 4 and m.best_lap_s == 100.0
    assert m.lap_std_s == pytest.approx(statistics.stdev([100.0, 101.0, 102.0, 103.0]))
    assert m.corners[1].min_speed_std_kmh == pytest.approx(statistics.stdev([100.0, 101.0, 99.0, 100.5]))
    assert m.corners[1].balance_by_phase["entrada"] == pytest.approx(0.5)


def test_verdict_melhor():
    old = metrics([100.0, 102.0, 104.0, 98.0])
    new = metrics([100.0, 100.5, 100.2, 100.1], balance=0.2)
    c = compare_versions(old, new, [{"corner": 1, "phase": "entrada", "kind": "mais_rotacao"}], ZONE, [], [], SET)
    assert c.verdict == "melhor"
    assert c.intent_checks[0].ok is True and c.intent_checks[0].shift_deg == pytest.approx(-0.3)
    assert any("%" in r for r in c.reasons)


def test_verdict_inconclusivo_few_laps():
    c = compare_versions(metrics([100.0, 101.0, 102.0]), metrics([100.0, 100.1, 100.2, 100.3]), [], ZONE, [], [], SET)
    assert c.verdict == "inconclusivo"
    assert any("3" in r and "4" in r for r in c.reasons)


def test_verdict_pior_when_intent_goes_wrong():
    same = [100.0, 101.0, 102.0, 103.0]
    c = compare_versions(metrics(same), metrics(same, balance=1.5),
                         [{"corner": 1, "phase": "entrada", "kind": "mais_rotacao"}], ZONE, [], [], SET)
    assert c.verdict == "pior"
    assert c.intent_checks[0].ok is False


def test_verdict_inconclusivo_when_a_and_b_disagree():
    old = metrics([100.0, 102.0, 104.0, 98.0])
    new = metrics([100.0, 100.5, 100.2, 100.1], balance=1.5)
    c = compare_versions(old, new, [{"corner": 1, "phase": "entrada", "kind": "mais_rotacao"}], ZONE, [], [], SET)
    assert c.verdict == "inconclusivo"


def test_no_intents_still_compares():
    old = metrics([100.0, 102.0, 104.0, 98.0])
    new = metrics([100.0, 100.5, 100.2, 100.1])
    assert compare_versions(old, new, [], ZONE, [], [], SET).verdict == "melhor"


def test_conditions_warnings():
    m = metrics([100.0, 101.0, 102.0, 103.0])
    a = {"fuel_l": 40.0, "track_c": 30.0, "ambient_c": 22.0, "press_front_kpa": 170.0, "press_rear_kpa": 180.0}
    b = {**a, "fuel_l": 15.0}
    c = compare_versions(m, m, [], ZONE, [a, a], [b, b], SET)
    assert any("combustível" in w for w in c.warnings)
    assert not any("pista" in w or "pressão" in w for w in c.warnings)
    c = compare_versions(m, m, [], ZONE, [None, None], [b], SET)
    assert any("sem dados de condição" in w for w in c.warnings)
    assert c.verdict in ("melhor", "pior", "inconclusivo")


def test_corner_present_only_in_one_version_is_skipped():
    old = metrics([100.0, 101.0, 102.0, 103.0])
    new = metrics([100.0, 101.0, 102.0, 103.0])
    new.corners.pop(2)
    c = compare_versions(old, new, [{"corner": 2, "phase": "meio", "kind": "menos_rotacao"}], ZONE, [], [], SET)
    assert c.intent_checks[0].ok is None and c.intent_checks[0].shift_deg is None
    assert any("C2 meio" in r and "sem dados" in r for r in c.reasons)


def test_previous_version_skips_gap_and_picks_most_laps():
    def v(n, sid, laps=4):
        return VersionInfo(f"{LABEL}_V{n}" if n > 1 else LABEL, LABEL, n, sid, True, False, [None] * laps)

    vs = [v(1, "a"), v(3, "c"), v(4, "d")]
    assert previous_version(vs, vs[2]).setup_id == "c"
    assert previous_version(vs, vs[0]) is None
    dup = [v(2, "x", 2), v(2, "y", 6), v(3, "z")]
    assert previous_version(dup, dup[2]).setup_id == "y"


# --- orquestração com sessões gravadas --------------------------------------


def _session_with(root: Path, name: str, setup_id: str, label: str, times, base: Path):
    d = write_session(root, name, [
        lapdict(i + 1, setup_id, label, time=t) for i, t in enumerate(times)
    ])
    meta = json.loads((d / "session.json").read_text("utf-8"))
    for i in range(len(times)):
        shutil.copyfile(base, d / f"lap_{i + 1:03d}.csv")
    return d


def test_compare_by_id_end_to_end(tmp_path):
    import gzip

    csv = tmp_path / "lap.csv"
    with gzip.open(Path(__file__).parent.parent / "fixtures" / "wg_lap.csv.gz", "rb") as s, open(csv, "wb") as t:
        shutil.copyfileobj(s, t)
    rec, app, setups = tmp_path / "rec", tmp_path / "app", tmp_path / "setups"
    (setups / TRACK).mkdir(parents=True)
    _session_with(rec, "20261211_100000_a", "s1", LABEL, [107.0, 108.0, 109.0, 110.0], csv)
    _session_with(rec, "20261212_100000_b", "s2", f"{LABEL}_V2", [107.5, 107.6, 107.7, 107.6], csv)
    (setups / TRACK / f"{LABEL}_V2.json").write_text(json.dumps({"intents": []}), "utf-8")
    c = compare_by_id(rec, app, setups, CAR, TRACK, "s1", "s2", SET)
    assert (c.old_label, c.new_label) == (LABEL, f"{LABEL}_V2")
    assert c.verdict == "melhor"
    assert c.old.laps == 4 and c.new.laps == 4
    with pytest.raises(ValueError, match="mesma"):
        compare_by_id(rec, app, setups, CAR, TRACK, "s1", "s1", SET)
    with pytest.raises(ValueError, match="sem nome"):
        write_session(rec, "20261213_100000_c", [lapdict(1, "u", None)])
        compare_by_id(rec, app, setups, CAR, TRACK, "s1", "u", SET)
