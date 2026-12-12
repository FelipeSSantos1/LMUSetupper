from pathlib import Path

import pytest

from lmu_setup_coach.core.corner_stats import AxleKerb, KerbStats
from lmu_setup_coach.core.diagnosis import Problem
from lmu_setup_coach.core.opportunities import axle_margins, find_opportunities, stop_contact
from lmu_setup_coach.core.settings import CoachSettings
from lmu_setup_coach.core.setup_ranges import KnownRange
from lmu_setup_coach.core.svm import read_svm
from tests.core.helpers import corner, lap, phase

FIXTURE = Path(__file__).parent.parent / "fixtures" / "wg_loaded.svm"
S = CoachSettings()
WHEELS = ("FRONTLEFT", "FRONTRIGHT", "REARLEFT", "REARRIGHT")


def doc_front_ride(tmp_path, index=5):
    """O setup de Watkins tem a frente no índice 0 (o mínimo): aqui ela sobe, para poder descer."""
    text = FIXTURE.read_text("utf-8").replace("RideHeightSetting=0//5.0 cm", f"RideHeightSetting={index}//5.{index} cm")
    p = tmp_path / "doc.svm"
    p.write_text(text, "utf-8")
    return read_svm(p)


def ranges(ride=True, spring=True):
    r = {}
    for w in WHEELS:
        if ride:
            r[(w, "RideHeight")] = KnownRange(0, 30, 1, {})
        if spring:
            r[(w, "Spring")] = KnownRange(0, 10, 1, {})
    return r


def laps_with(front_mm=None, rear_mm=None, packer=(0.0,) * 4, kerb=None):
    def c():
        cs = corner(5, meio=phase(front_mm=front_mm, rear_mm=rear_mm, packer=packer))
        cs.kerb = kerb or KerbStats()
        return cs

    return [lap(i, [c()]) for i in (1, 2, 3)]


def by_param(props):
    return {p.param: p for p in props}


def test_margins_and_stop_contact():
    laps = laps_with(front_mm=27.0, rear_mm=30.0, packer=(0.0, 0.0, 0.3, 0.0))
    assert axle_margins(laps) == {"front": 27.0, "rear": 30.0}
    assert stop_contact(laps) == {"front": False, "rear": True}
    assert axle_margins(laps_with()) == {"front": None, "rear": None}


def test_ride_pair_needs_both_axles_with_margin(tmp_path):
    doc = doc_front_ride(tmp_path)
    (p,) = [x for x in find_opportunities(laps_with(27.0, 30.0), [], doc, ranges(spring=False), S)]
    assert p.param == "ride_pair" and p.delta == -1 and p.category == "oportunidade"
    assert len(p.changes) == 4 and all(c.key == "RideHeight" and c.new_index == c.old_index - 1 for c in p.changes)
    assert {c.section for c in p.changes} == set(WHEELS)
    assert "27 mm" in p.reasons[0] and "30 mm" in p.reasons[0]
    # só um eixo com folga: nunca oferece só aquele eixo
    assert find_opportunities(laps_with(27.0, 20.0), [], doc, ranges(spring=False), S) == []
    assert find_opportunities(laps_with(20.0, 30.0), [], doc, ranges(spring=False), S) == []


def test_ride_pair_none_when_front_is_at_the_range_floor(tmp_path):
    doc = doc_front_ride(tmp_path, index=0)  # o caso do setup atual
    assert find_opportunities(laps_with(27.0, 30.0), [], doc, ranges(spring=False), S) == []


def test_watkins_real_margins_offer_nothing(tmp_path):
    doc = doc_front_ride(tmp_path, index=0)
    assert find_opportunities(laps_with(15.4, 18.9), [], doc, ranges(spring=False), S) == []


def test_spring_needs_no_stop_contact_and_calm_kerbs(tmp_path):
    doc = doc_front_ride(tmp_path)
    r = ranges(ride=False)
    got = by_param(find_opportunities(laps_with(), [], doc, r, S))
    assert set(got) == {"front_spring", "rear_spring"} and got["front_spring"].delta == 1
    contact = by_param(find_opportunities(laps_with(packer=(0.0, 0.0, 0.3, 0.0)), [], doc, r, S))
    assert set(contact) == {"front_spring"}
    strong = by_param(find_opportunities(laps_with(kerb=KerbStats(front=AxleKerb(0.25, 4.0, 30))), [], doc, r, S))
    assert set(strong) == {"rear_spring"}
    calm = by_param(find_opportunities(laps_with(kerb=KerbStats(front=AxleKerb(0.10, 1.5, 30))), [], doc, r, S))
    assert set(calm) == {"front_spring", "rear_spring"}
    assert find_opportunities(laps_with(), [], doc, ranges(ride=False, spring=False), S) == []


def test_blocked_by_floor_problem_and_by_feeling(tmp_path):
    doc = doc_front_ride(tmp_path)
    r = ranges(ride=False)
    floor = Problem("assoalho", 1, "meio", "folga_dianteira", "dados", 1.0, "folga 12 mm", 100.0)
    assert set(by_param(find_opportunities(laps_with(), [floor], doc, r, S))) == {"rear_spring"}
    felt = Problem("balanco", 1, "meio", "mais_rotacao", "sensacao", 2.0, "você: understeer", 100.0)
    # mola dianteira mais dura = menos rotação no meio: contraria o understeer sentido
    assert set(by_param(find_opportunities(laps_with(), [felt], doc, r, S))) == {"rear_spring"}


def test_at_most_two(tmp_path):
    doc = doc_front_ride(tmp_path)
    got = find_opportunities(laps_with(27.0, 30.0), [], doc, ranges(), S)
    assert [p.param for p in got] == ["ride_pair", "front_spring"]


# --- correções da revisão final -------------------------------------------------


def test_opportunities_respect_a_max_changes_of_one(tmp_path):
    from dataclasses import replace

    doc = doc_front_ride(tmp_path)
    got = find_opportunities(laps_with(27.0, 30.0), [], doc, ranges(), replace(S, max_changes=1))
    assert [p.param for p in got] == ["ride_pair"]


def test_opportunity_skips_keys_that_a_proposal_already_changes(tmp_path):
    from lmu_setup_coach.core.rules import build_proposal

    doc = doc_front_ride(tmp_path)
    up = build_proposal("front_ride", 1, doc, ["x"], [], [], "assoalho", 0.0)
    spring = build_proposal("front_spring", -1, doc, ["x"], [], [], "balanco", 0.0)
    got = by_param(find_opportunities(laps_with(27.0, 30.0), [], doc, ranges(), S, proposals=[up, spring]))
    assert "ride_pair" not in got and "front_spring" not in got and "rear_spring" in got
