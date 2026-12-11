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
from .core.settings import load_settings
from .server import CoachServer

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


def _open_webview(url: str) -> None:
    import webview

    webview.create_window(WINDOW_TITLE, url, width=1280, height=820, min_size=(900, 600))
    webview.start()  # bloqueia até a janela ser fechada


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
        print(f"Não foi possível abrir a porta {config.port or 'automática'}: {e}. "
              "Use --port com outra porta.", file=sys.stderr)
        return 2
    service.start()
    try:
        if config.browser:
            print(f"Aberto em {server.url} — Ctrl+C para encerrar.")
            (open_browser or webbrowser.open)(server.url)
            (wait or _wait_for_ctrl_c)()
        else:
            (open_window or _open_webview)(server.url)
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
        service.stop()  # fecha a sessão e grava o session.json final
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lmu_setup_coach.app", description="LMU Setup Coach")
    p.add_argument("--browser", action="store_true", help="abre no navegador em vez de uma janela própria")
    p.add_argument("--port", type=int, default=0, help="porta local fixa (padrão: automática)")
    p.add_argument("--setups", help="pasta de setups do LMU (padrão: a das configurações)")
    p.add_argument("--app-dir", help="pasta de dados do app (padrão: %%APPDATA%%\\LMUSetupCoach)")
    a = p.parse_args(argv)

    app_dir = Path(a.app_dir) if a.app_dir else default_app_dir()
    try:
        settings = load_settings(app_dir)
    except ValueError as e:
        print(f"Configurações inválidas: {e}", file=sys.stderr)
        return 2
    if not a.browser and importlib.util.find_spec("webview") is None:
        print(NO_WEBVIEW, file=sys.stderr)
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
