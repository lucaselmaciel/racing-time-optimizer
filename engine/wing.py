"""A asa ideal de cada pista: quanto downforce vale o arrasto que ele custa."""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from engine.geometry import car_bounds, raceline_from_alphas
from engine.optimizer import optimize_lap_time
from engine.solver import solve
from engine.track import Track
from engine.vehicle import Vehicle

# Quanto arrasto (m²) custa cada m² de downforce, perto da asa que o carro tem, e quanto esse
# custo cresce quando a asa se afasta dela. Ajustados em `python -m validation.wings`.
WING_DRAG = 0.52
WING_SATURATION = 3.5
# Asas testadas e asas mostradas: o downforce em relação ao do carro. Com menos de 86%, a conta
# de arrasto deixa de valer: ele voltaria a subir.
TESTED_SIZES = np.linspace(0.88, 1.20, 7)
_SHOWN_SIZES = np.arange(88, 121) / 100
_SAMPLES = 2400  # a diferença entre duas asas é de décimos


@dataclass
class WingLap:
    cl_a: float
    cd_a: float
    lap_time: float


def with_wing(vehicle: Vehicle, size: float) -> Vehicle:
    """O carro com uma asa que dá `size` vezes o downforce atual, e com o arrasto dela."""
    change = size - 1.0
    drag = WING_DRAG * vehicle.cl_a * (change + WING_SATURATION * change**2)
    return replace(vehicle, cl_a=round(vehicle.cl_a * size, 3), cd_a=round(max(vehicle.cd_a + drag, 0.0), 3))


def smooth_times(times: np.ndarray, sizes: np.ndarray) -> np.ndarray:
    """Tempo de volta nas asas `sizes`, a partir do medido em `TESTED_SIZES`, sem o ruído do otimizador."""
    return np.polyval(np.polyfit(TESTED_SIZES, times, 4), sizes)


def wing_laps(track: Track, vehicle: Vehicle, altitude: float, grip: float) -> list[WingLap]:
    """Tempo de volta com cada asa, da menor para a maior, no melhor traçado para ela.

    O traçado precisa acompanhar a asa. O que o carro tem hoje passa por algumas curvas de pé
    cravado no limite: nele, qualquer asa menor pareceria muito pior do que é.
    """
    if vehicle.cl_a <= 0.0:
        raise ValueError("este veículo não tem asa: o Cl·A dele é zero")
    bounds = car_bounds(track, vehicle)
    cars = [with_wing(vehicle, size).on_track(altitude, grip) for size in TESTED_SIZES]
    lines = [
        raceline_from_alphas(track, *optimize_lap_time(track, car), n_samples=_SAMPLES, bounds=bounds) for car in cars
    ]
    # Cada asa fica com a melhor das linhas: a de uma vizinha às vezes serve melhor.
    times = np.array([min(solve(car, line).lap_time for line in lines) for car in cars])
    laps = []
    for size, lap_time in zip(_SHOWN_SIZES, smooth_times(times, _SHOWN_SIZES)):
        car = with_wing(vehicle, size)
        laps.append(WingLap(car.cl_a, car.cd_a, float(lap_time)))
    return laps
