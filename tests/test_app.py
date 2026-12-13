import http.client
import json
import socket
import sys
import threading
from dataclasses import replace
from pathlib import Path

import pytest

from lmu_setup_coach import app
from lmu_setup_coach.app import AppConfig, build, main, run
from lmu_setup_coach.core.garage_client import GarageUnavailable
from tests.core.test_recording_service import FakeTel, two_laps, wait_for


def no_garage():
    raise GarageUnavailable("fora da tela de setup")


@pytest.fixture
def config(tmp_path):
    return AppConfig(app_dir=tmp_path / "app", recordings_dir=tmp_path / "app" / "recordings",
                     setups_root=tmp_path / "setups")


def get(url: str, path: str = "/") -> tuple[int, bytes]:
    host, port = url.removeprefix("http://").rstrip("/").split(":")
    c = http.client.HTTPConnection(host, int(port), timeout=5)
    c.request("GET", path)
    r = c.getresponse()
    body = r.read()
    c.close()
    return r.status, body


def test_build_wires_service_api_server(config):
    service, api, server = build(config, open_telemetry=lambda: None, fetch_garage=no_garage)
    server.start()
    try:
        status, body = get(server.url, "/api/status")
        assert status == 200 and json.loads(body)["state"] == "parado"
        assert api.sessions() == []
    finally:
        server.stop()


def test_run_stops_server_and_service_when_window_closes(config):
    seen = {}

    def open_window(url):
        seen["url"] = url
        seen["status"] = get(url, "/api/status")[0]
        assert wait_for(lambda: json.loads(get(url, "/api/status")[1])["laps_recorded"] == 2)

    code = run(config, open_window=open_window, open_telemetry=lambda: FakeTel(two_laps()), fetch_garage=no_garage)
    assert code == 0 and seen["status"] == 200
    host, port = seen["url"].removeprefix("http://").rstrip("/").split(":")
    with pytest.raises(OSError):
        socket.create_connection((host, int(port)), timeout=1)
    assert not [t for t in threading.enumerate() if t.name in ("recording-service", "coach-server")]
    (d,) = [p for p in config.recordings_dir.iterdir() if p.is_dir()]
    assert len(json.loads((d / "session.json").read_text("utf-8"))["laps"]) >= 2


def test_window_error_still_stops_everything(config, capsys):
    def open_window(url):
        raise RuntimeError("janela falhou")

    assert run(config, open_window=open_window, open_telemetry=lambda: None, fetch_garage=no_garage) == 2
    assert "janela falhou" in capsys.readouterr().err  # o erro é dito, não engolido
    assert not [t for t in threading.enumerate() if t.name in ("recording-service", "coach-server")]


def test_port_in_use_is_friendly(tmp_path, capsys):
    busy = socket.socket()
    busy.bind(("127.0.0.1", 0))
    busy.listen()
    try:
        code = main(["--port", str(busy.getsockname()[1]), "--browser", "--app-dir", str(tmp_path / "a")])
    finally:
        busy.close()
    out = capsys.readouterr()
    assert code == 2
    assert "--port" in out.err and "Traceback" not in out.err + out.out


def test_missing_pywebview_suggests_browser(tmp_path, capsys, monkeypatch):
    monkeypatch.setitem(sys.modules, "webview", None)
    code = main(["--app-dir", str(tmp_path / "a")])
    err = capsys.readouterr().err
    assert code == 2
    assert 'pip install -e ".[app]"' in err and "--browser" in err and "Traceback" not in err


def test_browser_flag_uses_default_browser(config):
    seen = {}

    def opener(url):
        status, body = get(url)
        seen.update(url=url, status=status, body=body)

    code = run(replace(config, browser=True), open_browser=opener, wait=lambda: None, open_telemetry=lambda: None, fetch_garage=no_garage)
    assert code == 0 and seen["status"] == 200
    assert seen["url"].startswith("http://127.0.0.1:")
    assert b'name="coach-token"' in seen["body"]
    assert "token" not in seen["url"]


