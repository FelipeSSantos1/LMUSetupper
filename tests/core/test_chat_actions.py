import json

import pytest

from lmu_setup_coach.core.chat_actions import MAX_ACTIONS, check_change, check_feeling, split_reply
from lmu_setup_coach.core.feelings import set_feeling
from lmu_setup_coach.core.suggest import suggest_for_session
from tests.core.test_suggest import env  # noqa: F401  (fixture)


def _block(actions, fence="acoes"):
    return f"```{fence}\n{json.dumps({'actions': actions}, ensure_ascii=False)}\n```"


def test_no_block_is_plain_text():
    assert split_reply("A C5 entra rápido demais.") == ("A C5 entra rápido demais.", None, None)


def test_block_is_split_from_the_answer():
    acts = [{"kind": "feeling", "corner": 7, "phase": "meio", "feeling": "oversteer"},
            {"kind": "change", "param": "front_arb", "delta": 1, "reason": "x"}]
    text = f"Vale tentar isto.\n{_block(acts)}\nMe diga como ficou."
    answer, raw, note = split_reply(text)
    assert raw == acts and note is None
    assert "Vale tentar isto." in answer and "Me diga como ficou." in answer and "acoes" not in answer
    assert split_reply(f"ok\n{_block(acts, 'json')}")[1] == acts  # cerca json também vale


@pytest.mark.parametrize("text", [
    "oi\n```acoes\n{nao é json\n```",
    "oi\n```acoes\n{\"actions\": [{\"kind\": \"feeling\"",
    "oi\n```acoes\n{\"actions\": {\"kind\": \"feeling\"}}\n```",
    "oi\n```acoes\n{\"outra\": 1}\n```",
    "oi\n```acoes\n[1, 2]\n```",
])
def test_broken_json_block_keeps_text_and_notes(text):
    answer, raw, note = split_reply(text)
    assert raw is None and note == "não consegui ler as ações" and answer.startswith("oi")
    assert "```" not in answer or "{nao" not in answer


def test_more_than_six_actions_are_capped():
    acts = [{"kind": "feeling", "corner": i, "phase": "meio", "feeling": "oversteer"} for i in range(1, 10)]
    _, raw, note = split_reply(_block(acts))
    assert len(raw) == MAX_ACTIONS == 6 and "3" in note


def test_feeling_defaults_to_open_lap_then_last_valid():
    base = dict(corners={1, 7}, valid_laps={2, 5, 9})
    raw = {"kind": "feeling", "corner": 7, "phase": "meio", "feeling": "oversteer"}
    assert check_feeling(raw, open_lap=5, **base) == {"lap": 5, "corner": 7, "phase": "meio", "feeling": "oversteer"}
    assert check_feeling(raw, open_lap=None, **base)["lap"] == 9
    assert check_feeling(raw, open_lap=4, **base)["lap"] == 9  # volta aberta não é válida
    assert check_feeling({**raw, "lap": 2}, open_lap=5, **base)["lap"] == 2
    assert check_feeling({**raw, "corner": 1, "phase": "zebra", "feeling": "instavel"}, open_lap=2, **base)["phase"] == "zebra"


@pytest.mark.parametrize("bad", [
    {"corner": 99, "phase": "meio", "feeling": "oversteer"},
    {"corner": 7, "phase": "meio", "feeling": "instavel"},
    {"corner": 7, "phase": "zebra", "feeling": "understeer"},
    {"corner": 7, "phase": "saida2", "feeling": "oversteer"},
    {"corner": 7, "phase": "meio", "feeling": 3},
    {"corner": "7", "phase": "meio", "feeling": "oversteer"},
    {"corner": True, "phase": "meio", "feeling": "oversteer"},
    {"corner": 7, "phase": "meio", "feeling": "oversteer", "lap": 77},
])
def test_feeling_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        check_feeling({"kind": "feeling", **bad}, corners={1, 7}, valid_laps={2, 5}, open_lap=5)


def test_feeling_without_any_valid_lap_is_refused():
    with pytest.raises(ValueError):
        check_feeling({"corner": 7, "phase": "meio", "feeling": "oversteer"}, corners={7}, valid_laps=set(), open_lap=None)


def test_change_valid_uses_the_same_rules(env):  # noqa: F811
    session, app, settings, _ = env
    set_feeling(session, 1, 1, "entrada", "understeer")
    result = suggest_for_session(session, app, settings)
    ok = check_change({"param": "front_arb", "delta": -1, "reason": "teste", "corners": ["C3 meio"]}, result, settings)
    assert ok.param == "front_arb" and all(c.origin == "chat" for c in ok.changes)
    for bad in (
        {"param": "front_arb", "delta": 0, "reason": "x"},
        {"param": "inventado", "delta": 1, "reason": "x"},
        {"param": "front_arb", "delta": 1},
        {"param": "front_ride", "delta": -1, "reason": "x"},
        {"param": "brake_bias", "delta": -1, "reason": "x", "corners": ["C1 entrada"]},  # contra o understeer sentido
    ):
        with pytest.raises(ValueError):
            check_change(bad, result, settings)
