import json
import os
import subprocess
from types import SimpleNamespace

import pytest

from lmu_setup_coach.core.llm.base import ProviderError
from lmu_setup_coach.core.llm.claude_cli import ClaudeCliProvider


def _ok(text='{"changes": []}'):
    return json.dumps({"type": "result", "is_error": False, "result": text})


class Runner:
    def __init__(self, stdout=None, returncode=0, stderr="", exc=None):
        self.stdout, self.returncode, self.stderr, self.exc = stdout if stdout is not None else _ok(), returncode, stderr, exc
        self.calls = []

    def __call__(self, args, **kw):
        cwd = kw.get("cwd")
        self.calls.append({"args": list(args), "kw": kw, "cwd_entries": os.listdir(cwd) if cwd else None,
                           "cwd_existed": bool(cwd) and os.path.isdir(cwd)})
        if self.exc:
            raise self.exc
        return SimpleNamespace(stdout=self.stdout, stderr=self.stderr, returncode=self.returncode)


def make(runner, **kw):
    return ClaudeCliProvider(kw.pop("model", ""), kw.pop("timeout_s", 30), executable="claude-falso", runner=runner, **kw)


def test_command_is_locked_down():
    r = Runner()
    make(r).complete("SISTEMA", "PEDIDO")
    args = r.calls[0]["args"]
    assert args[0] == "claude-falso" and "-p" in args
    assert args[args.index("--tools") + 1] == ""
    assert args[args.index("--setting-sources") + 1] == ""
    assert args[args.index("--output-format") + 1] == "json"
    assert args[args.index("--system-prompt") + 1] == "SISTEMA"
    for flag in ("--no-session-persistence", "--strict-mcp-config", "--disable-slash-commands"):
        assert flag in args
    assert "--dangerously-skip-permissions" not in args and "--allowedTools" not in args
    assert r.calls[0]["kw"]["input"] == "PEDIDO"


def test_runs_in_an_empty_temp_dir_and_strips_api_keys(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-x")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok")
    monkeypatch.setenv("PATH_MARK", "fica")
    r = Runner()
    make(r).complete("s", "u")
    call = r.calls[0]
    assert call["cwd_existed"] and call["cwd_entries"] == []
    cwd = call["kw"]["cwd"]
    assert not os.path.exists(cwd)  # apagada depois
    assert str(tmp_path) not in cwd and "LMUSetupper" not in cwd
    env = call["kw"]["env"]
    assert "ANTHROPIC_API_KEY" not in env and "ANTHROPIC_AUTH_TOKEN" not in env and env["PATH_MARK"] == "fica"
    assert call["kw"]["timeout"] == 30


def test_reads_result_field():
    assert make(Runner(_ok("olá"))).complete("s", "u") == "olá"


def test_model_flag_only_when_set():
    r = Runner()
    make(r).complete("s", "u")
    assert "--model" not in r.calls[0]["args"]
    r2 = Runner()
    make(r2, model="opus").complete("s", "u")
    a = r2.calls[0]["args"]
    assert a[a.index("--model") + 1] == "opus"


def test_is_error_becomes_provider_error():
    out = json.dumps({"is_error": True, "result": "algo deu errado"})
    with pytest.raises(ProviderError, match="algo deu errado"):
        make(Runner(out)).complete("s", "u")


def test_empty_result_is_error():
    with pytest.raises(ProviderError, match="vazia"):
        make(Runner(_ok("   "))).complete("s", "u")


def test_timeout_kills_and_reports():
    with pytest.raises(ProviderError, match="demorou"):
        make(Runner(exc=subprocess.TimeoutExpired("claude", 30))).complete("s", "u")


def test_missing_executable_reports_clearly(monkeypatch):
    monkeypatch.setattr("lmu_setup_coach.core.llm.claude_cli.find_claude", lambda: None)
    with pytest.raises(ProviderError, match="Claude Code"):
        ClaudeCliProvider("", 30, runner=Runner()).complete("s", "u")
    with pytest.raises(ProviderError, match="Claude Code"):
        make(Runner(exc=FileNotFoundError("claude"))).complete("s", "u")
    assert ClaudeCliProvider("", 30, runner=Runner()).available() is False


@pytest.mark.parametrize("msg", ["Please run /login", "Not authenticated", "credentials expired", "401 unauthorized"])
def test_not_logged_in_is_explained(msg):
    out = json.dumps({"is_error": True, "result": msg})
    with pytest.raises(ProviderError, match="entre com sua conta"):
        make(Runner(out)).complete("s", "u")


def test_nonzero_exit_without_json_is_error():
    with pytest.raises(ProviderError, match="falhou"):
        make(Runner("", returncode=1, stderr="boom")).complete("s", "u")


def test_unreadable_output_is_error():
    with pytest.raises(ProviderError, match="ilegível"):
        make(Runner("isto não é json")).complete("s", "u")


def test_available_with_executable():
    assert make(Runner()).available() is True


@pytest.mark.parametrize("exe", [r"C:\Users\x\AppData\Roaming\npm\claude.cmd", "claude.BAT"])
def test_cmd_shims_are_refused_because_cmd_exe_mangles_arguments(exe):
    r = Runner()
    with pytest.raises(ProviderError, match="nativo"):
        ClaudeCliProvider("", 30, executable=exe, runner=r).complete("s", "u")
    assert r.calls == []


def test_model_name_with_shell_characters_is_never_passed_on():
    r = Runner()
    with pytest.raises(ProviderError, match="modelo"):
        make(r, model="x & calc").complete("s", "u")
    assert r.calls == []
