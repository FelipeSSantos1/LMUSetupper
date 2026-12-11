import json
from pathlib import Path

import pytest

from lmu_setup_coach.api import ApiError, CoachApi
from lmu_setup_coach.core.svm import read_svm
from tests.core.test_suggest import FIXT, LABEL, TRACK, env  # noqa: F401  (fixture)

SID = "sess"


@pytest.fixture
def api(env):  # noqa: F811
    session, app, settings, setups = env
    app.mkdir(exist_ok=True)
    (app / "settings.json").write_text(json.dumps({"setups_root": settings.setups_root}), "utf-8")
    return CoachApi(app_dir=app, recordings_dir=session.parent, service=None)


def _setups(api) -> Path:
    return Path(api.get_settings()["setups_root"]) / TRACK


def _versions(api) -> list[str]:
    return sorted(p.name for p in _setups(api).glob("*_V*.svm"))


def _status(exc: pytest.ExceptionInfo) -> int:
    return exc.value.status


def _mark(api):
    api.set_feeling(SID, 1, 1, "entrada", "understeer")  # -> balanço de freio
    api.set_feeling(SID, 1, 2, "saida", "oversteer")  # -> barra traseira / TC
    api.set_feeling(SID, 1, 3, "meio", "understeer")  # -> asa / barra dianteira


@pytest.mark.parametrize("sid", ["..", ".", "", "a/b", "a\\b", "C:\\x", "../sess", "nao-existe"])
def test_session_id_traversal_is_404(api, sid):
    for call in (lambda: api.session(sid), lambda: api.lap(sid, 1), lambda: api.suggest(sid)):
        with pytest.raises(ApiError) as e:
            call()
        assert _status(e) == 404


def test_sessions_and_overview(api):
    items = api.sessions()
    assert [i["id"] for i in items] == [SID]
    assert api.session(SID)["track"] == TRACK


def test_set_feeling_roundtrip(api):
    out = api.set_feeling(SID, 1, 5, "entrada", "understeer")
    assert out == {"5": {"entrada": "understeer"}}
    c5 = next(c for c in api.lap(SID, 1)["corners"] if c["n"] == 5)
    assert c5["phases"]["entrada"]["feeling"] == "understeer"
    assert api.set_feeling(SID, 1, 5, "entrada", None) == {}
    c5 = next(c for c in api.lap(SID, 1)["corners"] if c["n"] == 5)
    assert c5["phases"]["entrada"]["feeling"] is None


def test_set_feeling_validates(api):
    for args, status in [((1, 5, "xx", "understeer"), 422), ((1, 5, "entrada", "meh"), 422), ((99, 5, "entrada", "understeer"), 404)]:
        with pytest.raises(ApiError) as e:
            api.set_feeling(SID, *args)
        assert _status(e) == status


def test_calibrate_returns_zone(api):
    z = api.calibrate(SID)
    assert z["laps"] == 2 and "°" in z["text"] and z["low"] < z["high"]
    assert api.session(SID)["zone"]["text"] == z["text"]


def test_suggest_returns_serializable_proposals(api):
    _mark(api)
    out = api.suggest(SID)
    json.dumps(out, allow_nan=False)
    assert out["proposals"], out
    p = out["proposals"][0]
    assert {"index", "label", "old", "new", "clicks", "category", "reasons", "corners", "changes"} <= set(p)
    assert p["index"] == 0 and p["clicks"] in (1, 2) and p["reasons"]
    assert {"section", "key", "old_index", "new_index"} <= set(p["changes"][0])
    assert out["setup_label"] == LABEL and out["laps_used"] == 2 and out["id"]
    assert isinstance(out["quiet"], list) and isinstance(out["unaddressed"], list)


def test_suggest_base_must_be_plain_name(api):
    for base in ("../x", "a/b", "C:\\x.svm", "nao-existe"):
        with pytest.raises(ApiError) as e:
            api.suggest(SID, base=base)
        assert _status(e) in (404, 422)
    assert _versions(api) == []


def test_save_suggestion_writes_only_accepted(api):
    _mark(api)
    out = api.suggest(SID)
    assert len(out["proposals"]) >= 2, out["proposals"]
    keep = out["proposals"][1]
    saved = api.save_suggestion(out["id"], [1])
    assert saved["name"] == f"{LABEL}_V2"
    base = read_svm(_setups(api) / f"{LABEL}.svm")
    new = read_svm(_setups(api) / f"{LABEL}_V2.svm")
    changed = {
        (s, k) for (s, k) in {(c["section"], c["key"]) for p in out["proposals"] for c in p["changes"]}
        if new.get(s, k).index != base.get(s, k).index
    }
    assert changed == {(c["section"], c["key"]) for c in keep["changes"]}
    for c in keep["changes"]:
        assert new.get(c["section"], c["key"]).index == c["new_index"]


