import pytest

from lmu_setup_coach.core import chat
from lmu_setup_coach.core.chat import ChatAction, ChatMessage


def msg(role="user", text="oi", actions=None, i=0):
    return ChatMessage(f"m{i}", role, text, f"2026-12-12T10:00:{i:02d}", actions or [])


def action(i="a1", kind="feeling", status="pendente"):
    return ChatAction(i, kind, {"corner": 7, "phase": "meio", "feeling": "oversteer", "lap": 3}, status)


def test_missing_chat_is_empty(tmp_path):
    assert chat.load_chat(tmp_path) == []


def test_append_and_reload_keeps_actions(tmp_path):
    chat.append_message(tmp_path, msg("user", "pergunta", i=1))
    chat.append_message(tmp_path, msg("assistant", "resposta", [action("a1"), action("a2", "change")], i=2))
    got = chat.load_chat(tmp_path)
    assert [m.role for m in got] == ["user", "assistant"]
    assert got[1].actions == [action("a1"), action("a2", "change")]


def test_update_action_changes_only_that_action(tmp_path):
    chat.append_message(tmp_path, msg("assistant", "r", [action("a1"), action("a2")], i=1))
    out = chat.update_action(tmp_path, "m1", "a2", "confirmada")
    assert out.status == "confirmada"
    a1, a2 = chat.load_chat(tmp_path)[0].actions
    assert (a1.status, a2.status) == ("pendente", "confirmada")
    chat.update_action(tmp_path, "m1", "a1", "recusada", "motivo")
    assert chat.load_chat(tmp_path)[0].actions[0].error == "motivo"


def test_update_unknown_action_raises_lookup(tmp_path):
    chat.append_message(tmp_path, msg("assistant", "r", [action("a1")], i=1))
    with pytest.raises(LookupError):
        chat.update_action(tmp_path, "m1", "zz", "confirmada")
    with pytest.raises(LookupError):
        chat.update_action(tmp_path, "nada", "a1", "confirmada")


def test_drop_last_error_only_removes_an_error_message(tmp_path):
    chat.append_message(tmp_path, msg("user", "p", i=1))
    assert chat.drop_last_error(tmp_path) is False
    chat.append_message(tmp_path, msg("error", "falhou", i=2))
    assert chat.drop_last_error(tmp_path) is True
    assert [m.role for m in chat.load_chat(tmp_path)] == ["user"]


def test_archive_moves_the_conversation_and_clears_the_current(tmp_path):
    chat.append_message(tmp_path, msg("user", "p", i=1))
    chat.append_message(tmp_path, msg("assistant", "r", i=2))
    archive_id = chat.archive_current(tmp_path)
    assert archive_id and archive_id.startswith("chat_")
    assert chat.load_chat(tmp_path) == []
    (item,) = chat.list_archive(tmp_path)
    assert item["id"] == archive_id and item["count"] == 2
    assert [m.text for m in chat.read_archive(tmp_path, archive_id)] == ["p", "r"]


def test_archive_of_empty_chat_returns_none(tmp_path):
    assert chat.archive_current(tmp_path) is None
    assert chat.list_archive(tmp_path) == []


def test_two_archives_in_the_same_second_get_distinct_ids(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "_stamp", lambda: "20261212_101500")
    ids = []
    for i in (1, 2, 3):
        chat.append_message(tmp_path, msg("user", f"p{i}", i=i))
        ids.append(chat.archive_current(tmp_path))
    assert len(set(ids)) == 3 and ids[1].endswith("_2") and ids[2].endswith("_3")
    assert len(chat.list_archive(tmp_path)) == 3


def test_archive_ids_are_validated(tmp_path):
    (tmp_path / "session.json").write_text("{}", "utf-8")
    chat.append_message(tmp_path, msg("user", "p", i=1))
    chat.archive_current(tmp_path)
    for bad in ("../x", "chat_1", "chat_20260101_000000/../../session", "chat_20260101_000000", "", "..", "C:/x"):
        with pytest.raises(LookupError):
            chat.read_archive(tmp_path, bad)
        with pytest.raises(LookupError):
            chat.delete_archive(tmp_path, bad)
    assert (tmp_path / "session.json").exists() and len(chat.list_archive(tmp_path)) == 1


def test_delete_archive_removes_only_that_file(tmp_path, monkeypatch):
    monkeypatch.setattr(chat, "_stamp", lambda: "20261212_101500")
    chat.append_message(tmp_path, msg("user", "a", i=1))
    first = chat.archive_current(tmp_path)
    chat.append_message(tmp_path, msg("user", "b", i=2))
    second = chat.archive_current(tmp_path)
    chat.delete_archive(tmp_path, first)
    assert [i["id"] for i in chat.list_archive(tmp_path)] == [second]


def test_history_keeps_last_20_and_skips_errors():
    messages = [msg("user" if i % 2 == 0 else "assistant", f"t{i}", i=i % 60) for i in range(30)]
    messages.insert(10, msg("error", "falhou"))
    hist = chat.history_for_prompt(messages)
    assert len(hist) == 20 and hist[-1] == {"role": "assistant", "text": "t29"}
    assert all(h["role"] in ("user", "assistant") for h in hist)
    assert chat.history_for_prompt([]) == []
