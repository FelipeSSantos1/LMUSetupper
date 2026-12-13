"""Ponto de entrada: grava as voltas em segundo plano e abre a janela do app.

Uso: python -m lmu_setup_coach.app [--browser] [--port N] [--setups PASTA] [--app-dir PASTA]
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import sys
import threading
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .api import CoachApi
from .core.garage_client import fetch_garage_data
from .core.recording_service import RecordingService
from .core.session_meta import prune_empty_sessions
from .core.session_analysis import use_length_cache
from .core.settings import load_settings
from .server import CoachServer
from .window_state import (
    MIN_SIZE,
    Screen,
    WindowTracker,
    initial_geometry,
    load_window_state,
    save_window_state,
)

WEB_DIR = Path(__file__).parent / "web"
WINDOW_TITLE = "LMU Setup Coach"
NO_WEBVIEW = (
    'pywebview não está instalado. Instale com: pip install -e ".[app]" — '
    "ou abra no navegador com: python -m lmu_setup_coach.app --browser"
)


@dataclass(frozen=True)
class AppConfig:
    app_dir: Path
    recordings_dir: Path
    setups_root: Path
    port: int = 0
    browser: bool = False
    setups_flag: Path | None = None  # --setups: vale para tudo e não muda pelas Configurações


def default_app_dir() -> Path:
    return Path(os.environ.get("APPDATA", Path.home())) / "LMUSetupCoach"


def _open_game():
    from .core.telemetry import LmuTelemetry

    tel = LmuTelemetry()
    return tel if tel.open() else None


def build(
    config: AppConfig,
    *,
    open_telemetry: Callable[[], object | None] = _open_game,
    fetch_garage: Callable[[], dict | None] = lambda: fetch_garage_data(timeout=1.0),
) -> tuple[RecordingService, CoachApi, CoachServer]:
    use_length_cache(config.app_dir / "cache" / "lap_lengths.json")
    service = RecordingService(
        recordings_dir=config.recordings_dir,
        setups_root=config.setups_root,
        app_dir=config.app_dir,
        open_telemetry=open_telemetry,
        fetch_garage=fetch_garage,
    )
    api = CoachApi(
        app_dir=config.app_dir, recordings_dir=config.recordings_dir, service=service,
        setups_root=config.setups_flag,
    )
    return service, api, CoachServer(api, WEB_DIR, port=config.port)


def _open_webview(url: str, app_dir: Path) -> None:
    import webview

    try:
        screens = [Screen(s.x, s.y, s.width, s.height) for s in webview.screens]
    except Exception:  # noqa: BLE001 - sem a lista de monitores a janela ainda abre
        screens = []
    g = initial_geometry(load_window_state(app_dir), screens)
    win = webview.create_window(
        WINDOW_TITLE, url, x=g.x, y=g.y, width=g.width, height=g.height,
        maximized=g.maximized, min_size=MIN_SIZE, background_color="#0d1117",
    )
    tracker = WindowTracker(g, screens)
    win.events.moved += tracker.on_moved
    win.events.resized += tracker.on_resized
    win.events.minimized += tracker.on_minimized
    win.events.maximized += tracker.on_maximized
    win.events.restored += tracker.on_restored

    def on_closing() -> None:  # sem retorno: devolver False cancelaria o fechamento
        save_window_state(app_dir, tracker.state())

    win.events.closing += on_closing
    webview.start()  # bloqueia até a janela ser fechada


def _http_get(port: int, path: str) -> tuple[int, bytes]:
    import http.client

    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        c.request("GET", path)
        r = c.getresponse()
        return r.status, r.read()
    finally:
        c.close()


def selftest(out_file: Path | None = None) -> int:
    """Confere o pacote sem abrir janela nem tocar no jogo: servidor, páginas, cofre de chaves e pywebview."""
    import tempfile

    from .core.garage_client import GarageUnavailable

    def no_garage():
        raise GarageUnavailable("selftest")

    problems: list[str] = []
    with tempfile.TemporaryDirectory(prefix="lmu_selftest_") as tmp:
        root = Path(tmp)
        config = AppConfig(app_dir=root / "app", recordings_dir=root / "app" / "recordings",
                           setups_root=root / "setups")
        _, _, server = build(config, open_telemetry=lambda: None, fetch_garage=no_garage)
        try:
            server.start()
            status, body = _http_get(server.port, "/api/status")
            if status != 200 or b'"state"' not in body:
                problems.append(f"/api/status respondeu {status}")
            for path, marker in (("/", b'name="coach-token"'), ("/js/main.js", b"import"),
                                 ("/strings.js", b"const T"), ("/css/tokens.css", b"--bg"),
                                 ("/js/helpers.js", b"export")):
                status, body = _http_get(server.port, path)
                if status != 200 or marker not in body:
                    problems.append(f"{'index.html' if path == '/' else path[1:]} não foi servido ({status})")
        except Exception as e:  # noqa: BLE001 - qualquer falha vira uma linha do relatório
            problems.append(f"servidor: {e}")
        finally:
            server.stop()
    try:
        import keyring

        keyring.get_keyring()
    except Exception as e:  # noqa: BLE001
        problems.append(f"cofre de chaves: {e}")
    if importlib.util.find_spec("webview") is None:
        problems.append("pywebview ausente do pacote")
    if problems:
        message = "selftest FALHOU: " + "; ".join(problems)
    else:
        message = "selftest ok"
    # O .exe sem console não tem stdout: o arquivo é como o resultado chega a quem testou.
    if out_file is not None:
        out_file.write_text(message + "\n", "utf-8")
    print(message, file=sys.stderr if problems else sys.stdout)
    return 1 if problems else 0


def _message_box(text: str) -> None:
    """Caixa de diálogo do Windows: o .exe sem console não tem onde mostrar um erro."""
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, text, WINDOW_TITLE, 0x10)  # 0x10 = ícone de erro
    except Exception:  # noqa: BLE001 - nada mais a fazer se nem a caixa abre
        pass


def _has_console() -> bool:
    """False no .exe de janela (PyInstaller com console=False): sys.stderr é None."""
    return sys.stderr is not None


def _fail(message: str) -> None:
    if _has_console():
        print(message, file=sys.stderr)
    else:
        _message_box(message)


def _wait_for_ctrl_c() -> None:
    threading.Event().wait()


def run(
    config: AppConfig,
    *,
    open_window: Callable[[str], None] | None = None,
    open_browser: Callable[[str], object] | None = None,
    wait: Callable[[], None] | None = None,
    **build_kwargs,
) -> int:
    service, _, server = build(config, **build_kwargs)
    try:
        server.start()
    except OSError as e:
        _fail(f"Não foi possível abrir a porta {config.port or 'automática'}: {e}. "
              "Use --port com outra porta.")
        return 2
    try:
        prune_empty_sessions(config.recordings_dir)  # sessões que ficaram sem volta completa da última vez
    except OSError:
        pass
    service.start()
    code = 0
    try:
        if config.browser:
            print(f"Aberto em {server.url} — Ctrl+C para encerrar.")
            (open_browser or webbrowser.open)(server.url)
            (wait or _wait_for_ctrl_c)()
        else:
            (open_window or (lambda u: _open_webview(u, config.app_dir)))(server.url)
    except KeyboardInterrupt:
        pass
    except Exception as e:  # noqa: BLE001 - sem isto o .exe sem console fecha sem dizer por quê
        _fail(f"Não foi possível abrir a janela do app: {e}. Confira se o Microsoft Edge WebView2 está "
              "instalado (veja docs/instalacao.md).")
        code = 2
    finally:
        server.stop()
        service.stop()  # fecha a sessão e grava o session.json final
    return code


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lmu_setup_coach.app", description="LMU Setup Coach")
    p.add_argument("--browser", action="store_true", help="abre no navegador em vez de uma janela própria")
    p.add_argument("--port", type=int, default=0, help="porta local fixa (padrão: automática)")
    p.add_argument("--setups", help="pasta de setups do LMU (padrão: a das configurações)")
    p.add_argument("--app-dir", help="pasta de dados do app (padrão: %%APPDATA%%\\LMUSetupCoach)")
    p.add_argument("--selftest", action="store_true", help="confere o pacote (sem janela, sem jogo) e sai")
    p.add_argument("--selftest-out", help="arquivo onde gravar o resultado do --selftest")
    a = p.parse_args(argv)
    if a.selftest:
        return selftest(Path(a.selftest_out) if a.selftest_out else None)

    app_dir = Path(a.app_dir) if a.app_dir else default_app_dir()
    try:
        settings = load_settings(app_dir)
    except ValueError as e:
        _fail(f"Configurações inválidas: {e}")
        return 2
    if a.browser and not _has_console():
        # Sem terminal ninguém consegue encerrar com Ctrl+C: o processo ficaria invisível para sempre.
        _fail("O modo --browser precisa de um terminal para ser encerrado (Ctrl+C). "
              "Rode: python -m lmu_setup_coach.app --browser")
        return 2
    if not a.browser and importlib.util.find_spec("webview") is None:
        _fail(NO_WEBVIEW)
        return 2
    config = AppConfig(
        app_dir=app_dir,
        recordings_dir=app_dir / "recordings",
        setups_root=Path(a.setups) if a.setups else Path(settings.setups_root),
        port=a.port,
        browser=a.browser,
        setups_flag=Path(a.setups) if a.setups else None,
    )
    return run(config)


if __name__ == "__main__":
    raise SystemExit(main())
