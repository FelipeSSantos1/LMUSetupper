import json
import threading
import time

import pytest

from lmu_setup_coach.core.garage_client import GarageUnavailable
from lmu_setup_coach.core.recording_service import RecordingService
from tests.core.test_lap_recorder import INFO, _s


class FakeTel:
    """Telemetria roteirizada: tupla (info, amostra), None (sem carro) ou exceção."""

    def __init__(self, script):
        self.script = list(script)
        self.closed = False

    def read(self):
        if not self.script:
            return None
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        self.closed = True


def lap_script(lap, t0, n=10):
    return [(INFO, _s(t0 + i * 0.5, lap, i * 500.0)) for i in range(n)]


def two_laps():
    return lap_script(1, 0.0) + lap_script(2, 5.0) + [(INFO, _s(10.0, 3, 0.0))]


def no_garage():
    raise GarageUnavailable("fora da tela de setup")


def make(tmp_path, open_telemetry, **kw):
    return RecordingService(
        recordings_dir=tmp_path / "rec", setups_root=tmp_path / "setups", app_dir=tmp_path / "app",
        open_telemetry=open_telemetry, fetch_garage=no_garage, hz=2000.0, reconnect_s=0.01, **kw,
    )


def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


def collect(svc):
    seen = []
    svc.subscribe(lambda st: seen.append(st))
    return seen


def test_service_records_laps_and_reports_status(tmp_path):
    tel = FakeTel(two_laps())
    laps = []
    svc = make(tmp_path, lambda: tel, on_lap=laps.append)
    seen = collect(svc)
    svc.start()
    try:
        assert wait_for(lambda: svc.status().laps_recorded == 2)
    finally:
        svc.stop()
    assert [l["lap"] for l in laps] == [1, 2]
    assert "gravando" in [s.state for s in seen]
    assert svc.status().session_id is not None
    versions = [s.version for s in seen]
    assert versions == sorted(versions) and versions[-1] > versions[0]
    assert svc.status().samples == 21
    assert tel.closed


def test_service_reports_no_game_and_reconnects(tmp_path):
    calls = []

    def open_telemetry():
        calls.append(1)
        return None if len(calls) <= 2 else FakeTel(two_laps())

    svc = make(tmp_path, open_telemetry)
    seen = collect(svc)
    svc.start()
    try:
        assert wait_for(lambda: svc.status().laps_recorded == 2)
    finally:
        svc.stop()
    states = [s.state for s in seen]
    assert "sem_jogo" in states and "gravando" in states
    assert states.index("sem_jogo") < states.index("gravando")


def test_service_waits_for_car(tmp_path):
    svc = make(tmp_path, lambda: FakeTel([None, None]))
    svc.start()
    try:
        assert wait_for(lambda: svc.status().state == "aguardando_carro")
    finally:
        svc.stop()
    assert svc.status().error is None


def test_service_survives_game_closing(tmp_path):
    first = FakeTel(lap_script(1, 0.0, 5) + [OSError("memória compartilhada fechada")])
    second = FakeTel(two_laps())
    tels = [first, second]
    svc = make(tmp_path, lambda: tels.pop(0) if tels else None)
    seen = collect(svc)
    svc.start()
    try:
        assert wait_for(lambda: first.closed and svc.status().laps_recorded == 2)
    finally:
        svc.stop()
    dirs = sorted(p for p in (tmp_path / "rec").iterdir() if p.is_dir())
    assert len(dirs) == 2
    for d in dirs:
        json.loads((d / "session.json").read_text("utf-8"))
    states = [s.state for s in seen]
    assert states.index("gravando") < states.index("sem_jogo")
    assert [json.loads((d / "session.json").read_text("utf-8"))["laps"] != [] for d in dirs] == [True, True]


def test_stop_joins_thread_and_closes_session(tmp_path):
    svc = make(tmp_path, lambda: FakeTel(two_laps()))
    svc.start()
    assert wait_for(lambda: svc.status().laps_recorded == 2)
    svc.stop()
    assert not [t for t in threading.enumerate() if t.name == "recording-service"]
    (d,) = [p for p in (tmp_path / "rec").iterdir() if p.is_dir()]
    assert len(json.loads((d / "session.json").read_text("utf-8"))["laps"]) >= 2
    assert svc.status().state == "parado"


def test_subscribe_notifies_and_unsubscribes(tmp_path):
    svc = make(tmp_path, lambda: None)
    seen = []
    unsub = svc.subscribe(seen.append)
    svc.start()
    assert wait_for(lambda: any(s.state == "sem_jogo" for s in seen))
    unsub()
    n = len(seen)
    svc.stop()
    assert len(seen) == n


def test_unexpected_error_is_reported_and_service_keeps_running(tmp_path):
    def boom():
        raise RuntimeError("falha ao abrir")

    svc = make(tmp_path, boom)
    svc.start()
    try:
        assert wait_for(lambda: svc.status().state == "sem_jogo")
        assert svc.status().error is None  # abrir e falhar equivale a jogo fechado
        assert [t for t in threading.enumerate() if t.name == "recording-service"]
    finally:
        svc.stop()
