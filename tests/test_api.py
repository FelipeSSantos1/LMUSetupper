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


def test_session_says_which_setup_calibration_uses(api):
    assert api.session(SID)["calibration"] == {"setup": LABEL, "laps": 2, "error": None}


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


# ---------- IA: modo ia, chaves e teste de conexão ----------

from lmu_setup_coach.core.llm.base import ProviderError  # noqa: E402
from lmu_setup_coach.core.llm.keys import KeyStore  # noqa: E402
from tests.core.llm.test_keys import FakeBackend  # noqa: E402

def _mark_under(api):
    # só understeer: "mais rotação" em C1 entrada e C3 meio (front_arb -1 não contraria nada)
    api.set_feeling(SID, 1, 1, "entrada", "understeer")
    api.set_feeling(SID, 1, 3, "meio", "understeer")


GOOD_AI = json.dumps({"changes": [{"param": "front_arb", "delta": -1, "reason": "C3 meio: understeer", "corners": ["C3 meio"]}]})


class Provider:
    id = "falso"

    def __init__(self, *script):
        self.script = list(script)
        self.calls = 0

    def complete(self, system, user):
        self.calls += 1
        item = self.script.pop(0) if self.script else GOOD_AI
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def ai(env):  # noqa: F811
    session, app, settings, setups = env
    app.mkdir(exist_ok=True)
    (app / "settings.json").write_text(json.dumps({"setups_root": settings.setups_root}), "utf-8")
    box = {"provider": Provider(), "keys": KeyStore(FakeBackend())}
    api = CoachApi(app_dir=app, recordings_dir=session.parent, service=None, keys=box["keys"],
                   provider_factory=lambda s, k: box["provider"])
    box["api"] = api
    return box


def test_suggest_ia_uses_ai_proposals_and_marks_origin(ai):
    api = ai["api"]
    _mark_under(api)
    out = api.suggest(SID, mode="ia")
    assert out["origin"] == "ia", out["ai_note"]
    assert out["ai_note"] is None and out["provider"]
    assert [p["label"] for p in out["proposals"]] == ["Barra estabilizadora dianteira"]
    assert out["proposals"][0]["clicks"] == 1 and out["proposals"][0]["corners"] == ["C3 meio"]
    assert api.suggest(SID)["origin"] == "regras"  # o modo padrão continua sendo as regras


def test_suggest_ia_falls_back_with_note_when_provider_fails(ai):
    api = ai["api"]
    _mark_under(api)
    ai["provider"] = Provider(ProviderError("DeepSeek: limite de uso atingido (429)."))
    out = api.suggest(SID, mode="ia")
    assert out["origin"] == "regras" and "429" in out["ai_note"]
    assert [p["label"] for p in out["proposals"]] == [p["label"] for p in api.suggest(SID)["proposals"]]


def test_suggest_ia_without_key_falls_back_with_note(env):  # noqa: F811
    session, app, settings, _ = env
    app.mkdir(exist_ok=True)
    (app / "settings.json").write_text(json.dumps({"setups_root": settings.setups_root, "ai_provider": "deepseek"}), "utf-8")
    api = CoachApi(app_dir=app, recordings_dir=session.parent, service=None, keys=KeyStore(FakeBackend()))
    _mark_under(api)
    out = api.suggest(SID, mode="ia")
    assert out["origin"] == "regras" and "chave" in out["ai_note"] and "DeepSeek" in out["ai_note"]


def test_save_after_ia_writes_ai_changes_with_origin_ia(ai):
    api = ai["api"]
    _mark_under(api)
    out = api.suggest(SID, mode="ia")
    saved = api.save_suggestion(out["id"], [0])
    folder = _setups(api)
    meta = json.loads((folder / f"{saved['name']}.json").read_text("utf-8"))
    assert [c["origin"] for c in meta["changes"]] == ["ia"]
    base = read_svm(folder / f"{LABEL}.svm")
    new = read_svm(folder / f"{saved['name']}.svm")
    assert new.get("SUSPENSION", "FrontAntiSway").index == base.get("SUSPENSION", "FrontAntiSway").index - 1
    assert new.get("CONTROLS", "RearBrake").index == base.get("CONTROLS", "RearBrake").index


def test_suggest_mode_unknown_is_422(ai):
    with pytest.raises(ApiError) as e:
        ai["api"].suggest(SID, mode="magia")
    assert e.value.status == 422


def test_ai_status_never_contains_the_key(ai):
    api = ai["api"]
    api.put_ai_key("deepseek", "sk-segredo")
    st = api.ai_status()
    assert "sk-segredo" not in json.dumps(st) and "sk-segredo" not in json.dumps(api.get_settings())
    ds = next(p for p in st["providers"] if p["id"] == "deepseek")
    assert ds["has_key"] is True and ds["needs_key"] is True and ds["privacy"]
    assert next(p for p in st["providers"] if p["id"] == "gemini")["has_key"] is False
    assert st["provider"] == "claude_cli" and st["timeout_s"] == 120
    assert "sk-segredo" not in (api._app_dir / "settings.json").read_text("utf-8")


def test_put_ai_key_empty_deletes(ai):
    api = ai["api"]
    api.put_ai_key("gemini", "k")
    out = api.put_ai_key("gemini", "")
    assert next(p for p in out["providers"] if p["id"] == "gemini")["has_key"] is False