@pytest.mark.parametrize("accept", [[], [0, 0], [99], [-1], ["a"], [True], None, "0"])
def test_save_suggestion_rejects_bad_lists(api, accept):
    _mark(api)
    out = api.suggest(SID)
    with pytest.raises(ApiError) as e:
        api.save_suggestion(out["id"], accept)
    assert _status(e) == 400
    assert _versions(api) == []
    api.save_suggestion(out["id"], [0])  # a sugestão continua válida depois de um erro de seleção


def test_save_unknown_suggestion_is_404(api):
    with pytest.raises(ApiError) as e:
        api.save_suggestion("nao-existe", [0])
    assert _status(e) == 404
    assert _versions(api) == []


def test_save_suggestion_conflict_when_base_changed(api):
    _mark(api)
    out = api.suggest(SID)
    base = _setups(api) / f"{LABEL}.svm"
    base.write_text(base.read_text("utf-8").replace("RearBrakeSetting=30", "RearBrakeSetting=33"), "utf-8")
    with pytest.raises(ApiError) as e:
        api.save_suggestion(out["id"], [0])
    assert _status(e) == 409
    assert _versions(api) == []


def test_save_suggestion_twice_is_rejected(api):
    _mark(api)
    out = api.suggest(SID)
    api.save_suggestion(out["id"], [0])
    with pytest.raises(ApiError) as e:
        api.save_suggestion(out["id"], [0])
    assert _status(e) == 404
    assert len(_versions(api)) == 1


def test_settings_roundtrip_and_validation(api):
    app = api._app_dir
    path = app / "settings.json"
    raw = json.loads(path.read_text("utf-8"))
    raw["chave_futura"] = {"x": 1}
    path.write_text(json.dumps(raw), "utf-8")
    out = api.put_settings({"floor_min_mm": 12.5, "max_changes": 2})
    assert out["floor_min_mm"] == 12.5 and out["max_changes"] == 2
    saved = json.loads(path.read_text("utf-8"))
    assert saved["chave_futura"] == {"x": 1} and saved["floor_min_mm"] == 12.5
    before = path.read_text("utf-8")
    for bad in ({"max_changes": 4}, {"max_changes": 0}, {"floor_min_mm": "abc"}, {"wheelspin_max": 2},
                {"neutral_k": 0}, {"setups_root": str(app / "nao-existe")}, {"campo_novo": 1}, {"max_changes": True}):
        with pytest.raises(ApiError) as e:
            api.put_settings(bad)
        assert _status(e) == 422, bad
    assert path.read_text("utf-8") == before


def test_status_without_service(tmp_path):
    api = CoachApi(app_dir=tmp_path / "a", recordings_dir=tmp_path / "r", service=None)
    assert api.status()["state"] == "parado"
    assert api.sessions() == []


def test_subscribe_without_service_is_noop(tmp_path):
    api = CoachApi(app_dir=tmp_path / "a", recordings_dir=tmp_path / "r", service=None)
    unsub = api.subscribe(lambda st: None)
    unsub()


def test_subscribe_delivers_status_dicts(tmp_path):
    class Svc:
        def __init__(self):
            self.cbs = []

        def status(self):
            from lmu_setup_coach.core.recording_service import RecorderStatus
            return RecorderStatus()

        def subscribe(self, cb):
            self.cbs.append(cb)
            return lambda: self.cbs.remove(cb)

    from lmu_setup_coach.core.recording_service import RecorderStatus

    svc = Svc()
    api = CoachApi(app_dir=tmp_path / "a", recordings_dir=tmp_path / "r", service=svc)
    got = []
    unsub = api.subscribe(got.append)
    svc.cbs[0](RecorderStatus(state="gravando", laps_recorded=2))
    assert got == [{**api.status(), "state": "gravando", "laps_recorded": 2}]
    unsub()
    assert svc.cbs == []


def _meta_locked(monkeypatch, failures):
    """O gravador está trocando o session.json: as primeiras `failures` leituras dão PermissionError."""
    real = Path.read_text
    left = {"n": failures}

    def read_text(self, *a, **k):
        if self.name == "session.json" and left["n"] > 0:
            left["n"] -= 1
            raise PermissionError(13, "em uso")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", read_text)


@pytest.mark.parametrize("call", [
    lambda api: api.set_feeling(SID, 1, 5, "entrada", "understeer"),
    lambda api: api.suggest(SID),
    lambda api: api.calibrate(SID),
    lambda api: api.session(SID),
    lambda api: api.lap(SID, 1),
    lambda api: api.suggest(SID, base="FSS Corvette 1.5.0"),
])
def test_session_json_locked_is_503_never_500(api, monkeypatch, call):
    _meta_locked(monkeypatch, 10_000)
    with pytest.raises(ApiError) as e:
        call(api)
    assert e.value.status == 503


