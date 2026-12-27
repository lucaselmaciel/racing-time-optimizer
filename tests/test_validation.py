import json
from dataclasses import replace

import numpy as np
import pytest

from app.seed import VEHICLES
from engine import Vehicle, build_track, load_track_csv, optimize_min_curvature, raceline_from_alphas, solve
from validation import openf1
from validation.alignment import real_speed_on_track, slowest_points
from validation.calibrate import START, cornering_grip, fit_cornering_grip, fit_straight_line
from validation.comparison import MAX_BEYOND_EDGE, longitudinal_samples


FORMULA = Vehicle(**VEHICLES[0])


@pytest.fixture(scope="module")
def suzuka():
    return build_track(*load_track_csv("data/tracks/suzuka.csv"))


@pytest.fixture(scope="module")
def simulated(suzuka):
    line = raceline_from_alphas(suzuka, *optimize_min_curvature(suzuka), n_samples=2400)
    return line, solve(FORMULA, line)


def fake_pole_lap(line, result, start=400.0, lag=0.15, detour=0.0):
    """Volta do modelo como a OpenF1 a entregaria: ~4 amostras por segundo, outro sistema de
    coordenadas, largada em outro ponto e os dois canais fora de sincronia."""
    rng = np.random.default_rng(0)
    offset = np.interp(start, line.station, result.time)

    def at(clock, values):
        return np.interp((clock + offset) % result.lap_time, result.time, values, period=result.lap_time)

    car_time = np.arange(-3.0, result.lap_time + 3.0, 0.27)
    position_time = np.arange(-2.9, result.lap_time + 3.0, 0.26)
    z = at(position_time + lag, line.x) + 1j * at(position_time + lag, line.y)
    # Um desvio no meio da volta imita um trecho que mudou de traçado.
    middle = np.abs(position_time - 0.5 * result.lap_time) < 6.0
    z = z + np.where(middle, detour, 0.0)
    z = z * np.exp(1j * 2.1) + (1500.0 - 700.0j)
    noise = rng.normal(0.0, 0.3, (len(z), 2))
    return openf1.PoleLap(
        lap_time=result.lap_time,
        rain=False,
        car_time=car_time,
        speed=np.round(at(car_time, result.v) * 3.6) / 3.6,
        throttle=np.zeros(len(car_time)),
        brake=np.zeros(len(car_time)),
        drs_open=np.zeros(len(car_time), dtype=bool),
        position_time=position_time,
        position=np.column_stack([z.real + noise[:, 0], z.imag + noise[:, 1], np.zeros(len(z))]),
    )


def test_recovers_speed_from_rotated_and_shifted_lap(suzuka, simulated):
    line, result = simulated
    real = real_speed_on_track(suzuka, fake_pole_lap(line, result))
    expected = np.interp(real.station, line.station, result.v)
    error = np.abs(real.speed - expected) * 3.6
    assert real.beyond_edge < 4.0
    assert np.median(error) < 2.0
    # O que o relatório usa: a velocidade mínima de cada curva.
    corners = slowest_points(expected)
    assert len(corners) >= 5
    assert np.abs(real.speed[corners] - expected[corners]).max() * 3.6 < 6.0


def test_flags_a_track_whose_layout_changed(suzuka, simulated):
    line, result = simulated
    real = real_speed_on_track(suzuka, fake_pole_lap(line, result, detour=40.0))
    assert real.beyond_edge > 2.0 * MAX_BEYOND_EDGE


def test_slowest_points_ignores_small_lifts_and_wraps_around():
    s = np.arange(1000)
    dip = lambda center, depth: depth * np.exp(-(((s - center + 500) % 1000 - 500) / 30.0) ** 2)
    speed = 80.0 - dip(5, 40.0) - dip(400, 30.0) - dip(700, 4.0)
    assert slowest_points(speed).tolist() == [5, 400]


def test_fits_known_cornering_grip():
    model = np.linspace(20.0, 65.0, 60)
    # Curvas de mesmo raio, feitas por um carro com grip 20 + 0,006·v².
    radius = model**2 / FORMULA.a_lat_at(model)
    real = np.sqrt(20.0 / (1.0 / radius - 0.006))
    fast_enough = real < 90.0
    real, model = real[fast_enough], model[fast_enough]
    assert np.allclose(cornering_grip(FORMULA, real, model), 20.0 + 0.006 * real**2)
    speeds = np.array([10.0, 50.0, 80.0])
    fitted = fit_cornering_grip(FORMULA, real, model)
    assert np.allclose(fitted.a_lat_at(speeds), 20.0 + 0.006 * speeds**2, rtol=0.01)


def test_recovers_a_known_car_from_straight_line_samples():
    car = replace(
        START, power=560_000.0, cd_a=1.1, a_accel_max=10.0, a_brake_max=16.0, a_brake_cap=38.0, cl_a=4.5
    )
    speed = np.tile(np.linspace(20.0, 90.0, 2000), 2)
    braking = np.arange(len(speed)) >= 2000
    samples = dict(
        speed=speed,
        accel=np.where(braking, -car.brake_available(speed, 0.0), car.accel_available(speed, 0.0)),
        braking=braking,
        flat_out=~braking,
        on_throttle=~braking,
        drs=np.zeros(len(speed), dtype=bool),
    )
    fitted = fit_straight_line(replace(START, cl_a=car.cl_a), samples)
    for name in ("power", "cd_a", "a_accel_max", "a_brake_max", "a_brake_cap"):
        assert getattr(fitted, name) == pytest.approx(getattr(car, name), rel=0.03), name


def test_climb_is_removed_from_acceleration(simulated):
    lap = fake_pole_lap(*simulated)
    lap.speed = np.full(len(lap.car_time), 50.0)
    lap.position[:, 2] = 50.0 * 0.04 * lap.position_time  # subida constante de 4%
    accel = longitudinal_samples([lap])["accel"]
    assert np.median(accel) == pytest.approx(9.81 * 0.04, rel=0.02)


def test_reads_cached_lap(tmp_path, monkeypatch):
    monkeypatch.setattr(openf1, "CACHE_DIR", tmp_path)
    car = dict(date="2025-04-05T06:00:01.500000+00:00", speed=180, throttle=99, brake=0, drs=12)
    place = dict(date="2025-04-05T06:00:02+00:00", x=10, y=-20, z=30)
    data = dict(
        lap=dict(date_start="2025-04-05T06:00:00+00:00", lap_duration=86.983),
        rain_minutes=0,
        car=[car, dict(car, date="2025-04-05T06:00:00.500000+00:00", speed=90, drs=None), car],
        location=[place],
    )
    (tmp_path / f"suzuka_{openf1.SEASON}.json").write_text(json.dumps(data), encoding="utf-8")
    lap = openf1.load_pole_lap("suzuka")
    assert lap.car_time.tolist() == [0.5, 1.5]
    assert lap.speed.tolist() == [25.0, 50.0]
    assert lap.drs_open.tolist() == [False, True]
    assert lap.position.tolist() == [[1.0, -2.0, 3.0]]