@pytest.mark.parametrize("provider,key", [("x", "k"), ("claude_cli", "k"), ("gemini", 5), (None, "k")])
def test_put_ai_key_rejects_bad_input(ai, provider, key):
    with pytest.raises(ApiError) as e:
        ai["api"].put_ai_key(provider, key)
    assert e.value.status == 422


def test_test_ai_reports_ok_and_error_as_messages(ai):
    api = ai["api"]
    ok = api.test_ai()
    assert ok["ok"] is True and ok["message"]
    ai["provider"] = Provider(ProviderError("Claude CLI não encontrado."))
    bad = api.test_ai()
    assert bad == {"ok": False, "message": "Claude CLI não encontrado."}


def test_put_settings_validates_ai_fields(ai):
    api = ai["api"]
    out = api.put_settings({"ai_provider": "gemini", "ai_model": "", "ai_timeout_s": 60})
    assert (out["ai_provider"], out["ai_model"], out["ai_timeout_s"]) == ("gemini", "", 60)
    for bad in ({"ai_provider": "x"}, {"ai_timeout_s": 5}, {"ai_timeout_s": 601}, {"ai_timeout_s": "60"},
                {"ai_model": 5}, {"ai_model": "x" * 101}, {"ai_provider": ""}):
        with pytest.raises(ApiError) as e:
            api.put_settings(bad)
        assert e.value.status == 422, bad


def test_ia_call_does_not_hold_the_write_lock(ai):
    import threading
    import time

    api = ai["api"]
    _mark_under(api)
    started, release = threading.Event(), threading.Event()

    class Slow(Provider):
        def complete(self, system, user):
            started.set()
            release.wait(5)
            return GOOD_AI

    ai["provider"] = Slow()
    t = threading.Thread(target=lambda: api.suggest(SID, mode="ia"))
    t.start()
    assert started.wait(5)
    t0 = time.monotonic()
    api.set_feeling(SID, 1, 5, "entrada", "understeer")  # não pode esperar a IA
    assert time.monotonic() - t0 < 1.0
    release.set()
    t.join(5)


def test_vault_failure_in_suggest_ia_falls_back_instead_of_500(env):  # noqa: F811
    session, app, settings, _ = env
    app.mkdir(exist_ok=True)
    (app / "settings.json").write_text(json.dumps({"setups_root": settings.setups_root, "ai_provider": "deepseek"}), "utf-8")

    class Broken:
        def get_password(self, service, name):
            raise RuntimeError("vault down")

    api = CoachApi(app_dir=app, recordings_dir=session.parent, service=None, keys=KeyStore(Broken()))
    _mark_under(api)
    out = api.suggest(SID, mode="ia")
    assert out["origin"] == "regras" and "cofre" in out["ai_note"]
    assert out["proposals"]


def test_ia_is_not_called_when_there_is_nothing_to_change(env):  # noqa: F811
    from lmu_setup_coach.core.neutral_zone import NeutralZone, zone_path
    from tests.core.test_session_analysis import TRACK

    session, app, settings, _ = env
    app.mkdir(exist_ok=True)
    car = "Chevrolet Corvette Z06 LMGT3."
    NeutralZone(car, TRACK, 0.5, 5.0, LABEL, 2).save(zone_path(app, car, TRACK))
    (app / "settings.json").write_text(json.dumps(
        {"setups_root": settings.setups_root, "floor_min_mm": 0.0, "wheelspin_max": 1.0,
         "kerb_vert_max": 99.0, "kerb_vel_max": 99.0}), "utf-8")
    provider = Provider()
    api = CoachApi(app_dir=app, recordings_dir=session.parent, service=None, keys=KeyStore(FakeBackend()),
                   provider_factory=lambda s, k: provider)
    out = api.suggest(SID, mode="ia")
    assert out["nothing_to_change"] is True and provider.calls == 0
    assert out["origin"] == "regras" and out["ai_note"] is None


def test_ai_model_name_is_restricted(ai):
    api = ai["api"]
    assert api.put_settings({"ai_model": "deepseek-v3.2:free"})["ai_model"] == "deepseek-v3.2:free"
    for bad in ("x & calc", "a|b", 'a"b', "a\nb", "<x>", "a b"):
        with pytest.raises(ApiError) as e:
            api.put_settings({"ai_model": bad})
        assert e.value.status == 422, bad


def test_put_settings_validates_compare_fields(api):
    out = api.put_settings({"compare_min_laps": 6, "compare_std_drop_frac": 0.2, "compare_tol_fuel_l": 5})
    assert (out["compare_min_laps"], out["compare_std_drop_frac"], out["compare_tol_fuel_l"]) == (6, 0.2, 5.0)
    for bad in ({"compare_min_laps": 1}, {"compare_min_laps": 51}, {"compare_min_laps": 4.5},
                {"compare_std_drop_frac": 0}, {"compare_std_drop_frac": 1.5}, {"compare_tol_track_c": -1},
                {"compare_tol_press_kpa": 0}):
        with pytest.raises(ApiError) as e:
            api.put_settings(bad)
        assert _status(e) == 422, bad


# --- versões e comparação (Plano 6) ------------------------------------------


