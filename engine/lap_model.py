"""Modelo local da volta: como o tempo e os limites do carro mudam perto da linha atual."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from engine.geometry import LineShape
from engine.lap_qp import (
    LOCAL_SIZE,
    OFFSET,
    OFFSET_NEXT,
    OFFSET_NEXT2,
    OFFSET_PREV,
    OFFSET_PREV2,
    SPEED,
    SPEED_NEXT,
    SPEED_PREV,
)
from engine.vehicle import G, Vehicle

# Retas que cercam a elipse de atrito, pelo ângulo a partir do ponto atual. A reta em 0
# é a tangente; as outras impedem que um passo grande saia da elipse pelo lado.
_FRICTION_ANGLES = np.deg2rad([0.0, 20.0, -20.0, 90.0, -90.0])
# Quanto a spline cúbica de `raceline_from_alphas` passa da curvatura das amostras onde a
# curvatura muda de inclinação de repente, em relação à segunda diferença dela (raiz de 3 / 6).
_SPLINE_OVERSHOOT = 0.2887


@dataclass
class LapModel:
    """Tempo de volta em volta da linha atual, nas variáveis de `LapQP`.

    A velocidade entra como a variação de v² dividida por `speed_scale`.
    """

    linear: np.ndarray
    blocks: np.ndarray
    rows: np.ndarray
    limits: np.ndarray
    speed_scale: float


def driven_curvature(shape: LineShape) -> np.ndarray:
    """Curvatura que o carro encontra na linha final, com os picos que a spline cria.

    A curvatura das amostras não mostra esses picos, e um traçado com ela no limite
    perderia tempo quando a volta fosse calculada na linha final.
    """
    kappa = shape.kappa
    return kappa + _SPLINE_OVERSHOOT * (2.0 * kappa - np.roll(kappa, 1) - np.roll(kappa, -1))


def _driven_curvature_gradient(shape: LineShape) -> tuple[np.ndarray, ...]:
    """Derivadas de `driven_curvature` pelos offsets, da amostra i - 2 até a i + 2."""
    k_prev, k_here, k_next = shape.kappa_gradient
    own, side = 1.0 + 2.0 * _SPLINE_OVERSHOOT, -_SPLINE_OVERSHOOT
    return (
        side * np.roll(k_prev, 1),
        own * k_prev + side * np.roll(k_here, 1),
        own * k_here + side * (np.roll(k_next, 1) + np.roll(k_prev, -1)),
        own * k_next + side * np.roll(k_here, -1),
        side * np.roll(k_next, -1),
    )


def _outer(row: np.ndarray, weight: np.ndarray) -> np.ndarray:
    return (weight[:, None] * row)[:, :, None] * row[:, None, :]


def linearize_lap(
    vehicle: Vehicle,
    shape: LineShape,
    v: np.ndarray,
    friction_force: np.ndarray | None = None,
) -> LapModel:
    """Modelo do tempo de volta e dos limites de tração, freada, curva e potência.

    Cada amostra tem as próprias restrições, inclusive as que hoje não limitam o carro:
    é assim que o passo sabe quem vira o gargalo quando o ápice de agora abre.
    `friction_force` são os multiplicadores do passo anterior; eles dão a curvatura da elipse.
    """
    n = len(v)
    v = np.maximum(v, 1.0)
    w = v * v
    speed_scale = float(w.mean())
    ds, kappa = shape.ds, driven_curvature(shape)

    def row(entries: dict[int, np.ndarray]) -> np.ndarray:
        out = np.zeros((n, LOCAL_SIZE))
        for column, values in entries.items():
            out[:, column] = values
        out[:, SPEED_PREV:] *= speed_scale
        return out

    downforce, drag, rolling = vehicle.downforce_gain, vehicle.drag_gain, vehicle.crr * G
    load = np.maximum(1.0 + downforce * w, 0.1)
    resistance = drag * w + rolling * load
    resistance_slope = drag + rolling * downforce

    # Uso do grip lateral: v² k / (a_lat * carga).
    grip = vehicle.a_lat_max * load
    lateral = w * kappa / grip
    by_offset = zip(
        (OFFSET_PREV2, OFFSET_PREV, OFFSET, OFFSET_NEXT, OFFSET_NEXT2), _driven_curvature_gradient(shape)
    )
    lateral_row = row({
        **{column: w * slope / grip for column, slope in by_offset},
        SPEED: kappa / grip - lateral * downforce / load,
    })

    # Uso da tração, no trecho que sai da amostra.
    l_here, l_next = shape.ds_gradient
    pull = (np.roll(w, -1) - w) / (2.0 * ds)
    thrust = pull + resistance
    thrust_row = row({
        SPEED: resistance_slope - 0.5 / ds,
        SPEED_NEXT: 0.5 / ds,
        OFFSET: -pull / ds * l_here,
        OFFSET_NEXT: -pull / ds * l_next,
    })
    limit = vehicle.a_accel_max * load
    traction = thrust / limit
    traction_row = thrust_row / limit[:, None]
    traction_row[:, SPEED] -= traction * downforce / load * speed_scale

    # Uso do freio, no trecho que chega à amostra.
    ds_in = np.roll(ds, 1)
    slowing = (np.roll(w, 1) - w) / (2.0 * ds_in)
    limit = vehicle.a_brake_max * load
    limit_slope = np.full(n, vehicle.a_brake_max * downforce)
    if vehicle.a_brake_cap is not None:
        limit_slope[limit > vehicle.a_brake_cap] = 0.0
        limit = np.minimum(limit, vehicle.a_brake_cap)
    braking = (slowing - resistance) / limit
    braking_row = row({
        SPEED_PREV: 0.5 / ds_in,
        SPEED: -0.5 / ds_in - resistance_slope,
        OFFSET_PREV: -slowing / ds_in * np.roll(l_here, 1),
        OFFSET: -slowing / ds_in * np.roll(l_next, 1),
    }) / limit[:, None]
    braking_row[:, SPEED] -= braking * limit_slope / limit * speed_scale

    # Uso da potência: força * v / potência.
    per_power = vehicle.mass / vehicle.power
    power_row = thrust_row * (v * per_power)[:, None]
    power_row[:, SPEED] += thrust / (2.0 * v) * per_power * speed_scale

    # Tempo de cada trecho: 2 ds / (v + v seguinte).
    speed_sum = v + np.roll(v, -1)
    slowness = 2.0 * ds / speed_sum**2
    slowness = slowness + np.roll(slowness, 1)
    pace = 2.0 / speed_sum
    linear = np.column_stack([
        pace * l_here + np.roll(pace * l_next, 1),
        -slowness / (2.0 * v) * speed_scale,
    ])
    side_here, side_next = shape.ds_rotation
    blocks = _outer(row({SPEED: 0.5 / v, SPEED_NEXT: 0.5 / np.roll(v, -1)}), 4.0 * ds / speed_sum**3)
    blocks += _outer(row({OFFSET: side_here, OFFSET_NEXT: side_next}), pace / ds)
    blocks[:, SPEED, SPEED] += slowness / (4.0 * v**3) * speed_scale**2

    rows, limits = [], []
    for index, (use, use_row) in enumerate(((traction, traction_row), (braking, braking_row))):
        pushing = np.maximum(use, 0.0)
        angle = np.arctan2(lateral, pushing)
        for turn in _FRICTION_ANGLES:
            facing = np.clip(angle + turn, -0.5 * np.pi, 0.5 * np.pi)
            along, across = np.cos(facing), np.sin(facing)
            rows.append(along[:, None] * use_row + across[:, None] * lateral_row)
            limits.append(1.0 - along * use - across * lateral)
        if friction_force is not None:
            first = index * len(_FRICTION_ANGLES)
            total = friction_force[:, first:first + len(_FRICTION_ANGLES)].sum(axis=1)
            sideways = np.cos(angle)[:, None] * lateral_row - np.sin(angle)[:, None] * use_row
            blocks += _outer(sideways, total / np.maximum(np.hypot(pushing, lateral), 0.05))
    rows.append(power_row)
    limits.append(1.0 - thrust * v * per_power)

    return LapModel(
        linear=linear,
        blocks=blocks,
        rows=np.stack(rows, axis=1),
        # A linha atual já é possível: o que passa do limite é só arredondamento do modelo.
        limits=np.maximum(np.stack(limits, axis=1), 0.0),
        speed_scale=speed_scale,
    )
