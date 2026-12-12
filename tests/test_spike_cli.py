import socket
from pathlib import Path

from lmu_setup_coach.spike import main

FIX = Path(__file__).parent / "fixtures" / "sample.svm"


def test_svm_info(capsys):
    assert main(["svm-info", str(FIX)]) == 0
    out = capsys.readouterr().out
    assert "Corvette_Z06_LMGT3R GT3 WEC2026" in out
    assert "SUSPENSION.FrontAntiSway = 13 // P13" in out
    assert "FrontWheelTrack" not in out


def test_ranges(tmp_path, capsys):
    (tmp_path / "Bahrain").mkdir()
    (tmp_path / "Bahrain" / "a.svm").write_bytes(FIX.read_bytes())
    assert main(["ranges", "--car", "Corvette_Z06_LMGT3R GT3 WEC2026", "--setups", str(tmp_path)]) == 0
    assert "SUSPENSION.FrontAntiSway 13..13 (1 arquivos)" in capsys.readouterr().out


def test_dump_garage_unavailable(capsys):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    code = main(["dump-garage", "--url", f"http://127.0.0.1:{port}"])
    captured = capsys.readouterr()
    assert code == 2
    assert "Traceback" not in captured.err + captured.out
    assert "REST" in captured.err


def test_analyze(tmp_path, capsys, monkeypatch):
    from tests.core.test_session_analysis import make_session

    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    s = make_session(tmp_path)
    assert main(["analyze", str(s)]) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert lines[0].startswith("Watkins Glen International · ")
    assert "· 1 voltas válidas" in lines[0]
    assert "Volta 1 · 1:48.420 · setup FSS Corvette 1.5.0" in out
    assert any(l.strip().startswith("C1 ") for l in lines)
    assert "balanço entrada" in out and "folga" in out


def test_analyze_missing_dir(tmp_path, capsys):
    code = main(["analyze", str(tmp_path / "nada")])
    captured = capsys.readouterr()
    assert code == 2
    assert "Traceback" not in captured.err + captured.out


def test_unknown_setup_label(tmp_path, capsys, monkeypatch):
    import json as _json
    from tests.core.test_session_analysis import make_session

    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    _isolated_settings(tmp_path)
    s = make_session(tmp_path)
    meta = _json.loads((s / "session.json").read_text("utf-8"))
    meta["laps"][0]["setup_label"] = None
    (s / "session.json").write_text(_json.dumps(meta), "utf-8")
    assert main(["analyze", str(s)]) == 0
    assert "setup desconhecido" in capsys.readouterr().out


def test_output_survives_cp1252_console(tmp_path, monkeypatch):
    # Final minor #3: saída redirecionada em cp1252 não pode derrubar o comando.
    import io
    import sys as _sys
    from tests.core.test_session_analysis import make_session

    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    buf = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(_sys, "stdout", buf)
    s = make_session(tmp_path)
    meta = __import__("json").loads((s / "session.json").read_text("utf-8"))
    meta["laps"][0]["setup_label"] = "Setup → ☃"
    (s / "session.json").write_text(__import__("json").dumps(meta), "utf-8")
    assert main(["analyze", str(s)]) == 0


def test_feel_cli(tmp_path, capsys):
    from tests.core.test_session_analysis import make_session

    s = make_session(tmp_path)
    assert main(["feel", str(s), "--lap", "1", "C5", "entrada", "understeer"]) == 0
    from lmu_setup_coach.core.feelings import load_feelings

    assert load_feelings(s) == {1: {5: {"entrada": "understeer"}}}
    assert "C5 entrada: understeer" in capsys.readouterr().out
    assert main(["feel", str(s), "--lap", "1", "C5", "entrada", "ok"]) == 0  # "ok" = a fase foi boa (neutro)
    assert load_feelings(s) == {1: {5: {"entrada": "neutro"}}}
    assert main(["feel", str(s), "--lap", "1", "C5", "entrada", "limpar"]) == 0
    assert load_feelings(s) == {}