@pytest.fixture
def vapi(tmp_path):
    import gzip
    import shutil as _sh

    from tests.core.test_compare import _session_with
    from tests.core.test_versions import LABEL as VLABEL, TRACK as VTRACK, lap as vlap, write_session

    csv = tmp_path / "lap.csv"
    with gzip.open(Path(__file__).parent / "fixtures" / "wg_lap.csv.gz", "rb") as s, open(csv, "wb") as t:
        _sh.copyfileobj(s, t)
    rec, app, setups = tmp_path / "rec", tmp_path / "app", tmp_path / "setups"
    (setups / VTRACK).mkdir(parents=True)
    _sh.copyfile(Path(__file__).parent / "fixtures" / "wg_loaded.svm", setups / VTRACK / f"{VLABEL}.svm")
    app.mkdir()
    (app / "settings.json").write_text(json.dumps({"setups_root": str(setups)}), "utf-8")
    _session_with(rec, "20261211_100000_a", "s1", VLABEL, [107.0, 108.0, 109.0, 110.0], csv)
    _session_with(rec, "20261212_100000_b", "s2", f"{VLABEL}_V2", [107.5, 107.6, 107.7, 107.6], csv)
    from lmu_setup_coach.core.svm import read_svm

    values = {f"{x.section}.{x.key}": x.index for x in read_svm(setups / VTRACK / f"{VLABEL}.svm").settings()}
    values["SUSPENSION.FrontAntiSway"] += 1
    write_session(rec, "20261213_100000_c", [vlap(1, "u1", None), vlap(2, "u1", None)], setups={"u1": values})
    return CoachApi(app_dir=app, recordings_dir=rec, service=None), setups / VTRACK


def test_versions_lists_named_and_unnamed(vapi):
    api, _ = vapi
    out = api.versions("20261213_100000_c")
    by_id = {v["setup_id"]: v for v in out["versions"]}
    assert by_id["s1"]["named"] and by_id["s1"]["valid_laps"] == 4 and by_id["s1"]["best_lap"] == 107.0
    assert by_id["s2"]["previous_id"] == "s1"
    assert by_id["s1"]["previous_id"] is None
    assert by_id["u1"]["named"] is False and by_id["u1"]["label"] is None


def test_compare_returns_verdict(vapi):
    api, _ = vapi
    out = api.compare("20261213_100000_c", "s1", "s2")
    assert out["verdict"] == "melhor" and out["old_label"].endswith("1.5.0")
    assert out["old"]["laps"] == 4 and out["new"]["laps"] == 4
    json.dumps(out, allow_nan=False)  # tudo serializável


def test_compare_same_version_is_400_and_unnamed_is_422(vapi):
    api, _ = vapi
    with pytest.raises(ApiError) as e:
        api.compare("20261213_100000_c", "s1", "s1")
    assert _status(e) == 400
    with pytest.raises(ApiError) as e:
        api.compare("20261213_100000_c", "s1", "u1")
    assert _status(e) == 422 and "sem nome" in e.value.message
    with pytest.raises(ApiError) as e:
        api.compare("20261213_100000_c", "s1", 5)
    assert _status(e) == 400


def test_save_unnamed_writes_only_in_setups_root(vapi):
    api, track_dir = vapi
    rec_before = sorted(p.name for p in api._recordings.rglob("*"))
    out = api.save_unnamed("20261213_100000_c", "u1")
    assert out["name"] == "FSS Corvette 1.5.0_V3"  # as gravações já usam o número 2 (sem arquivo em disco)
    assert (track_dir / f"{out['name']}.svm").exists()
    assert sorted(p.name for p in api._recordings.rglob("*")) == rec_before


def test_save_unnamed_named_version_is_409(vapi):
    api, track_dir = vapi
    before = sorted(p.name for p in track_dir.iterdir())
    with pytest.raises(ApiError) as e:
        api.save_unnamed("20261213_100000_c", "s1")
    assert _status(e) == 409
    with pytest.raises(ApiError) as e:
        api.save_unnamed("20261213_100000_c", "nao_existe")
    assert _status(e) == 409
    assert sorted(p.name for p in track_dir.iterdir()) == before


def test_exclude_lap_hides_it_and_can_be_restored(api):
    before = {l["lap"]: l for l in api.session(SID)["laps"]}
    assert before[1]["valid"] is True and before[1]["excluded"] is False
    out = api.set_lap_excluded(SID, 1, True)
    assert out == {"lap": 1, "excluded": True}
    after = {l["lap"]: l for l in api.session(SID)["laps"]}
    assert after[1]["valid"] is False and after[1]["excluded"] is True
    assert after[1]["invalid_reason"] == "excluída por você"
    assert api.set_lap_excluded(SID, 1, False) == {"lap": 1, "excluded": False}
    assert {l["lap"]: l for l in api.session(SID)["laps"]}[1]["valid"] is True


def test_exclude_lap_validates(api):
    for args, status in [((99, True), 404), ((1, "sim"), 422), ((1, None), 422), (("1", True), 422)]:
        with pytest.raises(ApiError) as e:
            api.set_lap_excluded(SID, *args)
        assert _status(e) == status
    with pytest.raises(ApiError) as e:
        api.set_lap_excluded("nao-existe", 1, True)
    assert _status(e) == 404


def test_overview_reports_why_a_lap_is_invalid(api):
    laps = {l["lap"]: l for l in api.session(SID)["laps"]}
    assert all("invalid_reason" in l and "excluded" in l for l in laps.values())


