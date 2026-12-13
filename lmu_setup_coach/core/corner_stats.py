"""Métricas por curva e fase (entrada / meio / saída) de uma volta."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .lap_data import LapData
from .track_map import PHASE_MID_FRAC, Corner, TrackMap

PHASES = ("entrada", "meio", "saida")
PHASE_LABEL: dict[str, str] = {"entrada": "entrada", "meio": "meio", "saida": "saída"}
W = ("fl", "fr", "rl", "rr")
MIN_SPEED_FOR_BALANCE = 15.0  # m/s
BRAKE_POINT_ON = 0.1
BRAKE_LOOKBACK_M = 300.0
PACKER_MARGIN_M = 0.002
ASPHALT = (0.0, 1.0)  # surface: seco, molhado
KERB_SURFACE = 5  # zebra
KERB_WINDOW_M = 20.0
KERB_MIN_SAMPLES = 5
KERB_MIN_SPEED = 20.0  # m/s: parado ou saindo do box não conta
VERT_HP_SAMPLES = 19  # média móvel tirada da aceleração vertical


@dataclass
class PhaseStats:
    balance_deg: float | None  # + understeer, − oversteer
    min_speed_kmh: float | None
    wheelspin_max: float | None
    floor_clearance_mm: float | None
    packer_frac: tuple[float, float, float, float]
    floor_axle: str | None = None  # "front" | "rear": eixo com a menor folga no asfalto
    front_clearance_mm: float | None = None  # menor folga no asfalto de cada eixo
    rear_clearance_mm: float | None = None


@dataclass(frozen=True)
class AxleKerb:
    susp_vel_p95: float  # m/s, da roda do eixo que mais se mexeu
    vert_p95: float  # m/s², aceleração vertical sem a parte lenta
    samples: int


@dataclass(frozen=True)
class KerbStats:
    front: AxleKerb | None = None
    rear: AxleKerb | None = None


@dataclass
class CornerStats:
    corner: int
    brake_point_m: float | None  # relativo ao apex (negativo = antes)
    phases: dict[str, PhaseStats] = field(default_factory=dict)
    kerb: KerbStats = field(default_factory=KerbStats)


PACKER_MIN_ABOVE_MEDIAN_M = 0.005
PACKER_MIN_PLATEAU_FRAC = 0.005  # batente = platô: >= 0,5% das amostras perto do máximo
WHEELSPIN_PERCENTILE = 90
STRAIGHT_MAX_LAT = 2.0  # m/s²


def packer_limits(laps: list[LapData]) -> tuple[float | None, ...]:
    """Curso máximo de cada roda nas voltas = batente (packer).

    Uma roda cujo máximo mal passa da mediana nunca chegou a um batente: None.
    """
    out = []
    for w in W:
        x = np.concatenate([lap[f"susp_deflection_{w}"] for lap in laps])
        top = float(np.max(x))
        plateau = float(np.mean(x >= top - PACKER_MARGIN_M))
        is_packer = top - float(np.median(x)) >= PACKER_MIN_ABOVE_MEDIAN_M and plateau >= PACKER_MIN_PLATEAU_FRAC
        out.append(top if is_packer else None)
    return tuple(out)


def phase_bounds(c: Corner) -> dict[str, tuple[float, float]]:
    """Limites (m) de cada fase da curva: entrada [start, apex-m), meio [apex-m, apex+m], saida (apex+m, end]."""
    m = PHASE_MID_FRAC * (c.end - c.start)
    return {
        "entrada": (c.start, c.apex - m),
        "meio": (c.apex - m, c.apex + m),
        "saida": (c.apex + m, c.end),
    }


def _phase_masks(d: np.ndarray, c: Corner) -> dict[str, np.ndarray]:
    b = phase_bounds(c)
    return {
        "entrada": (d >= b["entrada"][0]) & (d < b["entrada"][1]),
        "meio": (d >= b["meio"][0]) & (d <= b["meio"][1]),
        "saida": (d > b["saida"][0]) & (d <= b["saida"][1]),
    }


def _phase_stats(lap: LapData, mask: np.ndarray, phase: str, packer) -> PhaseStats:
    speed = lap["speed"][mask]
    if not len(speed):
        return PhaseStats(None, None, None, None, (0.0, 0.0, 0.0, 0.0))

    fast = speed > MIN_SPEED_FOR_BALANCE
    balance = None
    if fast.any():
        front = (np.abs(lap["slip_angle_fl"][mask]) + np.abs(lap["slip_angle_fr"][mask])) / 2
        rear = (np.abs(lap["slip_angle_rl"][mask]) + np.abs(lap["slip_angle_rr"][mask])) / 2
        balance = float(np.degrees(np.mean((front - rear)[fast])))

    wheelspin = None
    if phase == "saida" and lap.has("wheel_speed_rl") and lap.has("long_ground_vel_rl"):
        speed_ph = lap["speed"][mask]
        slips = []
        grounded = np.ones(int(mask.sum()), dtype=bool)
        for w in ("rl", "rr"):
            v = np.abs(lap[f"long_ground_vel_{w}"][mask])
            # Roda no ar (zebra): o jogo informa velocidade de contato ~0; não é patinação.
            grounded &= v >= 0.5 * speed_ph
            ratio = lap[f"wheel_speed_{w}"][mask] / np.maximum(v, 1.0)
            slips.append(ratio / _wheel_calibration(lap, w) - 1.0)
        both = ((slips[0] + slips[1]) / 2)[grounded]
        # Percentil alto em vez do máximo: picos isolados não dominam.
        wheelspin = float(np.percentile(both, WHEELSPIN_PERCENTILE)) if len(both) else None

    on_asphalt = np.ones(int(mask.sum()), dtype=bool)
    for w in W:
        on_asphalt &= np.isin(lap[f"surface_{w}"][mask], ASPHALT)
    clearance = None
    axle = None
    front_mm = rear_mm = None
    if on_asphalt.any():
        front = float(np.min(lap["front_ride_height"][mask][on_asphalt]))
        rear = float(np.min(lap["rear_ride_height"][mask][on_asphalt]))
        front_mm, rear_mm = front * 1000.0, rear * 1000.0
        axle = "front" if front <= rear else "rear"
        h = np.minimum(lap["front_ride_height"][mask], lap["rear_ride_height"][mask])
        clearance = float(np.min(h[on_asphalt]) * 1000.0)

    frac = tuple(
        0.0 if packer[i] is None
        else float(np.mean(lap[f"susp_deflection_{w}"][mask] >= packer[i] - PACKER_MARGIN_M))
        for i, w in enumerate(W)
    )
    return PhaseStats(balance, float(np.min(speed) * 3.6), wheelspin, clearance, frac, axle,  # type: ignore[arg-type]
                      front_mm, rear_mm)


def _wheel_calibration(lap: LapData, w: str) -> float:
    """Razão roda/chão em reta (o raio estático tem viés): divide a medição da curva."""
    v = np.abs(lap[f"long_ground_vel_{w}"])
    straight = (np.abs(lap["accel_lat"]) < STRAIGHT_MAX_LAT) & (lap["brake"] < BRAKE_POINT_ON) & (v > 15.0)
    if straight.sum() < 20:
        return 1.0
    return float(np.median(lap[f"wheel_speed_{w}"][straight] / v[straight]))


def kerb_stats(lap: LapData, c: Corner) -> KerbStats:
    """Reação de cada eixo nas zebras da curva (janela de 20 m em volta, acima de 20 m/s).

    Mede a velocidade da suspensão e a aceleração vertical filtrada, só nas amostras em que uma roda do
    eixo está na zebra. tire_load não serve: vem sempre zero neste build do jogo.
    """
    need = ("accel_vert", "t", "speed", "susp_deflection_fl", "surface_fl")
    if not all(lap.has(n) for n in need):
        return KerbStats()
    d, t = lap.dist, lap["t"]
    base = (d >= c.start - KERB_WINDOW_M) & (d <= c.end + KERB_WINDOW_M) & (lap["speed"] > KERB_MIN_SPEED)
    if not base.any():
        return KerbStats()
    az = lap["accel_vert"]
    vert = np.abs(az - np.convolve(az, np.ones(VERT_HP_SAMPLES) / VERT_HP_SAMPLES, mode="same"))
    vel = {w: np.abs(np.gradient(lap[f"susp_deflection_{w}"], t)) for w in W}
    out = {}
    for name, wheels in (("front", ("fl", "fr")), ("rear", ("rl", "rr"))):
        on = np.zeros(len(d), dtype=bool)
        for w in wheels:
            on |= lap[f"surface_{w}"] == KERB_SURFACE
        m = base & on
        if int(m.sum()) < KERB_MIN_SAMPLES:
            out[name] = None
            continue
        v = float(np.percentile(np.max(np.stack([vel[w][m] for w in wheels]), axis=0), 95))
        a = float(np.percentile(vert[m], 95))
        out[name] = AxleKerb(v, a, int(m.sum())) if np.isfinite(v) and np.isfinite(a) else None
    return KerbStats(out["front"], out["rear"])


def corner_stats(lap: LapData, track: TrackMap, packer) -> list[CornerStats]:
    d = lap.dist
    out = []
    prev_end = -np.inf
    for c in track.corners:
        lo = max(c.start - BRAKE_LOOKBACK_M, prev_end)
        window = (d >= lo) & (d <= c.apex) & (lap["brake"] > BRAKE_POINT_ON)
        brake_point = float(d[np.argmax(window)] - c.apex) if window.any() else None
        start_i = int(np.searchsorted(d, lo))
        if brake_point is not None and start_i < len(d) and lap["brake"][start_i] > BRAKE_POINT_ON:
            brake_point = None  # já freando desde a curva anterior: início real desconhecido
        masks = _phase_masks(d, c)
        out.append(CornerStats(c.number, brake_point,
                               {p: _phase_stats(lap, masks[p], p, packer) for p in PHASES},
                               kerb_stats(lap, c)))
        prev_end = c.end
    return out
