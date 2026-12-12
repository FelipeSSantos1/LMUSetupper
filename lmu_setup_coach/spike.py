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


def _reopen_telemetry():
    """Reabre a telemetria depois que o jogo foi fechado (sem mensagens)."""
    from .core.telemetry import LmuTelemetry

    tel = LmuTelemetry()
    return tel if tel.open() else None


def _wait(seconds: float) -> None:
    time.sleep(seconds)


def cmd_record(a) -> int:
    from .core.recording_service import RecordingService

    first = _open_telemetry()
    if first is None:
        return 2
    out = Path(a.out) if a.out else _app_dir() / "recordings"
    pending = [first]  # a primeira abertura já foi feita; as seguintes reabrem o jogo

    def open_telemetry():
        return pending.pop() if pending else _reopen_telemetry()

    def on_lap(lap: dict) -> None:
        status = "válida" if lap["complete"] and not lap["invalid"] else "incompleta/inválida"
        t = _fmt_time(lap["lap_time"]) if lap["lap_time"] else "--"
        print(f"Volta {lap['lap']} · {t} · {status}")

    svc = RecordingService(
        recordings_dir=out,
        setups_root=Path(a.setups),
        app_dir=_app_dir(),
        open_telemetry=open_telemetry,
        fetch_garage=lambda: fetch_garage_data(timeout=1.0),
        hz=a.hz,
        on_lap=on_lap,
        on_setup=lambda label: print(f"Setup: {label}"),
    )
    print(f"Gravando em {out} (Ctrl+C para parar)...")
    started = time.perf_counter()
    svc.start()
    try:
        while True:
            _wait(0.2)
    except KeyboardInterrupt:
        pass
    finally:
        svc.stop()
        n = svc.status().samples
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


def _make_provider(settings):
    """Provedor de IA das configurações (a chave vem do cofre do Windows). Os testes trocam esta função."""
    from .core.llm import KeyStore, make_provider

    return make_provider(settings, KeyStore())


def _short_provider(settings) -> str:
    from .core.llm import PROVIDERS

    return PROVIDERS[settings.ai_provider].label.split(" (")[0]


def cmd_ai_test(a) -> int:
    from .core.llm import PROVIDERS, ProviderError
    from .core.llm.check import check_connection
    from .core.settings import load_settings

    try:
        settings = load_settings(_app_dir())
        provider = _make_provider(settings)
    except ProviderError as e:
        print(e)
        return 1
    except ValueError as e:
        print(f"Configurações inválidas: {e}", file=sys.stderr)
        return 2
    ok, message = check_connection(provider, PROVIDERS[settings.ai_provider].label)
    print(message)
    return 0 if ok else 1


def cmd_suggest(a) -> int:
    from dataclasses import replace

    from .core.advisor import ask
    from .core.llm import ProviderError
    from .core.settings import load_settings
    from .core.suggest import (
        KIND_TEXT, apply, describe_change, quiet_categories, suggest_for_session, unaddressed,
    )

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
    if a.ia:
        note = None
        try:
            outcome = ask(_make_provider(settings), r, settings)
            r, origin, note = replace(r, proposals=outcome.proposals), outcome.origin, outcome.note
        except ProviderError as e:  # sem chave, provedor desconhecido...
            origin, note = "regras", str(e)
        head = f"Origem: IA ({_short_provider(settings)})" if origin == "ia" else "Origem: regras"
        print(head + (f" — {note}" if note else ""))
    for w in r.warnings:
        print(f"Aviso: {w}")
    for i, p in enumerate(r.proposals, 1):
        c = p.changes[0]
        old, new = describe_change(r, c)
        clicks = abs(p.delta)
        print(f"{i}. {p.label}: {old} → {new} ({clicks} clique{'s' if clicks > 1 else ''})")
        print("   " + " · ".join(p.reasons))
    quiet = quiet_categories(r, settings)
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