def test_virtual_lap_endpoint(api):
    v = api.virtual(SID)
    assert v["virtual"] is True and len(v["laps"]) >= 2 and v["corners"]
    assert all("votes" in c["phases"]["meio"] for c in v["corners"])


def test_virtual_lap_ignores_excluded_laps_and_needs_two(api):
    laps = api.virtual(SID)["laps"]
    for n in laps[1:]:
        api.set_lap_excluded(SID, n, True)
    with pytest.raises(ApiError) as e:
        api.virtual(SID)
    assert _status(e) == 422
    api.set_lap_excluded(SID, laps[1], False)
    assert api.virtual(SID)["laps"] == laps[:2]


def test_virtual_lap_unknown_session_is_404(api):
    with pytest.raises(ApiError) as e:
        api.virtual("nao-existe")
    assert _status(e) == 404


def test_set_feeling_accepts_neutro(api):
    out = api.set_feeling(SID, 1, 7, "entrada", "neutro")
    assert out["7"]["entrada"] == "neutro"
    assert api.set_feeling(SID, 1, 7, "entrada", None).get("7", {}) == {}


def test_versions_report_excluded_laps(vapi):
    from lmu_setup_coach.core.session_meta import set_excluded

    api, _ = vapi
    set_excluded(api._recordings / "20261211_100000_a", 1, True)
    by_id = {v["setup_id"]: v for v in api.versions("20261213_100000_c")["versions"]}
    assert by_id["s1"]["valid_laps"] == 3 and by_id["s1"]["excluded_laps"] == 1
    assert by_id["s2"]["excluded_laps"] == 0


def test_put_settings_validates_kerb_fields(api):
    out = api.put_settings({"kerb_vert_max": 4.0, "kerb_vel_max": 0.25, "kerb_min_laps": 3,
                            "kerb_calm_factor": 0.5, "opportunity_margin_mm": 8, "compare_kerb_tol_frac": 0.1})
    assert (out["kerb_vert_max"], out["kerb_min_laps"], out["opportunity_margin_mm"]) == (4.0, 3, 8.0)
    for bad in ({"kerb_vert_max": 0}, {"kerb_vel_max": -1}, {"kerb_min_laps": 0}, {"kerb_min_laps": 2.5},
                {"kerb_calm_factor": 0}, {"kerb_calm_factor": 1.5}, {"opportunity_margin_mm": 0},
                {"compare_kerb_tol_frac": 0}, {"compare_kerb_tol_frac": 2}):
        with pytest.raises(ApiError) as e:
            api.put_settings(bad)
        assert _status(e) == 422, bad


# --- zebras e oportunidades (Plano 7) -------------------------------------------


def _calm(api):
    api.put_settings({"kerb_vert_max": 99.0, "kerb_vel_max": 99.0})


def test_suggest_payload_has_opportunities_margins_and_kerb(api):
    _calm(api)
    out = api.suggest(SID)
    json.dumps(out, allow_nan=False)
    assert out["opportunities"], out
    assert [o["index"] for o in out["opportunities"]] == list(
        range(len(out["proposals"]), len(out["proposals"]) + len(out["opportunities"])))
    assert {o["category"] for o in out["opportunities"]} == {"oportunidade"}
    m = out["margins"]
    assert set(m) == {"front_mm", "rear_mm", "floor_min_mm", "needed_mm"} and m["needed_mm"] == m["floor_min_mm"] + 6.0
    assert out["kerb"] and {"corner", "axle", "vel", "vert", "laps", "strong"} <= set(out["kerb"][0])


def test_save_suggestion_accepts_an_opportunity(api):
    _calm(api)
    out = api.suggest(SID)
    opp = out["opportunities"][0]
    saved = api.save_suggestion(out["id"], [opp["index"]])
    new = read_svm(_setups(api) / f"{saved['name']}.svm")
    for c in opp["changes"]:
        assert new.get(c["section"], c["key"]).index == c["new_index"]


def test_save_suggestion_refuses_more_than_max_changes_with_a_clear_message(api):
    _calm(api)
    api.put_settings({"max_changes": 1})
    _mark_under(api)  # a mola traseira mais dura (mais rotação no meio) não contraria o understeer sentido
    out = api.suggest(SID)
    assert out["proposals"] and out["opportunities"]
    with pytest.raises(ApiError) as e:
        api.save_suggestion(out["id"], [0, out["opportunities"][0]["index"]])  # 1 proposta + 1 oportunidade
    assert _status(e) == 400 and "mudanças (máximo" in e.value.message
    assert _versions(api) == []


def test_suggest_payload_never_leaks_nan(api, monkeypatch):
    import lmu_setup_coach.api as mod

    real = mod.suggest_for_session

    def with_nan(*a, **k):
        r = real(*a, **k)
        r.kerb[0]["vel"] = float("nan")
        r.margins["front"] = float("nan")
        return r

    monkeypatch.setattr(mod, "suggest_for_session", with_nan)
    out = api.suggest(SID)
    json.dumps(out, allow_nan=False)
    assert out["kerb"][0]["vel"] is None and out["margins"]["front_mm"] is None


