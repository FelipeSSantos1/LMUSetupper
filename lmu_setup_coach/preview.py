"""Prévia da página sem o jogo, numa cópia dos dados (ferramenta de desenvolvimento).

Uso: python -m lmu_setup_coach.preview [--port N] [--sessions N] [--data PASTA] [--fresh]
Nunca escreve nos dados reais nem na pasta de setups do jogo: trabalha numa cópia em %TEMP%.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import threading
from pathlib import Path

from .app import AppConfig, build, default_app_dir
from .core.garage_client import GarageUnavailable


def prepare_copy(source: Path, dest: Path, sessions: int = 6) -> None:
    """Copia de `source` o necessário para a prévia. Se `dest` já existe, não faz nada."""
    if dest.exists():
        return
    # Monta numa pasta irmã e renomeia só no fim: uma cópia pela metade nunca vira a cópia reaproveitada.
    work = dest.with_name(dest.name + ".partial")
    if work.exists():
        shutil.rmtree(work)
    try:
        _build_copy(source, work, sessions, final=dest)
        work.rename(dest)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise


def _build_copy(source: Path, dest: Path, sessions: int, final: Path) -> None:
    dest.mkdir(parents=True)
    settings: dict = {}
    src_settings = source / "settings.json"
    if src_settings.is_file():
        try:
            loaded = json.loads(src_settings.read_text("utf-8"))
            if isinstance(loaded, dict):
                settings = loaded
        except (OSError, ValueError):
            pass
    for name in ("cars", "neutral", "tracks"):
        if (source / name).is_dir():
            shutil.copytree(source / name, dest / name)
    rec = source / "recordings"
    if rec.is_dir():
        recent = sorted((p for p in rec.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)[:sessions]
        for p in recent:
            shutil.copytree(p, dest / "recordings" / p.name)
    root = settings.get("setups_root")
    if isinstance(root, str) and root and Path(root).is_dir():
        for svm in Path(root).rglob("*.svm"):
            target = dest / "setups" / svm.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(svm, target)
    settings["setups_root"] = str(final / "setups")
    (dest / "settings.json").write_text(json.dumps(settings, ensure_ascii=False, indent=2), "utf-8")


def unsafe_data_dir(data: Path, app_dir: Path) -> bool:
    """True se `data` é a pasta real do app, está dentro dela ou a contém (apagá-la levaria os dados reais)."""
    a, b = data.resolve(), app_dir.resolve()
    return a == b or a in b.parents or b in a.parents


def _no_garage():
    raise GarageUnavailable("prévia")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m lmu_setup_coach.preview")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--sessions", type=int, default=6)
    ap.add_argument("--data", type=Path, default=Path(tempfile.gettempdir()) / "lmu-preview")
    ap.add_argument("--fresh", action="store_true", help="apaga a cópia antes de recriá-la")
    args = ap.parse_args(argv)
    data: Path = args.data
    if unsafe_data_dir(data, default_app_dir()):
        print(f"--data {data} coincide com a pasta real do app ({default_app_dir()}); escolha outra pasta.", file=sys.stderr)
        return 2
    if args.fresh and data.exists():
        shutil.rmtree(data)
    prepare_copy(default_app_dir(), data, args.sessions)
    config = AppConfig(app_dir=data, recordings_dir=data / "recordings", setups_root=data / "setups",
                       setups_flag=data / "setups", port=args.port)
    service, _, server = build(config, open_telemetry=lambda: None, fetch_garage=_no_garage)
    server.start()
    service.start()
    print(f"URL {server.url}", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
        service.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
