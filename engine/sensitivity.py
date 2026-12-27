"""Quanto o tempo de volta muda se a linha ficar mais fechada ou mais longa em cada ponto."""
from __future__ import annotations

from math import inf, sqrt

import numpy as np

from engine.solver import LIMITED_BY_ACCEL, LIMITED_BY_BRAKE, LIMITED_BY_GRIP, SpeedProfile
from engine.vehicle import G, Vehicle

# No limite do grip a derivada da elipse de atrito é infinita; aqui ela é contida.
_MAX_GRIP_USE = 0.98


def lap_time_sensitivities(
    vehicle: Vehicle,
    kappa: np.ndarray,
    ds: np.ndarray,
    profile: SpeedProfile,
) -> tuple[np.ndarray, np.ndarray]:
    """Derivadas do tempo de volta por |kappa| e por ds em cada amostra.

    Percorre o perfil de velocidade de trás para frente (método adjunto): a
    velocidade de saída de uma curva pesa pela reta inteira que vem depois. Um
    único passe dá todas as derivadas, pelo custo de uma simulação.
    """
    n = len(kappa)
    v_avg = np.maximum(0.5 * (profile.v + np.roll(profile.v, -1)), 1e-3)
    time_per_speed = ds / v_avg**2
    d_speed = (-0.5 * (time_per_speed + np.roll(time_per_speed, 1))).tolist()
    d_kappa = [0.0] * n
    d_step = (1.0 / v_avg).tolist()

    v = profile.v.tolist()
    k = np.abs(kappa).tolist()
    step = ds.tolist()
    limited_by = profile.limited_by.tolist()
    brake_cap = inf if vehicle.a_brake_cap is None else vehicle.a_brake_cap
    downforce, drag = vehicle.downforce_gain, vehicle.drag_gain
    rolling = vehicle.crr * G
    specific_power = vehicle.power / vehicle.mass

    def acceleration(speed: float, curvature: float, a_max: float, sign: int) -> tuple[float, float, float]:
        """Aceleração (sign=1) ou frenagem (sign=-1) e as derivadas por velocidade e curvatura."""
        speed = max(speed, 1.0)
        load = 1.0 + downforce * speed * speed
        grip = vehicle.a_lat_max * load
        used = min(max(speed * speed * curvature / grip, 0.0), _MAX_GRIP_USE)
        left = sqrt(1.0 - used * used)
        limit, limit_speed = a_max * load, a_max * 2.0 * downforce * speed
        if sign < 0 and limit > brake_cap:
            limit, limit_speed = brake_cap, 0.0
        a = limit * left
        a_speed = limit_speed * left - limit * used / left * curvature * 2.0 * speed / (grip * load)
        a_kappa = -limit * used / left * speed * speed / grip
        if sign > 0 and specific_power / speed < a:
            a, a_speed, a_kappa = specific_power / speed, -specific_power / speed**2, 0.0
        a -= sign * (drag * speed * speed + rolling * load)
        a_speed -= sign * 2.0 * speed * (drag + rolling * downforce)
        return (a, a_speed, a_kappa) if a > 0.0 else (0.0, 0.0, 0.0)

    # O ponto mais lento é sempre limitado por grip: nenhuma cadeia passa por ele.
    # O max(..., -v[i]) impede que o efeito cresça a cada amostra quando o passo é grande
    # demais para a velocidade (curvas muito lentas).
    slowest = int(np.argmin(profile.v))
    for offset in range(n - 1, 0, -1):
        i = (slowest + offset) % n
        if limited_by[i] == LIMITED_BY_ACCEL:
            origin = i - 1
            a, a_speed, a_kappa = acceleration(v[origin], k[origin], vehicle.a_accel_max, 1)
            weight = d_speed[i] / max(v[i], 1e-3)
            d_speed[origin] += weight * max(v[origin] + step[origin] * a_speed, -v[i])
            d_kappa[origin] += weight * step[origin] * a_kappa
            d_step[origin] += weight * a
    for offset in range(1, n):
        i = (slowest + offset) % n
        if limited_by[i] == LIMITED_BY_BRAKE:
            origin = (i + 1) % n
            a, a_speed, a_kappa = acceleration(v[origin], k[origin], vehicle.a_brake_max, -1)
            weight = d_speed[i] / max(v[i], 1e-3)
            d_speed[origin] += weight * max(v[origin] + step[i] * a_speed, -v[i])
            d_kappa[origin] += weight * step[i] * a_kappa
            d_step[i] += weight * a

    # v²·k = a_lat·(1 + c·v²)  =>  dv/dk = -v³ / (2·a_lat)
    kappa_sensitivity = np.array(d_kappa)
    cornering = (profile.limited_by == LIMITED_BY_GRIP) & (profile.v < vehicle.v_max - 1e-9)
    kappa_sensitivity[cornering] -= (
        np.array(d_speed)[cornering] * profile.v[cornering] ** 3 / (2.0 * vehicle.a_lat_max)
    )
    return kappa_sensitivity, np.array(d_step)