def test_lap_and_virtual_carry_kerb_and_its_limits(api):
    lap = api.lap(SID, api.virtual(SID)["laps"][0])
    assert lap["kerb_limits"] == {"vel": 0.20, "vert": 3.5}
    assert all(set(c["kerb"]) == {"front", "rear"} for c in lap["corners"])
    v = api.virtual(SID)
    assert v["kerb_limits"]["vert"] == 3.5 and all(set(c["kerb"]) == {"front", "rear"} for c in v["corners"])
    json.dumps([lap, v], allow_nan=False)


def test_compare_returns_kerb_checks_and_they_serialize(vapi):
    api, setups = vapi
    from lmu_setup_coach.core.kerb import kerb_by_corner  # noqa: F401

    intents = [{"corner": n, "phase": "zebra", "kind": k} for n in range(1, 14)
               for k in ("zebra_dianteira", "zebra_traseira")]
    (setups / "FSS Corvette 1.5.0_V2.json").write_text(json.dumps({"intents": intents}), "utf-8")
    out = api.compare("20261213_100000_c", "s1", "s2")
    json.dumps(out, allow_nan=False)
    assert out["verdict"] == "melhor"  # a zebra nunca muda o veredito
    checks = out["kerb_checks"]
    assert checks and {"corner", "axle", "old_vert", "new_vert", "ok"} <= set(checks[0])
    assert any(k["ok"] is True for k in checks)  # mesma volta nos dois lados: a zebra ficou igual


def test_compare_without_kerb_intents_has_an_empty_list(vapi):
    api, _ = vapi
    assert api.compare("20261213_100000_c", "s1", "s2")["kerb_checks"] == []


def test_save_suggestion_refuses_a_proposal_and_an_opportunity_on_the_same_key(api):
    _calm(api)
    _mark_under(api)
    out = api.suggest(SID)
    keys = lambda item: {(c["section"], c["key"]) for c in item["changes"]}  # noqa: E731
    both = [(p, o) for p in out["proposals"] for o in out["opportunities"] if keys(p) & keys(o)]
    assert not both, "a lista não deve oferecer uma oportunidade que colide com uma proposta"


def test_suggest_with_max_changes_one_does_not_break(api):
    _calm(api)
    api.put_settings({"max_changes": 1})
    out = api.suggest(SID)  # antes: 500 (RuntimeError)
    assert len(out["opportunities"]) <= 1


def test_ia_mode_recomputes_opportunities_so_they_never_collide_with_ai_proposals(ai):
    api = ai["api"]
    api.put_settings({"kerb_vert_max": 99.0, "kerb_vel_max": 99.0})
    _mark_under(api)
    rules = api.suggest(SID)
    assert any(o["label"] == "Mola traseira" for o in rules["opportunities"])
    spring = json.dumps({"changes": [{"param": "rear_spring", "delta": 1, "reason": "x", "corners": ["C3 meio"]}]})
    ai["provider"] = Provider(spring)
    out = api.suggest(SID, mode="ia")
    assert out["origin"] == "ia", out["ai_note"]
    assert [p["label"] for p in out["proposals"]] == ["Mola traseira"]
    assert all(o["label"] != "Mola traseira" for o in out["opportunities"])


def test_proposal_payload_has_signed_clicks_and_readable_values(api):
    _mark(api)
    out = api.suggest(SID)
    for p in out["proposals"]:
        assert p["delta"] in (-2, -1, 1, 2) and abs(p["delta"]) == p["clicks"]
        assert not p["new"].startswith("#") and p["new"] != p["old"], p


def test_set_feeling_accepts_unstable_only_on_the_zebra_phase(api):
    out = api.set_feeling(SID, 1, 5, "zebra", "instavel")
    assert out["5"]["zebra"] == "instavel"
    assert api.set_feeling(SID, 1, 5, "zebra", "neutro")["5"]["zebra"] == "neutro"
    assert api.set_feeling(SID, 1, 5, "zebra", None).get("5", {}) == {}
    for phase, feeling in (("zebra", "understeer"), ("meio", "instavel"), ("zebra", "oversteer")):
        with pytest.raises(ApiError) as e:
            api.set_feeling(SID, 1, 5, phase, feeling)
        assert _status(e) == 422


def test_lap_and_virtual_carry_the_zebra_feeling(api):
    laps = api.virtual(SID)["laps"]
    api.set_feeling(SID, laps[0], 5, "zebra", "instavel")
    corner = next(c for c in api.lap(SID, laps[0])["corners"] if c["n"] == 5)
    assert corner["zebra_feeling"] == "instavel"
    other = next(c for c in api.lap(SID, laps[1])["corners"] if c["n"] == 5)
    assert other["zebra_feeling"] is None
    v = next(c for c in api.virtual(SID)["corners"] if c["n"] == 5)
    assert v["zebra_feeling"] == "instavel"
    json.dumps([corner, v], allow_nan=False)


def test_unstable_mark_reaches_the_suggestions_as_a_zebra_problem(api):
    api.put_settings({"kerb_vert_max": 99.0, "kerb_vel_max": 99.0})  # sem zebra "forte" pelos dados
    laps = api.virtual(SID)["laps"]
    out0 = api.suggest(SID)
    kerb_corner = next((k["corner"] for k in out0["kerb"]), None)
    assert kerb_corner is not None
    api.set_feeling(SID, laps[0], kerb_corner, "zebra", "instavel")
    out = api.suggest(SID)
    text = json.dumps(out, ensure_ascii=False)
    # vira proposta (com o motivo "instável na zebra") ou, sem faixa do damper, "sem ajuste nesta rodada"
    assert "instável na zebra" in text or any(
        u["corner"] == kerb_corner and u["phase"] == "zebra" for u in out["unaddressed"]), out["unaddressed"]
    assert "instável na zebra" not in json.dumps(out0, ensure_ascii=False)  # antes da marca, nada disso


