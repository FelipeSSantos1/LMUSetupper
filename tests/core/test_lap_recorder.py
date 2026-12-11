import csv
import json

from types import SimpleNamespace

from lmu_setup_coach.core.lap_recorder import LapRecorder
from lmu_setup_coach.core.telemetry import Sample, SessionInfo

INFO = SessionInfo("Corvette #81", "Corvette Z06 GT3.R", "GT3", "Bahrain International Circuit")


def _s(t, lap, dist, in_pits=False):
    z4 = (0.0, 0.0, 0.0, 0.0)
    return Sample(t, lap, dist, False, in_pits, 0.0, 0.0, 50.0, 1.0, 0.0, 0.0,
                  z4, 0.05, 0.07, z4, 0.0, 0.0, 0.0, z4, 0.0, 0.0)


def _feed_lap(rec, lap, t0, in_pits_mid=False, start_dist=0.0):
    for i in range(10):
        rec.feed(INFO, _s(t0 + i * 0.5, lap, start_dist + i * 500.0, in_pits=in_pits_mid and i == 5))


def _session(tmp_path):
    (d,) = [p for p in tmp_path.iterdir() if p.is_dir()]
    return d, json.loads((d / "session.json").read_text("utf-8"))


def test_laps_written_and_timed(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0)
    _feed_lap(rec, 2, 100.0)
    _feed_lap(rec, 3, 200.0)
    d, sess = _session(tmp_path)
    assert (d / "lap_001.csv").exists() and (d / "lap_002.csv").exists()
    laps = {l["lap"]: l for l in sess["laps"]}
    assert laps[1]["complete"] and laps[1]["lap_time"] == 100.0
    rec.close()
    _, sess = _session(tmp_path)
    laps = {l["lap"]: l for l in sess["laps"]}
    assert laps[3]["complete"] is False and laps[3]["lap_time"] is None
    assert sess["vehicle_name"] == "Corvette #81"