def test_bad_settings_json_is_friendly(tmp_path, capsys):
    a = tmp_path / "a"
    a.mkdir()
    (a / "settings.json").write_text('{"max_changes": "muitas"}', "utf-8")
    code = main(["--browser", "--app-dir", str(a)])
    err = capsys.readouterr().err
    assert code == 2 and "max_changes" in err and "Traceback" not in err


def test_web_dir_is_packaged():
    assert (app.WEB_DIR / "index.html").is_file()
    pyproject = (Path(__file__).parent.parent / "pyproject.toml").read_text("utf-8")
    assert "web/*" in pyproject and "pywebview" in pyproject


def test_main_uses_setups_flag_and_settings_default(tmp_path, monkeypatch):
    got = {}

    def fake_run(cfg, **kw):
        got["cfg"] = cfg
        return 0

    monkeypatch.setattr(app, "run", fake_run)
    a = tmp_path / "a"
    a.mkdir()
    (a / "settings.json").write_text(json.dumps({"setups_root": str(tmp_path / "do_json")}), "utf-8")
    assert main(["--browser", "--app-dir", str(a)]) == 0
    assert got["cfg"].setups_root == tmp_path / "do_json"
    assert got["cfg"].recordings_dir == a / "recordings" and got["cfg"].browser is True
    assert main(["--browser", "--app-dir", str(a), "--setups", str(tmp_path / "flag")]) == 0
    assert got["cfg"].setups_root == tmp_path / "flag"


def test_setups_flag_reaches_the_api_but_settings_do_not_freeze(config, tmp_path):
    flagged = tmp_path / "da_flag"
    flagged.mkdir()
    _, api, _ = build(replace(config, setups_flag=flagged), open_telemetry=lambda: None, fetch_garage=no_garage)
    assert api.get_settings()["setups_root"] == str(flagged)
    _, api2, _ = build(config, open_telemetry=lambda: None, fetch_garage=no_garage)
    nova = tmp_path / "nova"
    nova.mkdir()
    assert api2.put_settings({"setups_root": str(nova)})["restart_needed"] is True


def test_selftest_exits_zero_and_prints_ok(capsys):
    assert main(["--selftest"]) == 0
    assert "selftest ok" in capsys.readouterr().out


def test_selftest_uses_temp_app_dir_not_appdata(tmp_path, monkeypatch):
    roaming = tmp_path / "roaming"
    roaming.mkdir()
    monkeypatch.setenv("APPDATA", str(roaming))
    assert main(["--selftest", "--app-dir", str(tmp_path / "ignorado")]) == 0
    assert list(roaming.iterdir()) == []
    assert not (tmp_path / "ignorado").exists()


def test_selftest_writes_result_file(tmp_path):
    out = tmp_path / "resultado.txt"
    assert main(["--selftest", "--selftest-out", str(out)]) == 0
    assert out.read_text("utf-8").strip() == "selftest ok"


def test_selftest_fails_with_cause_when_assets_missing(tmp_path, monkeypatch, capsys):
    empty = tmp_path / "web_vazio"
    empty.mkdir()
    monkeypatch.setattr(app, "WEB_DIR", empty)
    out = tmp_path / "resultado.txt"
    assert main(["--selftest", "--selftest-out", str(out)]) == 1
    err = capsys.readouterr().err
    assert "selftest FALHOU" in err and "index.html" in err
    assert "selftest FALHOU" in out.read_text("utf-8")


@pytest.fixture
def windowed(monkeypatch):
    """Simula o .exe sem console: sys.stderr é None e as mensagens vão para uma caixa de diálogo."""
    shown = []
    # (o pytest troca sys.stderr a cada fase do teste, então não dá para zerá-lo na fixture)
    monkeypatch.setattr(app, "_has_console", lambda: False)
    monkeypatch.setattr(app, "_message_box", lambda text: shown.append(text))
    return shown


def test_windowed_exe_shows_invalid_settings_in_a_dialog(tmp_path, windowed):
    (tmp_path / "settings.json").write_text("{isto não é json", "utf-8")
    assert main(["--app-dir", str(tmp_path), "--browser"]) == 2
    assert len(windowed) == 1 and "Configurações inválidas" in windowed[0]