# ---------- chat com a IA ----------

import threading  # noqa: E402

from lmu_setup_coach.core.feelings import load_feelings  # noqa: E402


class ChatProvider:
    id = "falso"

    def __init__(self, *script):
        self.script = list(script)
        self.calls = []
        self.entered = threading.Event()
        self.release = None

    def complete(self, system, user, *, json_mode=True):
        assert json_mode is False  # o chat é texto livre: modo JSON quebra o DeepSeek (400)
        self.calls.append((system, user))
        self.entered.set()
        if self.release is not None:
            assert self.release.wait(10)
        item = self.script.pop(0) if self.script else "Certo."
        if isinstance(item, Exception):
            raise item
        return item


def _reply(text, actions=None):
    return text if actions is None else f"{text}\n```acoes\n{json.dumps({'actions': actions})}\n```"


def _valid_laps(api):
    return [l["lap"] for l in api.session(SID)["laps"] if l["valid"]]


FEEL = {"kind": "feeling", "corner": 3, "phase": "meio", "feeling": "oversteer"}
CHANGE = {"kind": "change", "param": "front_arb", "delta": -1, "reason": "C3 meio: understeer", "corners": ["C3 meio"]}


def _chat(ai, *script):
    ai["provider"] = ChatProvider(*script)
    return ai["api"], ai["provider"]


def test_chat_send_answers_and_stores_both_messages(ai):
    api, prov = _chat(ai, "A C3 está equilibrada.")
    out = api.chat_send(SID, "como está a C3?", lap=1)
    assert [m["role"] for m in out["messages"]] == ["user", "assistant"]
    assert out["messages"][1]["text"] == "A C3 está equilibrada." and out["error"] is None
    assert api.chat(SID)["messages"] == out["messages"]
    system, user = prov.calls[0]
    ctx = json.loads(user)
    assert ctx["question"] == "como está a C3?" and ctx["history"] == [] and ctx["context"]["open_lap"] == 1


def test_chat_send_parses_actions_into_pending_cards(ai):
    api, _ = _chat(ai, _reply("Vale tentar.", [FEEL, CHANGE]))
    out = api.chat_send(SID, "o que faço?", lap=_valid_laps(api)[0])
    acts = out["messages"][-1]["actions"]
    assert [(a["kind"], a["status"]) for a in acts] == [("feeling", "pendente"), ("change", "pendente")]
    assert acts[1]["args"]["label"] == "Barra estabilizadora dianteira" and acts[1]["args"]["delta"] == -1
    assert "acoes" not in out["messages"][-1]["text"]


def test_one_bad_action_does_not_drop_the_others(ai):
    bad = {**FEEL, "lap": 99}
    api, _ = _chat(ai, _reply("Ok.", [bad, CHANGE, {"kind": "voar"}]))
    acts = api.chat_send(SID, "x")["messages"][-1]["actions"]
    assert [a["status"] for a in acts] == ["recusada", "pendente", "recusada"]
    assert "volta" in acts[0]["error"] and acts[2]["error"]


def test_broken_actions_block_returns_text_and_note(ai):
    api, _ = _chat(ai, "Resposta.\n```acoes\n{quebrado\n```")
    out = api.chat_send(SID, "x")
    assert out["note"] == "não consegui ler as ações" and out["messages"][-1]["actions"] == []
    assert out["messages"][-1]["text"].startswith("Resposta.")


@pytest.mark.parametrize("text", ["", "   ", 5, None, "x" * 4001])
def test_chat_send_rejects_empty_and_too_long_text(ai, text):
    api, prov = _chat(ai)
    with pytest.raises(ApiError) as e:
        api.chat_send(SID, text)
    assert e.value.status == 422 and prov.calls == [] and api.chat(SID)["messages"] == []


def test_provider_failure_stores_error_and_retry_does_not_duplicate_the_question(ai):
    api, prov = _chat(ai, ProviderError("sem rede"))
    out = api.chat_send(SID, "pergunta")
    assert out["error"] == "sem rede" and [m["role"] for m in out["messages"]] == ["user", "error"]
    prov.script = ["Agora sim."]
    out = api.chat_send(SID, "ignorado", retry=True)
    assert [m["role"] for m in out["messages"]] == ["user", "assistant"] and out["error"] is None
    assert out["messages"][0]["text"] == "pergunta"
    assert json.loads(prov.calls[-1][1])["history"] == []
    with pytest.raises(ApiError) as e:
        api.chat_send(SID, "x", retry=True)  # não há erro para repetir
    assert e.value.status == 422


def test_error_text_never_contains_the_key_or_paths(ai):
    api, _ = _chat(ai, RuntimeError("sk-SEGREDO C:\\Users\\felip\\x.svm"))
    out = api.chat_send(SID, "x")
    assert "sk-SEGREDO" not in json.dumps(out) and "felip" not in json.dumps(out)
    assert out["error"]


