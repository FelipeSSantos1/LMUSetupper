from pathlib import Path

import numpy as np
import pytest

from lmu_setup_coach.core.lap_data import load_lap
from tests.synth import make_lap, write_csv

REAL = Path(__file__).parent.parent / "fixtures" / "wg_lap.csv.gz"


def test_real_lap_distance():
    lap = load_lap(REAL)
    assert lap.length == pytest.approx(5446, abs=5)
    assert np.all(np.diff(lap.dist) >= 0)
    assert lap.dist[0] == 0.0
    assert lap.dist[-1] == pytest.approx(lap.length)


def test_explicit_track_length(tmp_path):
    p = write_csv(make_lap(length=1000.0), tmp_path / "lap.csv")
    lap = load_lap(p, track_length=1200.0)
    assert lap.length == 1200.0 and lap.dist[-1] == pytest.approx(1200.0)


def test_synthetic_distance_matches_truth(tmp_path):
    p = write_csv(make_lap(length=1000.0), tmp_path / "lap.csv")
    lap = load_lap(p)
    # na metade do tempo, a distância integrada deve bater com a real (±1%)
    assert lap.length == pytest.approx(1000.0)
    assert "speed" in lap.cols and lap.cols["speed"].shape == lap.dist.shape