def test_windowed_exe_shows_port_in_use_in_a_dialog(config, windowed):
    busy = socket.socket()
    busy.bind(("127.0.0.1", 0))
    busy.listen(1)
    try:
        rc = run(replace(config, port=busy.getsockname()[1]), open_telemetry=lambda: None, fetch_garage=no_garage,
                 open_window=lambda url: None)
    finally:
        busy.close()
    assert rc == 2 and len(windowed) == 1 and "porta" in windowed[0]


def test_window_failure_is_reported_not_swallowed(config, windowed):
    def boom(url):
        raise RuntimeError("WebView2 ausente")

    rc = run(config, open_telemetry=lambda: None, fetch_garage=no_garage, open_window=boom)
    assert rc == 2
    assert len(windowed) == 1 and "WebView2" in windowed[0] and "--browser" not in windowed[0]


def test_browser_mode_refuses_to_run_without_a_console(tmp_path, windowed):
    # sem terminal ninguém consegue encerrar (Ctrl+C): o processo ficaria invisível para sempre
    assert main(["--app-dir", str(tmp_path), "--browser"]) == 2
    assert len(windowed) == 1 and "terminal" in windowed[0]


def test_console_errors_still_go_to_stderr(tmp_path, capsys):
    (tmp_path / "settings.json").write_text("{isto não é json", "utf-8")
    assert main(["--app-dir", str(tmp_path), "--browser"]) == 2
    assert "Configurações inválidas" in capsys.readouterr().err


def test_build_turns_on_the_lap_length_cache(config):
    from lmu_setup_coach.core import session_analysis as sa
    try:
        build(config, open_telemetry=lambda: None, fetch_garage=no_garage)
        assert sa._CACHE_FILE == config.app_dir / "cache" / "lap_lengths.json"
    finally:
        sa.use_length_cache(None)


def test_window_opens_with_the_app_dir(config, monkeypatch):
    seen = []
    monkeypatch.setattr(app, "_open_webview", lambda url, app_dir: seen.append(app_dir))
    run(config, open_telemetry=lambda: FakeTel(two_laps()), fetch_garage=no_garage)
    assert seen == [config.app_dir]


class _Event:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, fn):
        self.handlers.append(fn)
        return self

    def fire(self, *args):
        for fn in self.handlers:
            fn(*args)


def test_open_webview_gives_the_screens_to_the_tracker(tmp_path, monkeypatch):
    import types

    names = ["moved", "resized", "minimized", "maximized", "restored", "closing"]
    win = types.SimpleNamespace(events=types.SimpleNamespace(**{n: _Event() for n in names}))

    def start():
        win.events.restored.fire()
        win.events.moved.fire(100, 100)
        win.events.resized.fire(1400, 900)
        win.events.moved.fire(-8000, -8000)  # minimizada a 400%, antes do aviso
        win.events.resized.fire(107, 18)
        win.events.minimized.fire()
        win.events.closing.fire()

    fake = types.SimpleNamespace(
        screens=[types.SimpleNamespace(x=0, y=0, width=2560, height=1440)],
        create_window=lambda *a, **k: win, start=start,
    )
    monkeypatch.setitem(sys.modules, "webview", fake)
    app._open_webview("http://127.0.0.1:1/", tmp_path)
    saved = json.loads((tmp_path / "window.json").read_text("utf-8"))
    assert saved == {"maximized": False, "x": 100, "y": 100, "width": 1400, "height": 900}


def test_run_clears_sessions_left_without_a_complete_lap(config):
    import json

    for name, laps in (("vazia", []), ("boa", [{"lap": 1, "complete": True}])):
        d = config.recordings_dir / name
        d.mkdir(parents=True)
        (d / "session.json").write_text(json.dumps({"track_name": "T", "laps": laps}), "utf-8")
    run(replace(config, browser=True), open_browser=lambda u: None, wait=lambda: None,
        open_telemetry=lambda: None, fetch_garage=no_garage)
    assert sorted(p.name for p in config.recordings_dir.iterdir()) == ["boa"]