def test_send_while_busy_is_409_and_new_chat_while_busy_is_409(ai):
    api, prov = _chat(ai, "Pronto.")
    prov.release = threading.Event()
    t = threading.Thread(target=lambda: api.chat_send(SID, "primeira"))
    t.start()
    assert prov.entered.wait(10)
    try:
        assert api.chat(SID)["busy"] is True
        for call in (lambda: api.chat_send(SID, "segunda"), lambda: api.chat_new(SID)):
            with pytest.raises(ApiError) as e:
                call()
            assert e.value.status == 409
    finally:
        prov.release.set()
        t.join(10)
    assert api.chat(SID)["busy"] is False and len(api.chat(SID)["messages"]) == 2


def _first_action(out, kind):
    msg = out["messages"][-1]
    return msg["id"], next(a["id"] for a in msg["actions"] if a["kind"] == kind)


def test_apply_feeling_marks_the_lap_and_is_idempotent(ai):
    api, _ = _chat(ai, _reply("Ok.", [FEEL]))
    lap = _valid_laps(api)[0]
    out = api.chat_send(SID, "x", lap=lap)
    mid, aid = _first_action(out, "feeling")
    res = api.chat_apply(SID, mid, aid)
    assert res["action"]["status"] == "confirmada"
    assert load_feelings(api._session_dir(SID))[lap][3]["meio"] == "oversteer"
    again = api.chat_apply(SID, mid, aid)
    assert again["action"]["status"] == "confirmada"
    assert api.chat(SID)["messages"][-1]["actions"][0]["status"] == "confirmada"


def test_apply_change_adds_to_the_chat_suggestion_and_saves_a_version(ai):
    api, _ = _chat(ai, _reply("Ok.", [CHANGE]))
    api.set_feeling(SID, 1, 3, "meio", "understeer")
    out = api.chat_send(SID, "x")
    mid, aid = _first_action(out, "change")
    res = api.chat_apply(SID, mid, aid)
    sug = res["suggestion"]
    assert sug["origin"] == "chat" and [p["label"] for p in sug["proposals"]] == ["Barra estabilizadora dianteira"]
    saved = api.save_suggestion(sug["id"], [0])
    assert saved["name"].endswith("_V2") and _versions(api)
    meta = json.loads((_setups(api) / f"{saved['name']}.json").read_text("utf-8"))
    assert {c["origin"] for c in meta["changes"]} == {"chat"}


def test_apply_beyond_max_changes_is_422_and_stays_pending(ai):
    api, _ = _chat(ai)
    api.put_settings({"max_changes": 1})
    other = {"kind": "change", "param": "rear_arb", "delta": 1, "reason": "x", "corners": ["C3 meio"]}
    api.set_feeling(SID, 1, 3, "meio", "understeer")
    ai["provider"].script = [_reply("Ok.", [CHANGE, other])]
    out = api.chat_send(SID, "x")
    msg = out["messages"][-1]
    ids = [a["id"] for a in msg["actions"] if a["status"] == "pendente"]
    api.chat_apply(SID, msg["id"], ids[0])
    with pytest.raises(ApiError) as e:
        api.chat_apply(SID, msg["id"], ids[1])
    assert e.value.status == 422
    assert api.chat(SID)["messages"][-1]["actions"][1]["status"] == "pendente"


def test_apply_refused_action_is_409_and_unknown_is_404(ai):
    api, _ = _chat(ai, _reply("Ok.", [{**FEEL, "lap": 99}]))
    out = api.chat_send(SID, "x")
    mid, aid = _first_action(out, "feeling")
    for args, status in (((mid, aid), 409), (("nada", aid), 404), ((mid, "zz"), 404)):
        with pytest.raises(ApiError) as e:
            api.chat_apply(SID, *args)
        assert e.value.status == status


def test_chat_new_archives_and_starts_clean_for_the_ai(ai):
    api, prov = _chat(ai, "Primeira.", "Segunda.")
    api.chat_send(SID, "antes")
    out = api.chat_new(SID)
    assert out["messages"] == [] and len(out["archived"]) == 1 and out["archived"][0]["count"] == 2
    api.chat_send(SID, "depois")
    assert json.loads(prov.calls[-1][1])["history"] == []
    arch = api.chat_archive(SID, out["archived"][0]["id"])
    assert [m["text"] for m in arch["messages"]] == ["antes", "Primeira."]


def test_history_carries_the_previous_turns(ai):
    api, prov = _chat(ai, "Um.", "Dois.")
    api.chat_send(SID, "a")
    api.chat_send(SID, "b")
    assert json.loads(prov.calls[-1][1])["history"] == [{"role": "user", "text": "a"}, {"role": "assistant", "text": "Um."}]


def test_archive_read_and_delete_and_bad_ids_are_404(ai):
    api, _ = _chat(ai, "x")
    api.chat_send(SID, "a")
    aid = api.chat_new(SID)["archived"][0]["id"]
    for bad in ("../x", "chat_1", "nada"):
        for call in (lambda b=bad: api.chat_archive(SID, b), lambda b=bad: api.chat_archive_delete(SID, b)):
            with pytest.raises(ApiError) as e:
                call()
            assert e.value.status == 404
    assert api.chat_archive_delete(SID, aid)["archived"] == []


