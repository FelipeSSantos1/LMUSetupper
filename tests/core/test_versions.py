import json
import shutil
from pathlib import Path

import pytest

from lmu_setup_coach.core.svm import read_svm, render_with_changes
from lmu_setup_coach.core.versions import list_versions, save_unnamed_version
from tests.core.test_session_analysis import _add_short_old_lap, make_session

FIXT = Path(__file__).parent.parent / "fixtures"
CAR = "Chevrolet Corvette Z06 LMGT3."
TRACK = "Watkins Glen International"
LABEL = "FSS Corvette 1.5.0"


def lap(n, setup_id, label, valid=True, time=107.0, conditions=None):
    return {"lap": n, "file": f"lap_{n:03d}.csv", "complete": valid, "invalid": False,
            "lap_time": time if valid else None, "setup_id": setup_id, "setup_label": label,
            "conditions": conditions}


def write_session(root: Path, name: str, laps, setups=None, car=CAR, track=TRACK) -> Path:
    d = root / name
    d.mkdir(parents=True)
    meta = {"vehicle_name": "x", "vehicle_model": car, "vehicle_class": "GT3",
            "track_name": track, "laps": laps, "setups": setups or {}}
    (d / "session.json").write_text(json.dumps(meta), "utf-8")
    return d


def test_groups_laps_by_setup_across_sessions(tmp_path):
    write_session(tmp_path, "20261211_100000_a", [lap(1, "s1", LABEL), lap(2, "s1", LABEL, valid=False)])
    write_session(tmp_path, "20261212_100000_b", [lap(1, "s1", LABEL), lap(2, "s1", LABEL)])
    (v,) = list_versions(tmp_path, CAR, TRACK)
    assert v.setup_id == "s1" and v.label == LABEL and v.named and v.valid_laps == 3
    assert {(l.session, l.lap) for l in v.laps} == {("20261211_100000_a", 1), ("20261212_100000_b", 1),
                                                   ("20261212_100000_b", 2)}


def test_same_label_other_track_or_car_not_mixed(tmp_path):
    write_session(tmp_path, "20261211_100000_a", [lap(1, "s1", LABEL)])
    write_session(tmp_path, "20261211_110000_b", [lap(1, "s1", LABEL)], track="Bahrain International Circuit")
    write_session(tmp_path, "20261211_120000_c", [lap(1, "s1", LABEL)], car="Outro Carro")
    (v,) = list_versions(tmp_path, CAR, TRACK)
    assert v.valid_laps == 1


def test_number_and_lineage(tmp_path):
    write_session(tmp_path, "20261211_100000_a", [
        lap(1, "s3", f"{LABEL}_V3"), lap(2, "s1", LABEL), lap(3, "s2", f"{LABEL}_V2")])
    vs = list_versions(tmp_path, CAR, TRACK)
    assert [(v.lineage, v.number) for v in vs] == [(LABEL, 1), (LABEL, 2), (LABEL, 3)]


def test_unnamed_when_no_file(tmp_path):
    write_session(tmp_path, "20261211_100000_a", [
        lap(1, "s1", LABEL), lap(2, "s2", None), lap(3, "s3", "setup sem arquivo")])
    vs = list_versions(tmp_path, CAR, TRACK)
    assert [v.named for v in vs] == [True, False, False]
    assert vs[0].setup_id == "s1"


def test_ambiguous_label_is_not_named(tmp_path):
    write_session(tmp_path, "20261211_100000_a", [lap(1, "s1", f"{LABEL} (ou outros 1)")])
    (v,) = list_versions(tmp_path, CAR, TRACK)
    assert v.ambiguous and not v.named


def test_lineage_gap_keeps_existing_versions(tmp_path):
    write_session(tmp_path, "20261211_100000_a", [lap(1, "s1", LABEL), lap(2, "s3", f"{LABEL}_V3")])
    assert [v.number for v in list_versions(tmp_path, CAR, TRACK)] == [1, 3]


def test_invalid_only_setup_not_listed(tmp_path):
    write_session(tmp_path, "20261211_100000_a", [lap(1, "s1", LABEL, valid=False)])
    assert list_versions(tmp_path, CAR, TRACK) == []