def cmd_compare(a) -> int:
    from .core.compare import compare_by_id, previous_version
    from .core.settings import load_settings
    from .core.versions import list_versions

    app = _app_dir()
    try:
        settings = load_settings(app)
        versions = list_versions(app / "recordings", a.car, a.track, Path(settings.setups_root))
        named = [v for v in versions if v.named]
        by_label = {v.label: v for v in named}
        if a.new:
            new = by_label.get(a.new)
        else:  # a mais nova: maior número; empate, a com mais voltas
            new = max(named, key=lambda v: (v.number, v.valid_laps), default=None)
        if new is None:
            raise ValueError("versão nova não encontrada entre as versões com nome e voltas válidas")
        old = by_label.get(a.old) if a.old else previous_version(versions, new)
        if old is None:
            raise ValueError("versão antiga não encontrada" if a.old else "não há versão anterior com voltas")
        c = compare_by_id(app / "recordings", app, Path(settings.setups_root), a.car, a.track,
                          old.setup_id, new.setup_id, settings)
    except (ValueError, OSError) as e:
        print(f"Não foi possível comparar: {e}", file=sys.stderr)
        return 2
    print(f"{c.new_label} × {c.old_label}: {c.verdict.upper()}")
    for r in c.reasons:
        print(f"  - {r}")
    for w in c.warnings:
        print(f"Aviso: {w}")
    for k in c.kerb_checks:
        eixo = "dianteira" if k.axle == "front" else "traseira"
        antes = "--" if k.old_vert is None else f"{k.old_vert:.1f}"
        depois = "--" if k.new_vert is None else f"{k.new_vert:.1f}"
        res = {True: "acalmou ou ficou igual", False: "piorou", None: "sem zebra suficiente"}[k.ok]
        print(f"Zebra C{k.corner} {eixo}: {antes} → {depois} m/s² ({res})")
    print(f"Voltas válidas: {c.old.laps} (antiga), {c.new.laps} (nova)")
    return 0


def cmd_feel(a) -> int:
    import json as _json

    from .core.feelings import FEELINGS, PHASES, ZEBRA, ZEBRA_FEELINGS, load_feelings, set_feeling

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
    if a.phase not in (*PHASES, ZEBRA):
        print(f"Fase inválida: {a.phase} (use {', '.join((*PHASES, ZEBRA))})", file=sys.stderr)
        return 2
    allowed = (*(ZEBRA_FEELINGS if a.phase == ZEBRA else FEELINGS), "ok", "limpar")
    if a.feeling not in allowed:
        print(f"Sensação inválida para {a.phase}: {a.feeling} (use {', '.join(allowed)})", file=sys.stderr)
        return 2
    if a.lap not in laps:
        print(f"Volta {a.lap} não existe nesta sessão.", file=sys.stderr)
        return 2
    value = None if a.feeling == "limpar" else "neutro" if a.feeling == "ok" else a.feeling  # ok = fase boa
    set_feeling(session, a.lap, int(corner[1:]), a.phase, value)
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
    su.add_argument("--ia", action="store_true", help="pede os ajustes à IA configurada (cai para as regras se falhar)")
    su.add_argument("--save", action="store_true", help="grava o _Vn ao lado do setup base")
    su.set_defaults(func=cmd_suggest)

    at = sub.add_parser("ai-test", help="testa a conexão com o provedor de IA configurado")
    at.set_defaults(func=cmd_ai_test)

    fe = sub.add_parser("feel", help="marca o que você sentiu numa curva/fase")
    fe.add_argument("session")
    fe.add_argument("--lap", type=int, required=True)
    fe.add_argument("corner", help="C1, C2, ...")
    fe.add_argument("phase", help="entrada, meio ou saida")
    fe.add_argument("feeling", help="understeer, oversteer ou ok (apaga)")
    fe.set_defaults(func=cmd_feel)

    co = sub.add_parser("compare", help="compara duas versões de setup (consistência e intenções)")
    co.add_argument("--car", required=True, help="nome do carro como na gravação (vehicle_model)")
    co.add_argument("--track", required=True)
    co.add_argument("--old", help="nome da versão antiga (padrão: a anterior à nova)")
    co.add_argument("--new", help="nome da versão nova (padrão: a de maior número)")
    co.set_defaults(func=cmd_compare)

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
