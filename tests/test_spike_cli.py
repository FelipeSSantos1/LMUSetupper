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