# --- salvar versão sem nome -------------------------------------------------


@pytest.fixture
def saved_env(tmp_path):
    setups = tmp_path / "setups"
    (setups / TRACK).mkdir(parents=True)
    shutil.copyfile(FIXT / "wg_loaded.svm", setups / TRACK / f"{LABEL}.svm")
    doc = read_svm(FIXT / "wg_loaded.svm")
    values = {f"{s.section}.{s.key}": s.index for s in doc.settings()}
    values["SUSPENSION.FrontAntiSway"] += 1
    rec = tmp_path / "rec"
    write_session(rec, "20261211_100000_a", [lap(1, "u1", None), lap(2, "u1", None)], setups={"u1": values})
    return rec, setups, values


def test_save_unnamed_creates_next_version(saved_env):
    rec, setups, values = saved_env
    out = save_unnamed_version(rec, setups, CAR, TRACK, "u1")
    assert out == setups / TRACK / f"{LABEL}_V2.svm"
    assert read_svm(out).get("SUSPENSION", "FrontAntiSway").index == values["SUSPENSION.FrontAntiSway"]
    meta = json.loads(out.with_suffix(".json").read_text("utf-8"))
    assert meta["base"] == f"{LABEL}.svm"
    assert [c["origin"] for c in meta["changes"]] == ["manual"]
    assert meta["changes"][0]["reason"] == "salvo do jogo"


def test_save_unnamed_refuses_named_unknown_and_identical(saved_env, tmp_path):
    rec, setups, values = saved_env
    write_session(rec, "20261211_110000_b", [lap(1, "n1", LABEL)])
    with pytest.raises(ValueError, match="já tem arquivo"):
        save_unnamed_version(rec, setups, CAR, TRACK, "n1")
    with pytest.raises(ValueError, match="desconhecido"):
        save_unnamed_version(rec, setups, CAR, TRACK, "nao_existe")
    same = {k: v for k, v in values.items()}
    same["SUSPENSION.FrontAntiSway"] -= 1
    write_session(rec, "20261211_120000_c", [lap(1, "i1", None)], setups={"i1": same})
    with pytest.raises(ValueError, match="já tem arquivo"):  # idêntico a um arquivo: já é essa versão
        save_unnamed_version(rec, setups, CAR, TRACK, "i1")
    assert sorted(p.name for p in (setups / TRACK).glob("*.svm")) == [f"{LABEL}.svm"]


def test_save_unnamed_refuses_ambiguous_and_empty_folder(saved_env, tmp_path):
    rec, setups, _ = saved_env
    write_session(rec, "20261211_110000_b", [lap(1, "a1", f"{LABEL} (ou outros 1)")])
    with pytest.raises(ValueError, match="mais de um"):
        save_unnamed_version(rec, setups, CAR, TRACK, "a1")
    empty = tmp_path / "vazio"
    empty.mkdir()
    with pytest.raises(ValueError, match="nenhum"):
        save_unnamed_version(rec, empty, CAR, TRACK, "u1")


def test_unnamed_becomes_named_once_its_file_exists(saved_env):
    rec, setups, _ = saved_env
    assert [v.named for v in list_versions(rec, CAR, TRACK, setups)] == [False]
    out = save_unnamed_version(rec, setups, CAR, TRACK, "u1")
    (v,) = list_versions(rec, CAR, TRACK, setups)
    assert v.named and v.label == out.stem and v.number == 2 and v.lineage == LABEL
    with pytest.raises(ValueError, match="já tem arquivo"):
        save_unnamed_version(rec, setups, CAR, TRACK, "u1")
    assert sorted(p.name for p in (setups / TRACK).glob("*.svm")) == [f"{LABEL}.svm", f"{LABEL}_V2.svm"]
    # sem a pasta de setups, o rótulo gravado continua valendo
    assert [v.named for v in list_versions(rec, CAR, TRACK)] == [False]


