from __future__ import annotations

from dataclasses import dataclass
from math import inf, sqrt

import numpy as np

from engine.geometry import Raceline
from engine.vehicle import G, Vehicle

# Quem limita a velocidade em cada amostra.
LIMITED_BY_GRIP = 0
LIMITED_BY_ACCEL = 1
LIMITED_BY_BRAKE = 2


@dataclass
class LapResult:
    lap_time: float
    v: np.ndarray
    v_grip: np.ndarray
    a_lat: np.ndarray
    s: np.ndarray
    # Tempo desde a largada em cada ponto (s).
    time: np.ndarray
    length: float


@dataclass
class SpeedProfile:
    lap_time: float
    segment_time: np.ndarray
    v: np.ndarray
    v_grip: np.ndarray
    limited_by: np.ndarray


def _grip_speed(vehicle: Vehicle, kappa: np.ndarray) -> np.ndarray:
    abs_k = np.abs(kappa)
    mask = abs_k > 1e-9
    v = np.full_like(abs_k, vehicle.v_max)
    v[mask] = np.minimum(np.sqrt(vehicle.a_lat_max / abs_k[mask]), vehicle.v_max)
    if vehicle.cl_a > 0.0:
        for _ in range(20):
            v[mask] = np.minimum(
                np.sqrt(vehicle.a_lat_at(v[mask]) / abs_k[mask]), vehicle.v_max
            )
    return v


def speed_profile(vehicle: Vehicle, kappa: np.ndarray, ds: np.ndarray) -> SpeedProfile:
    """Forward-backward sobre uma linha fechada.

    O laço usa floats puros, com as fórmulas de `Vehicle.accel_available` e
    `Vehicle.brake_available` abertas: chamar numpy a cada amostra custava ~15x mais.
    """
    v_grip = _grip_speed(vehicle, kappa)
    v = v_grip.tolist()
    k = np.abs(kappa).tolist()
    step = ds.tolist()
    n = len(v)
    limited_by = [LIMITED_BY_GRIP] * n

    a_accel, a_brake, a_lat = vehicle.a_accel_max, vehicle.a_brake_max, vehicle.a_lat_max
    brake_cap = inf if vehicle.a_brake_cap is None else vehicle.a_brake_cap
    downforce, drag = vehicle.downforce_gain, vehicle.drag_gain
    rolling = vehicle.crr * G
    specific_power = vehicle.power / vehicle.mass

    for _ in range(2):
        for i in range(n):
            j = i + 1 if i + 1 < n else 0
            vi = v[i]
            if vi >= v[j]:
                continue
            v2 = vi * vi
            floor = vi if vi > 1.0 else 1.0
            floor2 = floor * floor
            load = 1.0 + downforce * floor2
            used = min(max(v2 * k[i] / (a_lat * load), 0.0), 1.0)
            a = min(a_accel * load * sqrt(1.0 - used * used), specific_power / floor)
            a -= drag * floor2 + rolling * load
            if a <= 0.0:
                reach = vi
            else:
                reach = sqrt(v2 + 2.0 * a * step[i])
            if reach < v[j]:
                v[j] = reach
                limited_by[j] = LIMITED_BY_ACCEL

    for _ in range(2):
        for i in range(n - 1, -1, -1):
            j = i + 1 if i + 1 < n else 0
            vj = v[j]
            if vj >= v[i]:
                continue
            v2 = vj * vj
            load = 1.0 + downforce * v2
            used = min(max(v2 * k[j] / (a_lat * load), 0.0), 1.0)
            a = min(a_brake * load, brake_cap) * sqrt(1.0 - used * used) + drag * v2 + rolling * load
            reach2 = v2 + 2.0 * a * step[i]
            if 0.0 <= reach2 < v[i] * v[i]:
                v[i] = sqrt(reach2)
                limited_by[i] = LIMITED_BY_BRAKE

    speeds = np.array(v)
    v_avg = np.maximum(0.5 * (speeds + np.roll(speeds, -1)), 1e-3)
    segment_time = ds / v_avg
    return SpeedProfile(
        lap_time=float(segment_time.sum()),
        segment_time=segment_time,
        v=speeds,
        v_grip=v_grip,
        limited_by=np.array(limited_by),
    )


def solve(vehicle: Vehicle, raceline: Raceline) -> LapResult:
    profile = speed_profile(vehicle, raceline.kappa, raceline.ds)
    return LapResult(
        lap_time=profile.lap_time,
        v=profile.v,
        v_grip=profile.v_grip,
        a_lat=profile.v**2 * np.abs(raceline.kappa),
        s=raceline.s,
        time=np.concatenate(([0.0], np.cumsum(profile.segment_time[:-1]))),
        length=raceline.length,
    )