def test_chat_context_sent_to_the_provider_has_no_paths(ai):
    api, prov = _chat(ai, "x")
    api.chat_send(SID, "oi")
    text = prov.calls[0][1]
    for forbidden in ("\\", ".svm", "Users", "AppData", str(api._app_dir)):
        assert forbidden not in text, forbidden


def test_chat_works_without_setup_file_but_refuses_changes(ai, env):  # noqa: F811
    api, _ = _chat(ai, _reply("Ok.", [CHANGE, FEEL]))
    (_setups(api) / f"{LABEL}.svm").unlink()
    acts = api.chat_send(SID, "x")["messages"][-1]["actions"]
    assert [a["status"] for a in acts] == ["recusada", "pendente"] and "setup" in acts[0]["error"]


# ---------- achados da revisão final do chat ----------


def test_final_chat_change_with_no_rule_problem_can_still_be_saved(ai):
    api, _ = _chat(ai, _reply("Ok.", [{**CHANGE, "corners": []}]))
    for lap in _valid_laps(api):  # tudo marcado como bom: as regras não acham problema
        for corner in range(1, 30):
            for phase in ("entrada", "meio", "saida"):
                api.set_feeling(SID, lap, corner, phase, "neutro")
            api.set_feeling(SID, lap, corner, "zebra", "neutro")
    assert api.suggest(SID)["nothing_to_change"] is True
    out = api.chat_send(SID, "x")
    mid, aid = _first_action(out, "change")
    res = api.chat_apply(SID, mid, aid)
    assert res["suggestion"]["proposals"] and res["suggestion"]["nothing_to_change"] is False


def test_final_chat_list_survives_the_regular_suggestions_queue(ai):
    from lmu_setup_coach.api import KEEP_SUGGESTIONS

    api, _ = _chat(ai)
    other = {"kind": "change", "param": "rear_arb", "delta": 1, "reason": "x", "corners": ["C3 meio"]}
    api.set_feeling(SID, 1, 3, "meio", "understeer")
    ai["provider"].script = [_reply("Ok.", [CHANGE, other])]
    msg = api.chat_send(SID, "x")["messages"][-1]
    ids = [a["id"] for a in msg["actions"] if a["status"] == "pendente"]
    api.chat_apply(SID, msg["id"], ids[0])
    for _ in range(KEEP_SUGGESTIONS + 1):
        api.suggest(SID)
    res = api.chat_apply(SID, msg["id"], ids[1])
    assert len(res["suggestion"]["proposals"]) == 2


def test_final_block_only_reply_has_no_none_text(ai):
    api, _ = _chat(ai, f"```acoes\n{json.dumps({'actions': [FEEL]})}\n```")
    out = api.chat_send(SID, "x")
    assert "None" not in out["messages"][-1]["text"] and out["messages"][-1]["actions"]


def test_final_broken_block_without_text_is_shown_as_text_with_the_note(ai):
    api, _ = _chat(ai, "```acoes\n{quebrado\n```")
    out = api.chat_send(SID, "x")
    last = out["messages"][-1]
    assert last["role"] == "assistant" and out["note"] == "não consegui ler as ações" and "quebrado" in last["text"]


def test_final_feeling_confirmed_after_a_change_blocks_the_contrary_save(ai):
    api, _ = _chat(ai, _reply("Ok.", [CHANGE]))
    api.set_feeling(SID, 1, 3, "meio", "understeer")
    out = api.chat_send(SID, "x")
    mid, aid = _first_action(out, "change")
    sug = api.chat_apply(SID, mid, aid)["suggestion"]
    api.set_feeling(SID, 1, 3, "meio", "oversteer")  # a sensação mudou depois de a mudança entrar na lista
    with pytest.raises(ApiError) as e:
        api.save_suggestion(sug["id"], [0])
    assert e.value.status == 400 and "sensação" in str(e.value)


def test_lap_detail_carries_floor_min(api):
    assert api.lap(SID, 1)["floor_min_mm"] == pytest.approx(15.0)
    assert api.virtual(SID)["floor_min_mm"] == pytest.approx(15.0)


def _recording(sid, state="gravando"):
    class Svc:
        def status(self):
            from lmu_setup_coach.core.recording_service import RecorderStatus
            return RecorderStatus(state=state, session_id=sid)
    return Svc()


def test_delete_session_removes_it_from_the_list(api):
    out = api.delete_session(SID)
    assert out == {"sessions": []}
    assert api.sessions() == []
    with pytest.raises(ApiError) as e:
        api.session(SID)
    assert _status(e) == 404


def test_delete_unknown_or_bad_session_is_404(api):
    for sid in ("nao-existe", "..", "a/b", ".trash"):
        with pytest.raises(ApiError) as e:
            api.delete_session(sid)
        assert _status(e) == 404


def test_session_being_recorded_cannot_be_deleted(api):
    api._service = _recording(SID)
    with pytest.raises(ApiError) as e:
        api.delete_session(SID)
    assert _status(e) == 409
    assert [i["id"] for i in api.sessions()] == [SID]
    api._service = _recording(SID, state="sem_jogo")  # o jogo fechou: a sessão já terminou
    api.delete_session(SID)
    assert api.sessions() == []


def test_session_with_ai_answering_cannot_be_deleted(api):
    api._chat_busy.add(SID)
    with pytest.raises(ApiError) as e:
        api.delete_session(SID)
    assert _status(e) == 409
