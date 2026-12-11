from pathlib import Path

import pytest

from lmu_setup_coach.core.svm import is_adjustable, read_svm, render_with_changes

FIX = Path(__file__).parent.parent / "fixtures" / "sample.svm"


def test_vehicle_class():
    assert read_svm(FIX).vehicle_class == "Corvette_Z06_LMGT3R GT3 WEC2026"


def test_get_setting():
    s = read_svm(FIX).get("SUSPENSION", "FrontAntiSway")
    assert (s.index, s.display) == (13, "P13")
    assert read_svm(FIX).get("REARLEFT", "RideHeight").display == "8.0 cm"


def test_get_missing_returns_none():
    assert read_svm(FIX).get("SUSPENSION", "Nope") is None


def test_roundtrip_is_byte_identical():
    raw = FIX.read_bytes()
    assert render_with_changes(read_svm(FIX), {}).encode("utf-8") == raw


def test_change_only_touches_target_line():
    doc = read_svm(FIX)
    out = render_with_changes(doc, {("SUSPENSION", "FrontAntiSway"): 12})
    a, b = doc.lines, out.splitlines(keepends=True)
    diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    assert len(a) == len(b) and len(diff) == 1
    assert b[diff[0]] == "FrontAntiSwaySetting=12\r\n"


def test_same_key_in_different_sections_is_distinct():
    doc = read_svm(FIX)
    out = render_with_changes(doc, {("REARLEFT", "Camber"): 20})
    new = read_svm_text(out)
    assert new.get("REARLEFT", "Camber").index == 20
    assert new.get("REARRIGHT", "Camber").index == 22
    assert new.get("FRONTLEFT", "Camber").index == 27


def read_svm_text(text):
    from lmu_setup_coach.core.svm import parse_svm
    return parse_svm(text)


def test_mixed_line_endings_preserved():
    text = '[SUSPENSION]\r\nFrontAntiSwaySetting=13//P13\nRearAntiSwaySetting=2//P2\r\n'
    out = render_with_changes(read_svm_text(text), {("SUSPENSION", "RearAntiSway"): 3})
    assert out == '[SUSPENSION]\r\nFrontAntiSwaySetting=13//P13\nRearAntiSwaySetting=3\r\n'


def test_unicode_separators_do_not_split_lines():
    text = '[GENERAL]\r\nNotes="a b\x85c\x1cd"\r\nSymmetric=0\r\n'
    doc = read_svm_text(text)
    assert len(doc.lines) == 3
    assert render_with_changes(doc, {}) == text


def test_adjustable():
    d = read_svm(FIX)
    assert not is_adjustable(d.get("SUSPENSION", "FrontWheelTrack"))  # Non-adjustable
    assert not is_adjustable(d.get("DRIVELINE", "Gear1"))  # Fixed
    assert not is_adjustable(d.get("SUSPENSION", "Front3rdPacker"))  # N/A
    assert is_adjustable(d.get("FRONTLEFT", "TenderSpring")) is True  # Detached
    assert is_adjustable(d.get("SUSPENSION", "FrontAntiSway"))


def test_unknown_key_raises():
    with pytest.raises(KeyError):
        render_with_changes(read_svm(FIX), {("SUSPENSION", "Nope"): 1})


def test_render_with_display():
    from lmu_setup_coach.core.svm import parse_svm, render_with_changes

    doc = parse_svm("[SUSPENSION]\r\nFrontAntiSwaySetting=10//P10\r\nRearAntiSwaySetting=3//P3\r\n")
    out = render_with_changes(
        doc,
        {("SUSPENSION", "FrontAntiSway"): 9, ("SUSPENSION", "RearAntiSway"): 4},
        {("SUSPENSION", "FrontAntiSway"): "P9"},
    )
    assert "FrontAntiSwaySetting=9//P9\r\n" in out
    assert "RearAntiSwaySetting=4\r\n" in out
