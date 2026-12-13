from lmu_setup_coach.window_state import (
    Geometry,
    Screen,
    WindowState,
    WindowTracker,
    initial_geometry,
    load_window_state,
    save_window_state,
)

WIDE = Screen(0, 0, 2560, 1440)


def test_first_run_opens_maximized_with_85_percent_to_restore():
    assert initial_geometry(None, [WIDE]) == Geometry(192, 108, 2176, 1224, True)


def test_maximized_comes_back_on_the_same_monitor():
    second = Screen(2560, 0, 1920, 1080)
    g = initial_geometry(WindowState(True, 2552, -8, 1936, 1096), [WIDE, second])
    assert g == Geometry(2704, 81, 1632, 918, True)


def test_normal_window_keeps_its_place():
    assert initial_geometry(WindowState(False, 100, 100, 1400, 900), [WIDE]) == Geometry(100, 100, 1400, 900, False)


def test_window_from_a_missing_monitor_opens_on_the_primary():
    assert initial_geometry(WindowState(False, 5000, 100, 1400, 900), [WIDE]) == Geometry(192, 108, 2176, 1224, False)


def test_too_big_window_is_clamped_to_the_screen():
    assert initial_geometry(WindowState(False, -10, -10, 3000, 2000), [WIDE]) == Geometry(0, 0, 2560, 1440, False)


def test_primary_is_the_screen_at_origin():
    left = Screen(-1920, 0, 1920, 1080)
    assert initial_geometry(None, [left, WIDE]) == Geometry(192, 108, 2176, 1224, True)


def test_tracker_ignores_minimized_position():
    t = WindowTracker(Geometry(192, 108, 2176, 1224, True))
    t.on_restored(); t.on_moved(10, 20); t.on_resized(1000, 700)
    assert t.state() == WindowState(False, 10, 20, 1000, 700)
    t.on_moved(-32000, -32000)
    assert t.state().x == 10
    t.on_maximized()
    assert t.state().maximized is True


def test_state_file_roundtrip_and_corruption(tmp_path):
    save_window_state(tmp_path, WindowState(False, 1, 2, 1000, 700))
    assert load_window_state(tmp_path) == WindowState(False, 1, 2, 1000, 700)
    (tmp_path / "window.json").write_text("{x", "utf-8")
    assert load_window_state(tmp_path) is None


def test_tracker_keeps_real_size_while_minimized():
    t = WindowTracker(Geometry(192, 108, 2176, 1224, True))
    t.on_restored(); t.on_moved(10, 20); t.on_resized(1000, 700)
    t.on_minimized(); t.on_resized(160, 28); t.on_moved(5, 5)
    assert t.state() == WindowState(False, 10, 20, 1000, 700)
    t.on_restored(); t.on_resized(1000, 700)
    assert t.state() == WindowState(False, 10, 20, 1000, 700)
    t.on_minimized(); t.on_maximized(); t.on_resized(2560, 1440)
    assert t.state().width == 2560


import json

import pytest


@pytest.mark.parametrize("text", [
    '{"maximized": false, "x": Infinity, "y": 1, "width": 1000, "height": 700}',
    '{"maximized": "false", "x": 1, "y": 1, "width": 1000, "height": 700}',
    '{"maximized": false, "x": "12", "y": 1, "width": 1000, "height": 700}',
    '{"maximized": false, "x": 1.5, "y": 1, "width": 1000, "height": 700}',
    '{"maximized": false, "x": true, "y": 1, "width": 1000, "height": 700}',
    '[1, 2]',
])
def test_invalid_state_file_is_ignored(tmp_path, text):
    (tmp_path / "window.json").write_text(text, "utf-8")
    assert load_window_state(tmp_path) is None
