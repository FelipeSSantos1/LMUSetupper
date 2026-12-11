"""Ferramentas de linha de comando para os spikes da Fase 0.

Uso: python -m lmu_setup_coach.spike <comando> [opções]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from .core.garage_client import DEFAULT_URL, GarageUnavailable, fetch_garage_data
from .core.setup_ranges import scan_ranges
from .core.svm import is_adjustable, read_svm

DEFAULT_SETUPS = Path(
    r"C:\Program Files (x86)\Steam\steamapps\common\Le Mans Ultimate\UserData\player\Settings"
)
SETUP_POLL_S = 2.0
NO_GAME = "LMU não encontrado. Abra o jogo e ative Settings > Gameplay > Enable Plugins."


def _app_dir() -> Path:
    return Path(os.environ.get("APPDATA", Path.home())) / "LMUSetupCoach"


def _fmt_time(sec: float) -> str:
    m, s = divmod(sec, 60)
    return f"{int(m)}:{s:06.3f}"


def cmd_svm_info(a) -> int:
    doc = read_svm(Path(a.path))
    print(f"vehicle_class: {doc.vehicle_class}")
    for s in doc.settings():
        if is_adjustable(s):
            print(f"{s.section}.{s.key} = {s.index} // {s.display or ''}".rstrip())
    return 0


def cmd_ranges(a) -> int:
    ranges = scan_ranges(Path(a.setups), a.car)
    if not ranges:
        print(f"Nenhum .svm do carro {a.car!r} em {a.setups}", file=sys.stderr)
        return 1
    for (sec, key), r in sorted(ranges.items()):
        print(f"{sec}.{key} {r.min_index}..{r.max_index} ({r.samples} arquivos)")
    return 0


def cmd_dump_garage(a) -> int:
    try:
        data = fetch_garage_data(a.url)
    except GarageUnavailable as e:
        print(f"REST indisponível: {e}", file=sys.stderr)
        return 2
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if a.out:
        Path(a.out).write_text(text, "utf-8")
        print(f"Salvo em {a.out}")
    else:
        print(text)
    return 0


def _open_telemetry():
    from .core.telemetry import LmuTelemetry

    tel = LmuTelemetry()
    if not tel.open():
        print(NO_GAME, file=sys.stderr)
        return None
    return tel


def cmd_session_info(a) -> int:
    tel = _open_telemetry()
    if tel is None:
        return 2
    try:
        got = tel.read()
        if got is None:
            print("Jogo aberto, mas o piloto não está no carro.", file=sys.stderr)
            return 2
        info, _ = got
        for k, v in info.__dict__.items():
            print(f"{k}: {v!r}")
        return 0
    finally:
        tel.close()


def cmd_record(a) -> int:
    from .core.active_setup import SetupWatcher
    from .core.lap_recorder import LapRecorder

    tel = _open_telemetry()
    if tel is None:
        return 2
    out = Path(a.out) if a.out else _app_dir() / "recordings"
    rec = LapRecorder(out)
    # Timeout curto: fora da tela de setup o REST responde 404 rápido; não travar a gravação.
    watcher = SetupWatcher(Path(a.setups), fetch=lambda: fetch_garage_data(timeout=0.3))
    last_poll, last_sid = -SETUP_POLL_S, None
    period = 1.0 / a.hz
    n, last_t, started = 0, None, time.perf_counter()
    reported = 0
    print(f"Gravando em {out} (Ctrl+C para parar)...")
    try:
        while True:
            got = tel.read()
            if got is not None:
                info, s = got
                now = time.perf_counter()
                if now - last_poll >= SETUP_POLL_S:
                    last_poll = now
                    active = watcher.poll(info.track_name)
                    rec.set_setup(active)
                    if active is not None and active.setup_id != last_sid:
                        last_sid = active.setup_id
                        print(f"Setup: {active.label}")
                if s.t != last_t:  # só amostras novas
                    rec.feed(info, s)
                    last_t = s.t
                    n += 1
                for lap in rec.laps[reported:]:
                    status = "válida" if lap["complete"] and not lap["invalid"] else "incompleta/inválida"
                    t = _fmt_time(lap["lap_time"]) if lap["lap_time"] else "--"
                    print(f"Volta {lap['lap']} · {t} · {status}")
                reported = len(rec.laps)
            time.sleep(period)
    except KeyboardInterrupt:
        pass
    finally:
        rec.close()
        tel.close()
        elapsed = time.perf_counter() - started
        print(f"Amostras novas: {n} em {elapsed:.1f}s → {n / elapsed if elapsed else 0:.1f} Hz")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m lmu_setup_coach.spike")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("record", help="grava voltas até Ctrl+C")
    r.add_argument("--hz", type=float, default=100.0)
    r.add_argument("--out")
    r.add_argument("--setups", default=str(DEFAULT_SETUPS))
    r.set_defaults(func=cmd_record)

    d = sub.add_parser("dump-garage", help="salva o JSON do REST da garagem")
    d.add_argument("--out")
    d.add_argument("--url", default=DEFAULT_URL)
    d.set_defaults(func=cmd_dump_garage)

    s = sub.add_parser("svm-info", help="mostra os ajustes de um .svm")
    s.add_argument("path")
    s.set_defaults(func=cmd_svm_info)

    g = sub.add_parser("ranges", help="faixa de cliques vista nos .svm locais")
    g.add_argument("--car", required=True, help="VehicleClassSetting do .svm")
    g.add_argument("--setups", default=str(DEFAULT_SETUPS))
    g.set_defaults(func=cmd_ranges)

    i = sub.add_parser("session-info", help="carro/pista atuais pela shared memory")
    i.set_defaults(func=cmd_session_info)
    return p


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