def test_csv_expands_wheels(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0)
    rec.close()
    d, _ = _session(tmp_path)
    with open(d / "lap_001.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 10
    assert {"ride_height_fl", "ride_height_rr", "slip_angle_rl"} <= set(rows[0])


def test_pit_visit_marks_incomplete(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0)
    _feed_lap(rec, 2, 100.0, in_pits_mid=True)
    _feed_lap(rec, 3, 200.0)
    _, sess = _session(tmp_path)
    laps = {l["lap"]: l for l in sess["laps"]}
    assert laps[2]["complete"] is False


def test_recording_started_mid_lap_is_incomplete(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0, start_dist=2000.0)
    _feed_lap(rec, 2, 100.0)
    _, sess = _session(tmp_path)
    assert {l["lap"]: l for l in sess["laps"]}[1]["complete"] is False


def test_same_lap_number_after_garage_return_is_split(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0)
    for i in range(5):  # metade da volta 2
        rec.feed(INFO, _s(100.0 + i * 0.5, 2, i * 500.0))
    # foi para a garagem (sem amostras) e voltou 60 s depois, mesma volta 2, do início
    for i in range(10):
        rec.feed(INFO, _s(200.0 + i * 0.5, 2, i * 500.0))
    rec.feed(INFO, _s(300.0, 3, 0.0))
    d, sess = _session(tmp_path)
    lap2 = [l for l in sess["laps"] if l["lap"] == 2]
    assert len(lap2) == 2
    assert lap2[0]["complete"] is False
    assert lap2[1]["complete"] is True and lap2[1]["lap_time"] == 100.0
    assert (d / "lap_002_b.csv").exists()


def test_stale_lap_dist_at_line_does_not_split(tmp_path):
    # Dado real (Watkins Glen): o número da volta muda a ~100 Hz, mas lap_dist
    # (scoring) só a ~5 Hz — as primeiras amostras da volta nova ainda têm a
    # distância do fim da volta anterior.
    rec = LapRecorder(tmp_path)
    for i in range(10):
        rec.feed(INFO, _s(i * 0.5, 1, i * 500.0))
    rec.feed(INFO, _s(5.00, 1, 5446.3))
    rec.feed(INFO, _s(5.01, 2, 5446.3))  # cruzou a linha, distância atrasada
    rec.feed(INFO, _s(5.02, 2, 5446.3))
    for i in range(10):
        rec.feed(INFO, _s(5.3 + i * 0.5, 2, 16.1 + i * 600.0))  # ~5400 m: uma volta de verdade
    rec.feed(INFO, _s(110.0, 3, 0.0))
    d, sess = _session(tmp_path)
    lap2 = [l for l in sess["laps"] if l["lap"] == 2]
    assert len(lap2) == 1
    assert lap2[0]["complete"] is True
    assert abs(lap2[0]["lap_time"] - (110.0 - 5.01)) < 1e-9
    assert not (d / "lap_002_b.csv").exists()


def test_lap_dist_drop_in_same_lap_is_split(tmp_path):
    rec = LapRecorder(tmp_path)
    for i in range(5):
        rec.feed(INFO, _s(i * 0.5, 0, 1000.0 + i * 20.0))
    rec.feed(INFO, _s(2.5, 0, 5.0))  # reinício na mesma volta 0, sem lacuna de tempo
    rec.close()
    _, sess = _session(tmp_path)
    assert len(sess["laps"]) == 2


def test_lap_reset_never_overwrites(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0)
    _feed_lap(rec, 2, 100.0)
    _feed_lap(rec, 1, 200.0)  # sessão reiniciada
    rec.close()
    d, sess = _session(tmp_path)
    assert (d / "lap_001.csv").exists() and (d / "lap_001_b.csv").exists()
    lap2 = [l for l in sess["laps"] if l["lap"] == 2][0]
    assert lap2["complete"] is False
    assert len(sess["laps"]) == 3


def test_setup_at_lap_start_is_recorded(tmp_path):
    a = SimpleNamespace(setup_id="aaa", label="Setup A")
    b = SimpleNamespace(setup_id="bbb", label="Setup B")
    rec = LapRecorder(tmp_path)
    rec.set_setup(a)
    for i in range(10):
        rec.feed(INFO, _s(i * 0.5, 1, i * 500.0))
        if i == 5:
            rec.set_setup(b)
    _feed_lap(rec, 2, 100.0)
    rec.close()
    _, sess = _session(tmp_path)
    laps = {l["lap"]: l for l in sess["laps"]}
    assert (laps[1]["setup_id"], laps[1]["setup_label"]) == ("aaa", "Setup A")
    assert laps[2]["setup_id"] == "bbb"


def test_unknown_setup_is_none(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0)
    rec.close()
    _, sess = _session(tmp_path)
    assert sess["laps"][0]["setup_id"] is None and sess["laps"][0]["setup_label"] is None


def test_stale_lap_dist_updated_at_line_does_not_split(tmp_path):
    # Dado real (WG, 2ª gravação): o scoring atualizou entre a última amostra da
    # volta 4 (5438 m) e a primeira da volta 5 (5450 m, ainda do fim da volta).
    rec = LapRecorder(tmp_path)
    for i in range(10):
        rec.feed(INFO, _s(i * 0.5, 4, i * 540.0))
    rec.feed(INFO, _s(5.00, 4, 5438.2))
    rec.feed(INFO, _s(5.33, 5, 5450.7))  # cruzou a linha, distância ainda do fim
    for i in range(10):
        rec.feed(INFO, _s(5.64 + i * 0.5, 5, 21.2 + i * 600.0))
    rec.feed(INFO, _s(110.0, 6, 0.0))
    d, sess = _session(tmp_path)
    lap5 = [l for l in sess["laps"] if l["lap"] == 5]
    assert len(lap5) == 1
    assert lap5[0]["complete"] is True
    assert not (d / "lap_005_b.csv").exists()


def test_restart_late_in_lap_still_splits(tmp_path):
    # A tolerância vale só no começo da volta: um reinício depois disso continua dividindo.
    rec = LapRecorder(tmp_path)
    rec.feed(INFO, _s(0.0, 1, 5440.0))
    rec.feed(INFO, _s(0.1, 2, 5445.0))  # atrasada
    for i in range(10):
        rec.feed(INFO, _s(0.5 + i * 0.5, 2, 20.0 + i * 500.0))
    rec.feed(INFO, _s(5.6, 2, 3.0))  # reinício sem trocar o número da volta
    rec.close()
    _, sess = _session(tmp_path)
    assert len([l for l in sess["laps"] if l["lap"] == 2]) == 2


def test_setup_values_saved_per_setup_id(tmp_path):
    a = SimpleNamespace(setup_id="aaa", label="Setup A", values={("SUSPENSION", "FrontAntiSway"): 10})
    rec = LapRecorder(tmp_path)
    rec.set_setup(a)
    _feed_lap(rec, 1, 0.0)
    rec.close()
    _, sess = _session(tmp_path)
    assert sess["setups"] == {"aaa": {"SUSPENSION.FrontAntiSway": 10}}


def test_session_json_is_never_partial(tmp_path):
    import threading

    rec = LapRecorder(tmp_path)
    rec.feed(INFO, _s(0.0, 1, 0.0))
    rec._laps.extend({"lap": i, "file": f"lap_{i:03d}.csv", "complete": True, "invalid": False,
                      "lap_time": 100.0 + i, "setup_id": "x", "setup_label": "Base"} for i in range(200))
    path = next(p for p in tmp_path.iterdir() if p.is_dir()) / "session.json"
    bad: list[str] = []
    done = threading.Event()

    def reader():
        while not done.is_set():
            try:
                json.loads(path.read_text("utf-8"))
            except json.JSONDecodeError as e:
                bad.append(str(e))
            except OSError:
                pass  # Windows pode recusar a abertura durante a troca; só JSON pela metade importa

    t = threading.Thread(target=reader)
    t.start()
    try:
        for _ in range(300):
            rec._write_session()
    finally:
        done.set()
        t.join()
    assert bad == []
    assert len(json.loads(path.read_text("utf-8"))["laps"]) == 200
    assert not path.with_name("session.json.tmp").exists()


def test_session_id_property(tmp_path):
    rec = LapRecorder(tmp_path)
    assert rec.session_id is None
    rec.feed(INFO, _s(0.0, 1, 0.0))
    assert rec.session_id == next(p for p in tmp_path.iterdir() if p.is_dir()).name


def test_lap_ended_by_counter_after_few_meters_is_not_complete(tmp_path):
    # Dado real (WG): parou logo depois da linha e foi para a garagem; o jogo avançou o contador
    # de volta com o carro a 200 m da linha. Isso não é uma volta de 6,6 s.
    rec = LapRecorder(tmp_path)
    for i in range(10):
        rec.feed(INFO, _s(i * 0.5, 1, i * 500.0))
    rec.feed(INFO, _s(5.00, 1, 5446.3))
    rec.feed(INFO, _s(5.01, 2, 5446.3))  # cruzou a linha, distância atrasada
    for i in range(4):
        rec.feed(INFO, _s(5.3 + i * 1.5, 2, 16.1 + i * 60.0))  # anda ~200 m e para
    rec.feed(INFO, _s(11.6, 3, 196.0))  # o contador avançou na garagem
    _, sess = _session(tmp_path)
    lap2 = next(l for l in sess["laps"] if l["lap"] == 2)
    assert lap2["complete"] is False and lap2["lap_time"] is None
    lap1 = next(l for l in sess["laps"] if l["lap"] == 1)
    assert lap1["complete"] is True  # a volta inteira anterior continua valendo


def test_lap_far_shorter_than_the_longest_is_not_complete(tmp_path):
    rec = LapRecorder(tmp_path)
    _feed_lap(rec, 1, 0.0, start_dist=0.0)    # 4500 m
    _feed_lap(rec, 2, 100.0)                  # 4500 m, completa (termina em 3 abaixo)
    for i in range(4):                        # volta 3: 1500 m e o contador avança
        rec.feed(INFO, _s(200.0 + i * 1.0, 3, i * 500.0))
    rec.feed(INFO, _s(210.0, 4, 1500.0))
    _, sess = _session(tmp_path)
    laps = {l["lap"]: l for l in sess["laps"]}
    assert laps[2]["complete"] is True
    assert laps[3]["complete"] is False and laps[3]["lap_time"] is None


def _lap_with_surface(rec, lap, t0, off_from, off_to, wheels=(0, 1, 2, 3), code=2):
    """100 amostras a 20 Hz (4500 m); as de índice off_from..off_to ficam com as rodas dadas na superfície code."""
    from dataclasses import replace

    for i in range(100):
        s = _s(t0 + i * 0.05, lap, i * 45.0)
        if off_from <= i < off_to:
            surf = [0, 0, 0, 0]
            for w in wheels:
                surf[w] = code
            s = replace(s, surface=tuple(surf))
        rec.feed(INFO, s)


def _closed_lap(tmp_path, **kw):
    rec = LapRecorder(tmp_path)
    _lap_with_surface(rec, 1, 0.0, **kw)
    rec.feed(INFO, _s(100.0, 2, 0.0))
    _, sess = _session(tmp_path)
    return next(l for l in sess["laps"] if l["lap"] == 1)


def test_all_four_wheels_on_grass_invalidates_the_lap(tmp_path):
    lap = _closed_lap(tmp_path, off_from=40, off_to=60)  # 1,0 s com as 4 rodas na grama
    assert lap["complete"] is True and lap["invalid"] is True
    assert lap["invalid_reason"] == "corte de pista"


def test_a_blip_off_track_does_not_invalidate(tmp_path):
    lap = _closed_lap(tmp_path, off_from=40, off_to=43)  # 0,1 s
    assert lap["invalid"] is False and lap["invalid_reason"] is None


def test_two_wheels_on_grass_is_legal(tmp_path):
    lap = _closed_lap(tmp_path, off_from=10, off_to=90, wheels=(0, 2))
    assert lap["invalid"] is False


def test_rumble_strip_is_not_a_cut(tmp_path):
    lap = _closed_lap(tmp_path, off_from=40, off_to=60, code=5)
    assert lap["invalid"] is False


def test_gravel_and_dirt_count_as_off_track(tmp_path):
    assert _closed_lap(tmp_path / "a", off_from=40, off_to=60, code=4)["invalid"] is True
    assert _closed_lap(tmp_path / "b", off_from=40, off_to=60, code=3)["invalid"] is True


def test_game_invalidation_still_wins_and_says_so(tmp_path):
    from dataclasses import replace

    rec = LapRecorder(tmp_path)
    for i in range(100):
        s = _s(i * 0.05, 1, i * 45.0)
        rec.feed(INFO, replace(s, lap_invalid=True) if i == 50 else s)
    rec.feed(INFO, _s(100.0, 2, 0.0))
    _, sess = _session(tmp_path)
    lap = sess["laps"][0]
    assert lap["invalid"] is True and lap["invalid_reason"] == "invalidada pelo jogo"