def test_session_json_briefly_locked_is_retried(api, monkeypatch):
    _meta_locked(monkeypatch, 2)
    assert api.set_feeling(SID, 1, 5, "entrada", "understeer") == {"5": {"entrada": "understeer"}}
    _meta_locked(monkeypatch, 2)
    assert api.suggest(SID)["proposals"] is not None


def test_concurrent_feelings_are_all_kept(api):
    from concurrent.futures import ThreadPoolExecutor

    for rnd in range(15):
        with ThreadPoolExecutor(3) as ex:
            futs = [ex.submit(api.set_feeling, SID, 1, c, "meio", "understeer" if rnd % 2 == 0 else "oversteer")
                    for c in (1, 2, 3)]
            for f in futs:
                f.result()  # nenhum 500 / PermissionError
        marks = {c["n"]: c["phases"]["meio"]["feeling"] for c in api.lap(SID, 1)["corners"] if c["n"] in (1, 2, 3)}
        want = "understeer" if rnd % 2 == 0 else "oversteer"
        assert marks == {1: want, 2: want, 3: want}, (rnd, marks)


def test_concurrent_settings_writes_do_not_fail(api):
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(4) as ex:
        futs = [ex.submit(api.put_settings, {"max_changes": 1 + i % 3}) for i in range(24)]
        for f in futs:
            f.result()
    assert api.get_settings()["max_changes"] in (1, 2, 3)


def test_double_save_of_same_suggestion_creates_one_version(api):
    from concurrent.futures import ThreadPoolExecutor

    _mark(api)
    sug = api.suggest(SID)
    assert sug["proposals"]
    before = _versions(api)
    with ThreadPoolExecutor(2) as ex:
        futs = [ex.submit(api.save_suggestion, sug["id"], [0]) for _ in range(2)]
        outcomes = []
        for f in futs:
            try:
                outcomes.append(f.result()["name"])
            except ApiError as e:
                outcomes.append(e.status)
    assert sum(isinstance(o, str) for o in outcomes) == 1, outcomes
    assert len(_versions(api)) == len(before) + 1


def test_bases_lists_setup_files_of_the_track(api):
    out = api.bases(SID)
    assert out["track"] == TRACK
    assert LABEL in out["files"] and all(not f.endswith(".svm") for f in out["files"])
    with pytest.raises(ApiError) as e:
        api.bases("nao-existe")
    assert e.value.status == 404


@pytest.mark.parametrize("raw", [
    "o setup das voltas não tem arquivo .svm identificado; use --base",
    "mais de um .svm tem os valores de 'X'; escolha com --base",
    "arquivo do setup não encontrado: C:\\x.svm; use --base",
    "voltas 3); o arquivo foi alterado depois ou é outro setup — use --base com o certo",
])
def test_suggest_errors_do_not_mention_the_cli_flag(api, monkeypatch, raw):
    def boom(*a, **k):
        raise ValueError(raw)

    monkeypatch.setattr("lmu_setup_coach.api.suggest_for_session", boom)
    with pytest.raises(ApiError) as e:
        api.suggest(SID)
    assert e.value.status == 422 and "--base" not in e.value.message and "base" in e.value.message


def test_cli_setups_override_is_used_by_the_api(env, tmp_path):
    session, app, settings, setups = env
    app.mkdir(exist_ok=True)
    (app / "settings.json").write_text(json.dumps({"setups_root": settings.setups_root}), "utf-8")
    other = tmp_path / "outra"
    other.mkdir()
    api2 = CoachApi(app_dir=app, recordings_dir=session.parent, service=None, setups_root=other)
    assert api2.get_settings()["setups_root"] == str(other)
    assert api2.bases(SID)["files"] == []


def test_changing_setups_root_asks_for_restart(env, tmp_path):
    class Svc:
        setups_root = Path("C:/em/uso")

        def status(self):
            from lmu_setup_coach.core.recording_service import RecorderStatus
            return RecorderStatus()

    session, app, settings, setups = env
    app.mkdir(exist_ok=True)
    api2 = CoachApi(app_dir=app, recordings_dir=session.parent, service=Svc())
    nova = tmp_path / "nova"
    nova.mkdir()
    out = api2.put_settings({"setups_root": str(nova)})
    assert out["restart_needed"] is True
    assert api2.put_settings({"max_changes": 2})["restart_needed"] is True  # continua diferente da pasta em uso
    Svc.setups_root = nova
    assert api2.put_settings({"max_changes": 2})["restart_needed"] is False


@pytest.mark.parametrize("bad", [{"isTrusted": True}, 5, ["x"], True])
def test_suggest_base_must_be_text(api, bad):
    with pytest.raises(ApiError) as e:
        api.suggest(SID, base=bad)
    assert e.value.status == 422