def test_feel_cli_errors(tmp_path, capsys):
    from tests.core.test_session_analysis import make_session

    s = make_session(tmp_path)
    for args in (["C5", "curva", "understeer"], ["X5", "entrada", "understeer"], ["C5", "entrada", "talvez"]):
        code = main(["feel", str(s), "--lap", "1", *args])
        captured = capsys.readouterr()
        assert code == 2, args
        assert "Traceback" not in captured.err + captured.out
    assert main(["feel", str(s), "--lap", "9", "C5", "entrada", "understeer"]) == 2
    assert main(["feel", str(tmp_path / "nada"), "--lap", "1", "C5", "entrada", "understeer"]) == 2


def _isolated_settings(tmp_path):
    """Nunca usar a pasta real de setups do LMU nos testes."""
    import json as _json

    app = tmp_path / "appdata" / "LMUSetupCoach"
    app.mkdir(parents=True, exist_ok=True)
    (tmp_path / "setups_vazio").mkdir(exist_ok=True)
    (app / "settings.json").write_text(_json.dumps({"setups_root": str(tmp_path / "setups_vazio")}), "utf-8")


def test_suggest_cli(tmp_path, capsys, monkeypatch):
    import json as _json
    import shutil

    from lmu_setup_coach.core.feelings import set_feeling
    from tests.core.test_suggest import FIXT
    from tests.core.test_session_analysis import make_session

    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    s = make_session(tmp_path)
    meta = _json.loads((s / "session.json").read_text("utf-8"))
    meta["laps"][1].update(complete=True, lap_time=108.5, setup_id="abc", setup_label="FSS Corvette 1.5.0")
    (s / "session.json").write_text(_json.dumps(meta), "utf-8")
    set_feeling(s, 1, 1, "entrada", "understeer")
    base = tmp_path / "Meu.svm"
    shutil.copyfile(FIXT / "wg_loaded.svm", base)
    from lmu_setup_coach.core.known_ranges import save_rest_ranges
    from lmu_setup_coach.core.setup_keymap import garage_to_svm
    from lmu_setup_coach.core.svm import read_svm

    save_rest_ranges(tmp_path / "appdata" / "LMUSetupCoach", read_svm(base).vehicle_class,
                     garage_to_svm(_json.loads((FIXT / "garage_wg.json").read_text("utf-8"))))
    assert main(["suggest", str(s), "--base", str(base)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Sugestões para FSS Corvette 1.5.0")
    assert "Balanço de freio (para trás)" in out
    assert not (tmp_path / "Meu_V2.svm").exists()
    assert main(["suggest", str(s), "--base", str(base), "--save"]) == 0
    assert "Gravado:" in capsys.readouterr().out
    assert (tmp_path / "Meu_V2.svm").exists()


def test_suggest_cli_unresolved_base(tmp_path, capsys, monkeypatch):
    from tests.core.test_session_analysis import make_session

    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    _isolated_settings(tmp_path)
    s = make_session(tmp_path)
    code = main(["suggest", str(s), "--save"])
    captured = capsys.readouterr()
    assert code == 2 and "Traceback" not in captured.err + captured.out
    assert "--base" in captured.err


def test_suggest_cli_nothing_to_change_has_no_save(tmp_path, capsys, monkeypatch):
    import json as _json
    import shutil

    from lmu_setup_coach.core.neutral_zone import NeutralZone, zone_path
    from tests.core.test_session_analysis import TRACK, make_session
    from tests.core.test_suggest import FIXT

    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    _isolated_settings(tmp_path)
    app = tmp_path / "appdata" / "LMUSetupCoach"
    cfg = _json.loads((app / "settings.json").read_text("utf-8"))
    cfg.update(floor_min_mm=0.0, wheelspin_max=1.0)
    (app / "settings.json").write_text(_json.dumps(cfg), "utf-8")
    s = make_session(tmp_path)
    NeutralZone("y", TRACK, 0.5, 9.0, "Base", 2).save(zone_path(app, "y", TRACK))
    base = tmp_path / "Meu.svm"
    shutil.copyfile(FIXT / "wg_loaded.svm", base)
    assert main(["suggest", str(s), "--base", str(base), "--save"]) == 0
    assert "Nada a mudar" in capsys.readouterr().out
    assert not (tmp_path / "Meu_V2.svm").exists()


def test_suggest_cli_bad_settings_no_traceback(tmp_path, capsys, monkeypatch):
    import json as _json

    from tests.core.test_session_analysis import make_session

    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    _isolated_settings(tmp_path)
    (tmp_path / "appdata" / "LMUSetupCoach" / "settings.json").write_text(_json.dumps({"max_changes": "três"}), "utf-8")
    s = make_session(tmp_path)
    assert main(["suggest", str(s)]) == 2
    assert "max_changes" in capsys.readouterr().err


def test_cli_record_still_prints_laps_and_hz(tmp_path, capsys, monkeypatch):
    import time as _time

    from lmu_setup_coach import spike
    from tests.core.test_recording_service import FakeTel, two_laps

    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    tel = FakeTel(two_laps())
    monkeypatch.setattr(spike, "_open_telemetry", lambda: tel)
    monkeypatch.setattr(spike, "_reopen_telemetry", lambda: None)
    monkeypatch.setattr(spike, "fetch_garage_data", lambda timeout=1.0: (_ for _ in ()).throw(
        spike.GarageUnavailable("fora da tela de setup")))

    def fake_wait(seconds):
        end = _time.monotonic() + 5
        while _time.monotonic() < end and tel.script:
            _time.sleep(0.01)
        _time.sleep(0.3)  # deixa o serviço processar a última amostra
        raise KeyboardInterrupt

    monkeypatch.setattr(spike, "_wait", fake_wait)
    assert main(["record", "--out", str(tmp_path / "rec"), "--setups", str(tmp_path / "s"), "--hz", "2000"]) == 0
    out = capsys.readouterr().out
    assert "Volta 1 ·" in out and "Volta 2 ·" in out
    assert "Hz" in out and "Amostras novas:" in out


# ---------- IA: suggest --ia e ai-test ----------


class FakeAi:
    id = "falso"

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0

    def complete(self, system, user):
        self.calls += 1
        item = self.answers.pop(0) if self.answers else self.answers_default
        if isinstance(item, Exception):
            raise item
        return item

    answers_default = '{"changes": []}'


AI_GOOD = ('{"changes": [{"param": "front_arb", "delta": -1, "reason": "C1 entrada: understeer", '
           '"corners": ["C1 entrada"]}]}')


def _suggest_env(tmp_path, monkeypatch):
    import json as _json
    import shutil

    from lmu_setup_coach.core.feelings import set_feeling
    from lmu_setup_coach.core.known_ranges import save_rest_ranges
    from lmu_setup_coach.core.setup_keymap import garage_to_svm
    from lmu_setup_coach.core.svm import read_svm
    from tests.core.test_session_analysis import make_session
    from tests.core.test_suggest import FIXT

    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    s = make_session(tmp_path)
    meta = _json.loads((s / "session.json").read_text("utf-8"))
    meta["laps"][1].update(complete=True, lap_time=108.5, setup_id="abc", setup_label="FSS Corvette 1.5.0")
    (s / "session.json").write_text(_json.dumps(meta), "utf-8")
    set_feeling(s, 1, 1, "entrada", "understeer")
    base = tmp_path / "Meu.svm"
    shutil.copyfile(FIXT / "wg_loaded.svm", base)
    save_rest_ranges(tmp_path / "appdata" / "LMUSetupCoach", read_svm(base).vehicle_class,
                     garage_to_svm(_json.loads((FIXT / "garage_wg.json").read_text("utf-8"))))
    return s, base


def test_cli_suggest_ia_prints_origin_and_falls_back(tmp_path, capsys, monkeypatch):
    from lmu_setup_coach import spike
    from lmu_setup_coach.core.llm.base import ProviderError

    s, base = _suggest_env(tmp_path, monkeypatch)
    ai = FakeAi(AI_GOOD)
    monkeypatch.setattr(spike, "_make_provider", lambda settings: ai)
    assert main(["suggest", str(s), "--base", str(base), "--ia"]) == 0
    out = capsys.readouterr().out
    assert "Origem: IA (Claude CLI)" in out and "Barra estabilizadora dianteira" in out
    assert "Balanço de freio" not in out  # as propostas são as da IA, não as das regras

    bad = FakeAi(ProviderError("DeepSeek: limite de uso atingido (429)."))
    monkeypatch.setattr(spike, "_make_provider", lambda settings: bad)
    assert main(["suggest", str(s), "--base", str(base), "--ia"]) == 0
    out = capsys.readouterr().out
    assert "Origem: regras — DeepSeek: limite de uso atingido (429)." in out and "Balanço de freio" in out

    def no_key(settings):
        raise ProviderError("DeepSeek: falta a chave de API. Salve a chave em Configurações.")

    monkeypatch.setattr(spike, "_make_provider", no_key)
    assert main(["suggest", str(s), "--base", str(base), "--ia"]) == 0
    assert "Origem: regras — DeepSeek: falta a chave" in capsys.readouterr().out
    # sem --ia o comando não mostra origem e nunca chama o provedor
    assert main(["suggest", str(s), "--base", str(base)]) == 0
    assert "Origem:" not in capsys.readouterr().out


def test_cli_suggest_ia_save_marks_origin(tmp_path, capsys, monkeypatch):
    import json as _json

    from lmu_setup_coach import spike

    s, base = _suggest_env(tmp_path, monkeypatch)
    monkeypatch.setattr(spike, "_make_provider", lambda settings: FakeAi(AI_GOOD))
    assert main(["suggest", str(s), "--base", str(base), "--ia", "--save"]) == 0
    assert "Gravado:" in capsys.readouterr().out
    meta = _json.loads((tmp_path / "Meu_V2.json").read_text("utf-8"))
    assert [c["origin"] for c in meta["changes"]] == ["ia"]

    # origem "regras" (a IA falhou) grava com origin "regra", nunca "ia"
    (tmp_path / "Meu_V2.svm").unlink()
    (tmp_path / "Meu_V2.json").unlink()
    monkeypatch.setattr(spike, "_make_provider", lambda settings: FakeAi(RuntimeError("caiu")))
    assert main(["suggest", str(s), "--base", str(base), "--ia", "--save"]) == 0
    capsys.readouterr()
    meta = _json.loads((tmp_path / "Meu_V2.json").read_text("utf-8"))
    assert {c["origin"] for c in meta["changes"]} == {"regra"}


def test_cli_ai_test_reports_message(tmp_path, capsys, monkeypatch):
    from lmu_setup_coach import spike
    from lmu_setup_coach.core.llm.base import ProviderError

    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    _isolated_settings(tmp_path)
    monkeypatch.setattr(spike, "_make_provider", lambda settings: FakeAi('{"ok": true}'))
    assert main(["ai-test"]) == 0
    assert "respondeu em" in capsys.readouterr().out

    monkeypatch.setattr(spike, "_make_provider", lambda settings: FakeAi(ProviderError("Claude CLI não encontrado.")))
    assert main(["ai-test"]) == 1
    assert "Claude CLI não encontrado." in capsys.readouterr().out

    def no_key(settings):
        raise ProviderError("Gemini: falta a chave de API. Salve a chave em Configurações.")

    monkeypatch.setattr(spike, "_make_provider", no_key)
    assert main(["ai-test"]) == 1
    assert "falta a chave" in capsys.readouterr().out


def test_compare_cli_prints_verdict(tmp_path, capsys, monkeypatch):
    import gzip
    import json as _json
    import shutil

    from tests.core.test_compare import _session_with
    from tests.core.test_versions import CAR, LABEL, TRACK

    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    _isolated_settings(tmp_path)
    app = tmp_path / "appdata" / "LMUSetupCoach"
    csv = tmp_path / "lap.csv"
    from pathlib import Path as _P
    with gzip.open(_P(__file__).parent / "fixtures" / "wg_lap.csv.gz", "rb") as s, open(csv, "wb") as t:
        shutil.copyfileobj(s, t)
    rec = app / "recordings"
    _session_with(rec, "20261211_100000_a", "s1", LABEL, [107.0, 108.0, 109.0, 110.0], csv)
    _session_with(rec, "20261212_100000_b", "s2", f"{LABEL}_V2", [107.5, 107.6, 107.7, 107.6], csv)
    assert main(["compare", "--car", CAR, "--track", TRACK]) == 0
    out = capsys.readouterr().out
    assert f"{LABEL}_V2" in out and "MELHOR" in out
    assert main(["compare", "--car", CAR, "--track", TRACK, "--old", "nao existe"]) == 2
    assert "Traceback" not in capsys.readouterr().err
