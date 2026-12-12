import json

from lmu_setup_coach.core.chat_prompt import CHAT_SYSTEM_PROMPT, build_chat_prompt, chat_context
from lmu_setup_coach.core.feelings import set_feeling
from tests.core.test_suggest import LABEL, TRACK, env  # noqa: F401  (fixture)


def test_chat_context_full_has_catalog_and_laps(env):  # noqa: F811
    session, app, settings, _ = env
    set_feeling(session, 1, 7, "meio", "oversteer")
    ctx, result = chat_context(session, app, settings, open_lap=2)
    assert result is not None and ctx["catalog"]
    assert [l["lap"] for l in ctx["session_laps"]][:2] == [1, 2] and ctx["open_lap"] == 2
    assert ctx["feelings_by_lap"] == {"1": {"C7": {"meio": "oversteer"}}}
    assert {l["setup"] for l in ctx["session_laps"] if l["setup"]} <= {"setup A", "setup B"}


def test_chat_context_without_setup_file_is_reduced(env):  # noqa: F811
    session, app, settings, setups = env
    (setups / TRACK / f"{LABEL}.svm").unlink()
    ctx, result = chat_context(session, app, settings, open_lap=None)
    assert result is None and ctx["catalog"] == []
    assert ctx["corners"] and ctx["session_laps"] and "setup_note" in ctx
    assert ctx["open_lap"] is None


def test_context_never_leaks_paths_or_user_names(env):  # noqa: F811
    session, app, settings, setups = env
    set_feeling(session, 1, 7, "meio", "oversteer")
    for with_file in (True, False):
        if not with_file:
            (setups / TRACK / f"{LABEL}.svm").unlink()
        ctx, _ = chat_context(session, app, settings, open_lap=1)
        text = build_chat_prompt(ctx, [{"role": "user", "text": "oi"}], "pergunta") + CHAT_SYSTEM_PROMPT
        for forbidden in (str(session.parent), str(setups), str(app), "Users", ".svm", "AppData", "\\", LABEL, "C:/"):
            assert forbidden not in text, (with_file, forbidden)


def test_prompt_mentions_the_actions_block_and_forbids_inventing_ids():
    assert "```acoes" in CHAT_SYSTEM_PROMPT and "catalog" in CHAT_SYSTEM_PROMPT
    assert "português" in CHAT_SYSTEM_PROMPT and "não sei" in CHAT_SYSTEM_PROMPT.lower()
    for kind in ("feeling", "change"):
        assert kind in CHAT_SYSTEM_PROMPT


def test_build_chat_prompt_keeps_history_order_and_question():
    hist = [{"role": "user", "text": "a"}, {"role": "assistant", "text": "b"}]
    obj = json.loads(build_chat_prompt({"car": "x"}, hist, "e agora?"))
    assert obj["context"] == {"car": "x"} and obj["history"] == hist and obj["question"] == "e agora?"
