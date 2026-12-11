from pathlib import Path

from lmu_setup_coach.core.setup_ranges import KnownRange, scan_ranges

CORVETTE = "Corvette_Z06_LMGT3R GT3 WEC2026"


def _svm(car: str, arb: int) -> str:
    return (
        f'VehicleClassSetting="{car}"\r\n'
        "[SUSPENSION]\r\n"
        "FrontWheelTrackSetting=0//Non-adjustable\r\n"
        f"FrontAntiSwaySetting={arb}//P{arb}\r\n"
    )


def _make_tree(root: Path) -> None:
    (root / "Bahrain").mkdir()
    (root / "Monza").mkdir()
    (root / "Bahrain" / "a.svm").write_text(_svm(CORVETTE, 10), "utf-8")
    (root / "Monza" / "b.svm").write_text(_svm(CORVETTE, 13), "utf-8")
    (root / "Monza" / "other.svm").write_text(_svm("Porsche_992", 20), "utf-8")
    (root / "Monza" / "broken.svm").write_bytes(b"\xff\xfe\x00garbage\x81")


def test_range_from_matching_car(tmp_path):
    _make_tree(tmp_path)
    r = scan_ranges(tmp_path, CORVETTE)
    assert r[("SUSPENSION", "FrontAntiSway")] == KnownRange(10, 13, 2, {10: "P10", 13: "P13"})


def test_non_adjustable_excluded(tmp_path):
    _make_tree(tmp_path)
    assert ("SUSPENSION", "FrontWheelTrack") not in scan_ranges(tmp_path, CORVETTE)


def test_other_car_only_sees_itself(tmp_path):
    _make_tree(tmp_path)
    r = scan_ranges(tmp_path, "Porsche_992")
    assert r[("SUSPENSION", "FrontAntiSway")] == KnownRange(20, 20, 1, {20: "P20"})


def test_unknown_car_is_empty(tmp_path):
    _make_tree(tmp_path)
    assert scan_ranges(tmp_path, "Nope") == {}
