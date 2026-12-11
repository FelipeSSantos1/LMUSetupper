"""Gerador de voltas sintéticas no formato CSV do LapRecorder."""

from __future__ import annotations

import csv
from pathlib import Path

W = ("fl", "fr", "rl", "rr")
DEFAULT_CORNERS = ((200.0, 300.0), (500.0, 560.0), (800.0, 900.0))


def _speed(d: float, corners, brake_len: float) -> float:
    v = 50.0
    for a, b in corners:
        apex = (a + b) / 2
        if a - brake_len <= d < a:  # frenagem até a entrada
            v = min(v, 50.0 - 15.0 * (d - (a - brake_len)) / brake_len)
        elif a <= d <= b:  # 35 -> 25 no apex -> 35
            v = min(v, 25.0 + 10.0 * abs(d - apex) / ((b - a) / 2))
    return v


def make_lap(length=1000.0, hz=100.0, corners=DEFAULT_CORNERS, brake_len=60.0,
             slip_front_deg=3.0, slip_rear_deg=3.0, lap=1, t0=0.0) -> list[dict]:
    import math

    rows, d, t = [], 0.0, t0
    dt = 1.0 / hz
    scoring_dist, next_scoring = 0.0, 0.0
    while d < length:
        v = _speed(d, corners, brake_len)
        in_corner = any(a <= d <= b for a, b in corners)
        braking = any(a - brake_len <= d < a for a, _ in corners)
        if t >= next_scoring:  # lap_dist do jogo atualiza a 5 Hz
            scoring_dist, next_scoring = d, t + 0.2
        sf = math.radians(slip_front_deg) if in_corner else 0.0
        sr = math.radians(slip_rear_deg) if in_corner else 0.0
        row = {
            "t": round(t, 4), "lap": lap, "lap_dist": scoring_dist, "lap_invalid": False,
            "in_pits": False, "pos_x": 0.0, "pos_z": 0.0, "speed": v,
            "throttle": 0.0 if braking else 1.0, "brake": 0.8 if braking else 0.0, "steering": 0.0,
            "front_ride_height": 0.040, "rear_ride_height": 0.050,
            "accel_lat": 10.0 if in_corner else 0.0, "accel_long": 0.0, "yaw_rate": 0.0,
            "front_3rd_deflection": 0.0, "rear_3rd_deflection": 0.0, "accel_vert": 0.0,
            "last_impact_t": 0.0, "last_impact_mag": 0.0,
        }
        for i, w in enumerate(W):
            row[f"ride_height_{w}"] = 0.045
            row[f"slip_angle_{w}"] = sf if i < 2 else sr
            row[f"susp_force_{w}"] = 1000.0
            row[f"susp_deflection_{w}"] = 0.030
            row[f"tire_load_{w}"] = 4000.0
            row[f"surface_{w}"] = 0
            row[f"wheel_speed_{w}"] = v
            row[f"long_ground_vel_{w}"] = -v
        rows.append(row)
        d += v * dt
        t += dt
    rows[-1]["lap_dist"] = length  # a volta termina no comprimento da pista
    return rows


def write_csv(rows: list[dict], path: Path) -> Path:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return path
