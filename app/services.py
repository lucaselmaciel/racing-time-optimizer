"""Ponte entre o banco e o engine, com cache das Tracks construídas."""
from __future__ import annotations

import numpy as np

from engine import LapResult, Raceline, Track, Vehicle, build_track, car_bounds, raceline_from_alphas, solve
from engine.gains import Gain, lap_gains
from engine.geometry import clamp_alphas
from engine.wing import WingLap, wing_laps
from app import models, schemas
from app.track_data import SURFACE_GRIP, track_altitude, track_grip

_track_cache: dict[int, Track] = {}

# A volta é calculada com mais pontos do que os devolvidos: a diferença entre dois
# traçados é de décimos, e com só 600 pontos o erro do cálculo tem o mesmo tamanho.
_OVERSAMPLING = 4


def get_engine_track(row: models.Track) -> Track:
    cached = _track_cache.get(row.id)
    if cached is not None:
        return cached
    pts = np.asarray(row.points, dtype=float)
    track = build_track(pts[:, 0], pts[:, 1], pts[:, 2], pts[:, 3])
    _track_cache[row.id] = track
    return track


def invalidate_track(track_id: int) -> None:
    _track_cache.pop(track_id, None)


def vehicle_from_row(row: models.Vehicle) -> Vehicle:
    return Vehicle(
        name=row.name,
        mass=row.mass,
        power=row.power,
        a_accel_max=row.a_accel_max,
        a_brake_max=row.a_brake_max,
        a_lat_max=row.a_lat_max,
        cd_a=row.cd_a,
        cl_a=row.cl_a,
        crr=row.crr,
        v_max=row.v_max,
        a_brake_cap=row.a_brake_cap,
        width=row.width,
        kerb_use=row.kerb_use,
    )


def surroundings(row: models.Track, surface: schemas.Surface) -> tuple[float, float]:
    """O que a pista muda no carro: a altitude (m) e quanto ela multiplica o grip, já com a chuva."""
    return track_altitude(row.name), (track_grip(row.name) or 1.0) * SURFACE_GRIP[surface]


def on_track(vehicle: Vehicle, row: models.Track, surface: schemas.Surface) -> Vehicle:
    """O veículo no ar e no asfalto da pista."""
    return vehicle.on_track(*surroundings(row, surface))


def compute_lap(track: Track, vehicle: Vehicle, control_points: list, n_samples: int = 600):
    """control_points: lista de objetos com .s e .alpha, ordenada por s.

    O resultado tem `n_samples * _OVERSAMPLING` pontos; `lap_response` devolve `n_samples`.
    """
    pairs = sorted((float(cp.s) % track.length, float(cp.alpha)) for cp in control_points)
    s_list: list[float] = []
    a_list: list[float] = []
    for s, a in pairs:
        if s_list and s - s_list[-1] < 1e-6:
            continue  # descarta pontos coincidentes em s
        s_list.append(s)
        a_list.append(a)
    s_ctrl = np.array(s_list)
    alphas = np.array(a_list)
    # Um traçado feito para um carro estreito é puxado para dentro quando o carro é largo.
    bounds = car_bounds(track, vehicle)
    alphas = clamp_alphas(track, s_ctrl, alphas, bounds)
    raceline = raceline_from_alphas(track, s_ctrl, alphas, n_samples=n_samples * _OVERSAMPLING, bounds=bounds)
    result = solve(vehicle, raceline)
    return raceline, result


def compute_gains(
    row: models.Track, vehicle: Vehicle, surface: schemas.Surface, control_points: list
) -> list[Gain]:
    """O que mais melhora a volta deste veículo, neste traçado."""
    raceline, _ = compute_lap(get_engine_track(row), on_track(vehicle, row, surface), control_points)
    return lap_gains(vehicle, raceline, *surroundings(row, surface))


def compute_wing_laps(row: models.Track, vehicle: Vehicle, surface: schemas.Surface) -> list[WingLap]:
    """Tempo de volta deste veículo com cada asa, da menor para a maior."""
    return wing_laps(get_engine_track(row), vehicle, *surroundings(row, surface))


def lap_response(raceline: Raceline, result: LapResult) -> schemas.LapResponse:
    def thin(values):
        return values[::_OVERSAMPLING].tolist()

    return schemas.LapResponse(
        lap_time=result.lap_time,
        length=raceline.length,
        x=thin(raceline.x),
        y=thin(raceline.y),
        s=thin(raceline.s),
        v=thin(result.v),
        v_grip=thin(result.v_grip),
        station=thin(raceline.station),
        time=thin(result.time),
    )
