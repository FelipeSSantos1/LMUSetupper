import shutil
from pathlib import Path

from lmu_setup_coach.core.known_ranges import known_ranges, save_rest_ranges
from lmu_setup_coach.core.setup_keymap import GarageSetting
from lmu_setup_coach.core.svm import read_svm

FIXT = Path(__file__).parent.parent / "fixtures"
CLASS = read_svm(FIXT / "wg_loaded.svm").vehicle_class
ARB = ("SUSPENSION", "FrontAntiSway")


def test_rest_cache_merges_displays(tmp_path):
    save_rest_ranges(tmp_path, CLASS, {ARB: GarageSetting(10, "P10", 0, 28, True)})
    save_rest_ranges(tmp_path, CLASS, {ARB: GarageSetting(12, "P12", 0, 28, True)})
    r = known_ranges(tmp_path, tmp_path / "nada", CLASS)
    assert r[ARB].displays == {10: "P10", 12: "P12"}
    assert (r[ARB].min_index, r[ARB].max_index) == (0, 28)


def test_known_ranges_prefers_rest(tmp_path):
    setups = tmp_path / "setups" / "Pista"
    setups.mkdir(parents=True)
    shutil.copyfile(FIXT / "wg_loaded.svm", setups / "a.svm")  # FrontAntiSway P10
    app = tmp_path / "app"
    save_rest_ranges(app, CLASS, {ARB: GarageSetting(12, "P12", 0, 28, True)})
    r = known_ranges(app, tmp_path / "setups", CLASS)
    assert (r[ARB].min_index, r[ARB].max_index) == (0, 28)
    assert r[ARB].displays[10] == "P10" and r[ARB].displays[12] == "P12"
    # parâmetro só visto no .svm: faixa local
    assert ("SUSPENSION", "RearAntiSway") in r


def test_other_car_cache_not_used(tmp_path):
    save_rest_ranges(tmp_path, "Outro Carro", {ARB: GarageSetting(1, "P1", 0, 5, True)})
    assert known_ranges(tmp_path, tmp_path / "nada", CLASS) == {}