def test_unnamed_save_never_reuses_a_number_the_recordings_already_use(saved_env):
    rec, setups, _ = saved_env
    # as gravações têm voltas de "..._V2", mas o arquivo _V2 foi apagado da pasta
    write_session(rec, "20261211_090000_z", [lap(1, "old", f"{LABEL}_V2")])
    out = save_unnamed_version(rec, setups, CAR, TRACK, "u1")
    assert out.stem == f"{LABEL}_V3"
    labels = [v.label for v in list_versions(rec, CAR, TRACK, setups)]
    assert len(labels) == len(set(labels))


def _other_car_file(setups, front_antisway_index, rear_antisway_index):
    """Um .svm de outro carro (classe diferente) na mesma pasta de pista."""
    doc = read_svm(FIXT / "wg_loaded.svm")
    text = render_with_changes(doc, {("SUSPENSION", "FrontAntiSway"): front_antisway_index,
                                     ("SUSPENSION", "RearAntiSway"): rear_antisway_index})
    text = text.replace('VehicleClassSetting="Corvette_Z06_LMGT3R GT3 WEC2026"',
                        'VehicleClassSetting="GT3 Porsche_911_GT3_R"')
    assert "GT3 Porsche_911_GT3_R" in text
    (setups / TRACK / "HYMO 1.5 992 WTG CQ.svm").write_text(text, "utf-8", newline="")


def _two_changes_env(saved_env):
    rec, setups, values = saved_env
    doc = read_svm(FIXT / "wg_loaded.svm")
    front = doc.get("SUSPENSION", "FrontAntiSway").index
    rear = doc.get("SUSPENSION", "RearAntiSway").index
    values = dict(values)
    values["SUSPENSION.RearAntiSway"] = rear + 1  # u1 passa a diferir do arquivo do Corvette em 2 ajustes
    shutil.rmtree(rec / "20261211_100000_a")
    write_session(rec, "20261211_100000_a", [lap(1, "u1", None), lap(2, "u1", None)], setups={"u1": values})
    _other_car_file(setups, front + 1, rear)  # o arquivo do Porsche difere de u1 em apenas 1
    return rec, setups


def test_unnamed_save_never_uses_another_cars_file_as_base(saved_env):
    rec, setups = _two_changes_env(saved_env)
    write_session(rec, "20261211_110000_b", [lap(1, "n1", LABEL)])  # o catálogo sabe qual é a classe do carro
    out = save_unnamed_version(rec, setups, CAR, TRACK, "u1")
    assert out.stem == f"{LABEL}_V2"
    assert "Corvette_Z06_LMGT3R" in out.read_text("utf-8")
    assert sorted(p.name for p in (setups / TRACK).glob("*.svm")) == [
        "FSS Corvette 1.5.0.svm", "FSS Corvette 1.5.0_V2.svm", "HYMO 1.5 992 WTG CQ.svm"]


def test_unnamed_save_refuses_when_it_cannot_tell_the_car(saved_env):
    rec, setups = _two_changes_env(saved_env)
    before = sorted(p.name for p in (setups / TRACK).iterdir())
    with pytest.raises(ValueError, match="qual é o carro"):
        save_unnamed_version(rec, setups, CAR, TRACK, "u1")
    assert sorted(p.name for p in (setups / TRACK).iterdir()) == before


def test_excluded_laps_are_counted_per_version_and_not_as_valid(tmp_path):
    from lmu_setup_coach.core.session_meta import set_excluded

    d = write_session(tmp_path, "20261211_100000_a", [
        lap(1, "s1", LABEL), lap(2, "s1", LABEL), lap(3, "s1", LABEL), lap(4, "s1", LABEL, valid=False)])
    set_excluded(d, 2, True)   # uma volta boa que o piloto excluiu
    set_excluded(d, 4, True)   # uma volta incompleta: não é uma volta excluída "de verdade"
    (v,) = list_versions(tmp_path, CAR, TRACK)
    assert v.valid_laps == 2 and v.excluded_laps == 1


def test_short_lap_is_not_a_version_lap(tmp_path):
    s = make_session(tmp_path)
    _add_short_old_lap(s)
    (v,) = list_versions(tmp_path, "y", TRACK)
    assert [r.lap for r in v.laps] == [1]
