import json

from lmu_setup_coach.core.feelings import intent_of, load_feelings, set_feeling


def test_missing_file_is_empty(tmp_path):
    assert load_feelings(tmp_path) == {}


def test_set_and_clear(tmp_path):
    set_feeling(tmp_path, 3, 5, "entrada", "understeer")
    set_feeling(tmp_path, 3, 7, "saida", "oversteer")
    set_feeling(tmp_path, 3, 5, "entrada", None)
    assert load_feelings(tmp_path) == {3: {7: {"saida": "oversteer"}}}
    raw = json.loads((tmp_path / "feelings.json").read_text("utf-8"))
    assert raw == {"3": {"7": {"saida": "oversteer"}}}
    assert not list(tmp_path.glob("*.tmp"))


def test_intent_of():
    assert intent_of("understeer") == "mais_rotacao"
    assert intent_of("oversteer") == "menos_rotacao"


def test_neutro_is_a_real_mark_and_has_no_intent(tmp_path):
    from lmu_setup_coach.core.feelings import FEELINGS, intent_of, load_feelings, set_feeling

    assert "neutro" in FEELINGS
    set_feeling(tmp_path, 1, 7, "entrada", "neutro")
    assert load_feelings(tmp_path) == {1: {7: {"entrada": "neutro"}}}
    assert intent_of("neutro") is None
    set_feeling(tmp_path, 1, 7, "entrada", None)
    assert load_feelings(tmp_path) == {}
