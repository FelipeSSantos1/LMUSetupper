import json
from pathlib import Path

from lmu_setup_coach.core.setup_keymap import INDEX_MISMATCH_KEYS, garage_to_svm, svm_key_for
from lmu_setup_coach.core.svm import read_svm

FIXT = Path(__file__).parent.parent / "fixtures"
GARAGE = FIXT / "garage_wg.json"
SVM = FIXT / "wg_loaded.svm"


def test_every_svm_setting_is_mapped_with_same_value():
    g = json.loads(GARAGE.read_text("utf-8"))
    doc = read_svm(SVM)
    mapped = garage_to_svm(g)
    for s in doc.settings():
        assert (s.section, s.key) in mapped, f"{s.section}.{s.key}"
        if s.key in INDEX_MISMATCH_KEYS:
            continue
        assert mapped[(s.section, s.key)].index == s.index, f"{s.section}.{s.key}"


def test_examples():
    assert svm_key_for("VM_FRONT_ANTISWAY") == ("SUSPENSION", "FrontAntiSway")
    assert svm_key_for("WM_CAMBER-W_RL") == ("REARLEFT", "Camber")
    assert svm_key_for("WM_SRUBBER-W_FL") == ("FRONTLEFT", "SpringRubber")
    assert svm_key_for("VM_REAR_WING") == ("REARWING", "RW")
    assert svm_key_for("VM_BRAKE_BALANCE") == ("CONTROLS", "RearBrake")
    assert svm_key_for("VM_GEAR_7") is None
    assert svm_key_for("gearGraph") is None


def test_range_from_rest():
    arb = garage_to_svm(json.loads(GARAGE.read_text("utf-8")))[("SUSPENSION", "FrontAntiSway")]
    assert (arb.index, arb.display, arb.min_index, arb.max_index) == (10, "P10", 0, 28)
