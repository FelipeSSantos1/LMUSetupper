import gzip
import json
import shutil
from pathlib import Path

import pytest

from lmu_setup_coach.core.neutral_zone import NeutralZone, compute_zone, zone_path
from lmu_setup_coach.core.session_analysis import analyze_session
from lmu_setup_coach.core.settings import CoachSettings
from tests.core.helpers import corner, lap, phase

S = CoachSettings()


def _laps(values):
    return [lap(i, [corner(1, phase(a), phase(b)), corner(2, phase(c), phase(d))]) for i, (a, b, c, d) in enumerate(values, 1)]


def test_zone_from_synthetic():
    laps = _laps([(0.2, 0.4, 0.6, 0.8), (0.2, 0.4, 0.6, 0.8)])
    z = compute_zone(laps, "Carro", "Pista", S)
    assert z.center_deg == pytest.approx(0.5)
    # 8 valores de saída "padrão" (0.5) + 8 dados -> o desvio padrão usa todos os não-None
    assert z.halfwidth_deg >= S.neutral_min_halfwidth_deg
    assert z.laps == 2 and z.source_setup == "Base"


def test_side():
    z = NeutralZone("c", "t", 0.5, 0.3, None, 2)
    assert z.side(0.9) == "understeer"
    assert z.side(0.1) == "oversteer"
    assert z.side(0.7) == "neutro"


def test_needs_two_laps():
    with pytest.raises(ValueError):
        compute_zone(_laps([(0.2, 0.4, 0.6, 0.8)]), "c", "t", S)


def test_roundtrip(tmp_path):
    z = NeutralZone("Chevrolet Corvette Z06 LMGT3.", "Watkins Glen International", 0.5, 0.3, "Base", 4)
    p = zone_path(tmp_path, z.car, z.track)
    assert p.parent == tmp_path / "neutral"
    z.save(p)
    assert NeutralZone.load(p) == z


def test_real_lap_zone(tmp_path):
    real = Path(__file__).parent.parent / "fixtures" / "wg_lap.csv.gz"
    s = tmp_path / "s"
    s.mkdir()
    with gzip.open(real, "rb") as src, open(s / "lap_001.csv", "wb") as dst:
        shutil.copyfileobj(src, dst)
    shutil.copyfile(s / "lap_001.csv", s / "lap_002.csv")
    laps = [{"lap": i, "file": f"lap_00{i}.csv", "complete": True, "invalid": False, "lap_time": 108.0,
             "setup_id": "abc", "setup_label": "FSS"} for i in (1, 2)]
    (s / "session.json").write_text(json.dumps({"track_name": "Watkins Glen International", "laps": laps}), "utf-8")
    _, analyzed, _ = analyze_session(s, tmp_path / "app")
    assert analyzed[0].setup_id == "abc"
    z = compute_zone(analyzed, "c", "t", S)
    assert 0.2 <= z.center_deg <= 1.0


def test_describe_uses_two_decimals():
    assert NeutralZone("c", "t", 0.43, 0.41, None, 2).describe() == "+0.02°..+0.84°"
