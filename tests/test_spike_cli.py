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
    assert main(["feel", str(s), "--lap", "1", "C5", "entrada", "ok"]) == 0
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
