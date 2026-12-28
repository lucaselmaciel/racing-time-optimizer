"""Volta real e volta do modelo na mesma pista, prontas para comparar."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from app.track_data import OFFICIAL_SECTORS, track_altitude
from engine import Track, Vehicle, build_track, car_bounds, load_track_csv, optimize_lap_time, raceline_from_alphas, solve
from engine.vehicle import G, RHO_AIR, air_density
from validation.alignment import RealSpeed, real_speed_on_track, slowest_points, smooth
from validation.openf1 import CIRCUITS, ROOT, PoleLap, load_pole_lap

# Acima disso (m), o mapa da pista não é o da volta real. O erro de posição chega a uns 4 m.
MAX_BEYOND_EDGE = 6.0


@dataclass
class RealLap:
    name: str
    track: Track
    lap: PoleLap
    on_track: RealSpeed
    corners: np.ndarray  # índices em on_track.station

    @property
    def title(self) -> str:
        return self.name.replace("_", " ").title()

    @property
    def usable(self) -> bool:
        return self.on_track.beyond_edge <= MAX_BEYOND_EDGE and not self.lap.rain

    @property
    def corner_speed(self) -> np.ndarray:
        return self.on_track.speed[self.corners]

    @property
    def air_density(self) -> float:
        return air_density(track_altitude(self.title))

    @property
    def corner_air(self) -> np.ndarray:
        """Densidade do ar em cada curva, dividida pela do nível do mar."""
        return np.full(len(self.corners), self.air_density / RHO_AIR)


@dataclass
class ModelLap:
    lap_time: float
    speed: np.ndarray  # nas mesmas posições da volta real
    corner_speed: np.ndarray
    sectors: np.ndarray  # tempo em cada setor oficial


def sector_times(station: np.ndarray, time: np.ndarray, lap_time: float, length: float, starts: np.ndarray) -> np.ndarray:
    """Tempo da volta em cada setor; um deles pode passar pelo início do mapa."""
    at = np.interp(starts, np.append(station, length), np.append(time, lap_time))
    return np.diff(at, append=at[0]) % lap_time


@lru_cache(maxsize=None)
def real_lap(name: str) -> RealLap:
    track = build_track(*load_track_csv(ROOT / "data" / "tracks" / f"{name}.csv"))
    lap = load_pole_lap(name)
    on_track = real_speed_on_track(track, lap)
    return RealLap(name, track, lap, on_track, slowest_points(on_track.speed))


def model_lap(name: str, vehicle: Vehicle, grip: float = 1.0) -> ModelLap:
    """Volta do veículo no traçado otimizado para ele, com o ar da pista. A aderência fica de fora,
    a não ser que se peça: a calibração do carro não pode depender dela."""
    real = real_lap(name)
    vehicle = vehicle.on_track(track_altitude(real.title), grip)
    line = raceline_from_alphas(
        real.track, *optimize_lap_time(real.track, vehicle), n_samples=2400, bounds=car_bounds(real.track, vehicle)
    )
    result = solve(vehicle, line)
    speed = np.interp(real.on_track.station, line.station, result.v, period=real.track.length)
    # O ápice do modelo pode ficar alguns metros antes ou depois: vale o mínimo em ±60 m.
    around = np.arange(-12, 13)
    corner_speed = np.array([np.take(speed, i + around, mode="wrap").min() for i in real.corners])
    starts = np.array(OFFICIAL_SECTORS[real.title]["starts"])
    sectors = sector_times(line.station, result.time, result.lap_time, real.track.length, starts)
    return ModelLap(result.lap_time, speed, corner_speed, sectors)


def all_real_laps(pool) -> list[RealLap]:
    return list(pool.map(real_lap, sorted(CIRCUITS)))


def longitudinal_samples(laps: list[RealLap]) -> dict[str, np.ndarray]:
    """Velocidade e aceleração a cada 0,1 s, já sem o efeito de subidas e descidas."""
    parts = []
    for real in laps:
        lap = real.lap
        clock = np.arange(0.0, lap.lap_time, 0.1)
        speed = smooth(np.interp(clock, lap.car_time, lap.speed), 2)
        height = smooth(np.interp(clock, lap.position_time, lap.position[:, 2]), 8)
        climb = np.gradient(height, clock)
        throttle = np.interp(clock, lap.car_time, lap.throttle)
        brake = np.interp(clock, lap.car_time, lap.brake)
        parts.append(dict(
            speed=speed,
            air_speed=speed * np.sqrt(real.air_density / RHO_AIR),
            accel=np.gradient(speed, clock) + G * climb / np.maximum(speed, 5.0),
            braking=brake > 50,
            flat_out=(throttle > 97) & (brake < 1),
            on_throttle=(throttle > 50) & (brake < 1),
            drs=np.interp(clock, lap.car_time, lap.drs_open.astype(float)) > 0.5,
        ))
    return {key: np.concatenate([part[key] for part in parts]) for key in parts[0]}
