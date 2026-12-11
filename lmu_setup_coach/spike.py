"""Ferramentas de linha de comando para os spikes da Fase 0.

Uso: python -m lmu_setup_coach.spike <comando> [opções]
"""

from __future__ import annotations

import argparse
import json
import os
import re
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
    from .core.active_setup import BackgroundSetupPoller, SetupWatcher
    from .core.lap_recorder import LapRecorder

    tel = _open_telemetry()
    if tel is None:
        return 2
    out = Path(a.out) if a.out else _app_dir() / "recordings"
    rec = LapRecorder(out)
    # A consulta ao REST roda em outra thread: com o carro na pista ela pode ficar
    # pendurada e não pode abrir buracos na telemetria.
    def remember_ranges(mapped, files) -> None:
        # Guarda faixa e texto legível que a garagem informa, por carro (VehicleClassSetting).
        if files:
            from .core.known_ranges import save_rest_ranges
            from .core.svm import read_svm

            save_rest_ranges(_app_dir(), read_svm(files[0]).vehicle_class, mapped)

    poller = BackgroundSetupPoller(
        SetupWatcher(Path(a.setups), fetch=lambda: fetch_garage_data(timeout=1.0), on_garage=remember_ranges),
        period=SETUP_POLL_S,
    )
    poller.start()
    last_sid = None
    period = 1.0 / a.hz
    n, last_t, started = 0, None, time.perf_counter()
    reported = 0
    print(f"Gravando em {out} (Ctrl+C para parar)...")
    track_name = None
    last_label = None
    try:
        while True:
            got = tel.read()
            if got is not None and got[0].track_name != track_name:
                track_name = got[0].track_name
                poller.set_track(track_name)
            active = poller.latest()
            rec.set_setup(active)
            if active is not None and (active.setup_id, active.label) != (last_sid, last_label):
                last_sid, last_label = active.setup_id, active.label
                if track_name is not None:
                    print(f"Setup: {active.label}")
            if got is not None:
                info, s = got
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
        poller.stop()
        rec.close()
        tel.close()
        elapsed = time.perf_counter() - started
        print(f"Amostras novas: {n} em {elapsed:.1f}s → {n / elapsed if elapsed else 0:.1f} Hz")
    return 0


def _fmt(v, fmt: str) -> str:
    return "--" if v is None else fmt.format(v)


def cmd_analyze(a) -> int:
    from .core.session_analysis import analyze_session

    session = _resolve_session(a.session)
    if session is None:
        return 2

    track, laps, warnings = analyze_session(session, _app_dir())
    print(f"{track.track_name} · {len(track.corners)} curvas · {len(laps)} voltas válidas")
    for w in warnings:
        print(f"Aviso: {w}")
    for lap in laps:
        t = _fmt_time(lap.lap_time) if lap.lap_time else "--"
        print(f"Volta {lap.lap} · {t} · setup {lap.setup_label or 'desconhecido'}")
        for cs in lap.corners:
            ph = cs.phases
            speeds = [p.min_speed_kmh for p in ph.values() if p.min_speed_kmh is not None]
            min_speed = min(speeds) if speeds else None
            clearances = [p.floor_clearance_mm for p in ph.values() if p.floor_clearance_mm is not None]
            balance = " ".join(
                f"{name} {_fmt(ph[key].balance_deg, '{:+.1f}°')}"
                for key, name in (("entrada", "entrada"), ("meio", "meio"), ("saida", "saída"))
            )
            spin = ph["saida"].wheelspin_max
            print(
                f"  C{cs.corner:<2} frenagem {_fmt(cs.brake_point_m, '{:+.0f} m')} · mín {_fmt(min_speed, '{:.0f} km/h')}"
                f" · balanço {balance} · folga {_fmt(min(clearances) if clearances else None, '{:.0f} mm')}"
                f" · patinação {_fmt(None if spin is None else max(spin, 0.0) * 100, '{:.0f}%')}"
            )
    return 0


