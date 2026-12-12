"""Construtores de LapAnalysis/PhaseStats à mão para os testes do Plano 3."""

from lmu_setup_coach.core.corner_stats import CornerStats, PhaseStats
from lmu_setup_coach.core.session_analysis import LapAnalysis


def phase(balance=0.5, min_speed=120.0, spin=None, floor=30.0, front_mm=None, rear_mm=None, packer=(0.0, 0.0, 0.0, 0.0)):
    return PhaseStats(balance, min_speed, spin, floor, packer, None, front_mm, rear_mm)


def corner(n, entrada=None, meio=None, saida=None, brake=-100.0):
    return CornerStats(n, brake, {"entrada": entrada or phase(), "meio": meio or phase(), "saida": saida or phase()})


def lap(n, corners, setup_id="s1", label="Base"):
    return LapAnalysis(
        lap=n, file=f"lap_{n:03d}.csv", lap_time=100.0, setup_label=label, corners=corners, setup_id=setup_id
    )
