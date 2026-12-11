import json

from lmu_setup_coach.core.settings import CoachSettings, load_settings


def test_defaults_when_missing(tmp_path):
    s = load_settings(tmp_path)
    assert s == CoachSettings()
    assert s.max_changes == 3 and s.floor_min_mm == 15.0


def test_defaults_and_partial_file(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"floor_min_mm": 12, "desconhecida": 1}), "utf-8")
    s = load_settings(tmp_path)
    assert s.floor_min_mm == 12
    assert s.wheelspin_max == CoachSettings().wheelspin_max


def test_bad_value_is_clear_error(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"floor_min_mm": "abc"}), "utf-8")
    import pytest

    with pytest.raises(ValueError, match="floor_min_mm"):
        load_settings(tmp_path)


def test_ai_defaults():
    s = CoachSettings()
    assert s.ai_provider == "claude_cli" and s.ai_model == "" and s.ai_timeout_s == 120


def test_ai_provider_unknown_value_is_rejected_on_load(tmp_path):
    import pytest

    (tmp_path / "settings.json").write_text(json.dumps({"ai_provider": "x"}), "utf-8")
    with pytest.raises(ValueError, match="ai_provider"):
        load_settings(tmp_path)