def _resolve_session(arg: str | None) -> Path | None:
    """Pasta da sessão pedida, ou a mais recente; None (com mensagem) se não houver."""
    rec_dir = _app_dir() / "recordings"
    if arg:
        session = Path(arg)
    else:
        sessions = sorted(p for p in rec_dir.glob("*") if (p / "session.json").exists()) if rec_dir.exists() else []
        if not sessions:
            print(f"Nenhuma sessão gravada em {rec_dir}.", file=sys.stderr)
            return None
        session = sessions[-1]
    if not (session / "session.json").exists():
        print(f"Sessão não encontrada: {session}", file=sys.stderr)
        return None
    return session


def _setting_text(ranges, doc, section: str, key: str, index: int) -> str:
    r = ranges.get((section, key))
    if r and r.displays.get(index):
        return r.displays[index]
    line = doc.get(section, key)
    if line is not None and line.index == index and line.display:
        return line.display
    return f"#{index}"


KIND_TEXT = {
    "mais_rotacao": "mais rotação",
    "menos_rotacao": "menos rotação",
    "folga_dianteira": "folga dianteira",
    "folga_traseira": "folga traseira",
    "patinacao": "patinação",
}


def cmd_calibrate(a) -> int:
    from .core.settings import load_settings
    from .core.suggest import calibrate

    session = _resolve_session(a.session)
    if session is None:
        return 2
    try:
        zone = calibrate(session, _app_dir(), load_settings(_app_dir()))
    except ValueError as e:
        print(f"Não foi possível calibrar: {e}", file=sys.stderr)
        return 2
    if re.search(r"_V\d+$", zone.source_setup or ""):
        print(f"Aviso: {zone.source_setup} é uma versão derivada; o normal é calibrar com o setup base original.")
    print(f"Zona neutra de {zone.car} · {zone.track}: {zone.describe()} "
          f"(centro {zone.center_deg:+.2f}°, {zone.laps} voltas de {zone.source_setup or 'setup desconhecido'})")
    return 0


def cmd_suggest(a) -> int:
    from .core.settings import load_settings
    from .core.suggest import apply, suggest_for_session, unaddressed

    session = _resolve_session(a.session)
    if session is None:
        return 2
    app = _app_dir()
    try:
        settings = load_settings(app)
        r = suggest_for_session(session, app, settings, Path(a.base) if a.base else None)
    except (ValueError, RuntimeError) as e:
        print(f"Não foi possível sugerir: {e}", file=sys.stderr)
        return 2

    print(f"Sugestões para {r.setup_label or r.base_path.stem} · {r.laps_used} voltas · zona neutra {r.zone.describe()}")
    for w in r.warnings:
        print(f"Aviso: {w}")
    for i, p in enumerate(r.proposals, 1):
        c = p.changes[0]
        old = _setting_text(r.ranges, r.base_doc, c.section, c.key, c.old_index)
        new = _setting_text(r.ranges, r.base_doc, c.section, c.key, c.new_index)
        clicks = abs(p.delta)
        print(f"{i}. {p.label}: {old} → {new} ({clicks} clique{'s' if clicks > 1 else ''})")
        print("   " + " · ".join(p.reasons))
    floor = "--" if r.floor_min_mm is None else f"{r.floor_min_mm:.0f} mm"
    spin = "--" if r.wheelspin_max is None else f"{r.wheelspin_max * 100:.0f}%"
    with_problem = {p.category for p in r.problems}
    quiet = []
    if "assoalho" not in with_problem:
        quiet.append(f"assoalho (folga mínima {floor}, limite {settings.floor_min_mm:.0f} mm)")
    if "balanco" not in with_problem:
        quiet.append(f"balanço (dentro da zona neutra {r.zone.describe()})")
    if "tracao" not in with_problem:
        quiet.append(f"tração (patinação máx. {spin}, limite {settings.wheelspin_max * 100:.0f}%)")
    if not r.problems:
        print("Nada a mudar: " + " · ".join(quiet))
        return 0
    if quiet:
        print("Sem problema: " + " · ".join(quiet))
    left = unaddressed(r)
    if left:
        items = ", ".join(f"C{p.corner} {p.phase} ({KIND_TEXT.get(p.kind, p.kind)})" for p in left)
        print(f"Sem ajuste nesta rodada: {items} — no limite, sem faixa conhecida, "
              f"fora do máximo de {settings.max_changes} mudanças ou anulado por pedido oposto")
    if not r.proposals:
        print("Nenhum ajuste viável para os problemas encontrados.")
        return 0
    if not a.save:
        print("Para gravar: suggest --save")
        return 0
    try:
        out = apply(r, app, settings)
    except (ValueError, FileExistsError) as e:
        print(f"Não gravado: {e}", file=sys.stderr)
        return 2
    print(f"Gravado: {out}")
    return 0


def cmd_feel(a) -> int:
    import json as _json

    from .core.feelings import FEELINGS, PHASES, load_feelings, set_feeling

    session = Path(a.session)
    meta_path = session / "session.json"
    if not meta_path.exists():
        print(f"Sessão não encontrada: {session}", file=sys.stderr)
        return 2
    laps = {l["lap"] for l in _json.loads(meta_path.read_text("utf-8"))["laps"]}
    corner = a.corner.upper()
    if not (corner.startswith("C") and corner[1:].isdigit()):
        print(f"Curva inválida: {a.corner} (use C1, C2, ...)", file=sys.stderr)
        return 2
    if a.phase not in PHASES:
        print(f"Fase inválida: {a.phase} (use {', '.join(PHASES)})", file=sys.stderr)
        return 2
    if a.feeling not in (*FEELINGS, "ok"):
        print(f"Sensação inválida: {a.feeling} (use understeer, oversteer ou ok)", file=sys.stderr)
        return 2
    if a.lap not in laps:
        print(f"Volta {a.lap} não existe nesta sessão.", file=sys.stderr)
        return 2
    set_feeling(session, a.lap, int(corner[1:]), a.phase, None if a.feeling == "ok" else a.feeling)
    marked = load_feelings(session).get(a.lap, {})
    print(f"Volta {a.lap}: " + ("nenhuma sensação marcada" if not marked else ""))
    for c, phases in sorted(marked.items()):
        for ph, f in phases.items():
            print(f"  C{c} {ph}: {f}")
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

    ca = sub.add_parser("calibrate", help="recalcula a zona neutra de balanço com uma sessão")
    ca.add_argument("session", nargs="?")
    ca.set_defaults(func=cmd_calibrate)

    su = sub.add_parser("suggest", help="propõe até 3 ajustes de setup para a sessão")
    su.add_argument("session", nargs="?")
    su.add_argument("--base", help="arquivo .svm base (quando o setup não foi identificado)")
    su.add_argument("--save", action="store_true", help="grava o _Vn ao lado do setup base")
    su.set_defaults(func=cmd_suggest)

    fe = sub.add_parser("feel", help="marca o que você sentiu numa curva/fase")
    fe.add_argument("session")
    fe.add_argument("--lap", type=int, required=True)
    fe.add_argument("corner", help="C1, C2, ...")
    fe.add_argument("phase", help="entrada, meio ou saida")
    fe.add_argument("feeling", help="understeer, oversteer ou ok (apaga)")
    fe.set_defaults(func=cmd_feel)

    an = sub.add_parser("analyze", help="análise por volta e curva de uma sessão gravada")
    an.add_argument("session", nargs="?", help="pasta da sessão (padrão: a mais recente)")
    an.set_defaults(func=cmd_analyze)

    i = sub.add_parser("session-info", help="carro/pista atuais pela shared memory")
    i.set_defaults(func=cmd_session_info)
    return p


def main(argv: list[str] | None = None) -> int:
    # Console/arquivo em cp1252 não pode derrubar o programa por um caractere.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    a = build_parser().parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
