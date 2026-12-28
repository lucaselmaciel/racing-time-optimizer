from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from app.seed import VEHICLES
from engine import (
    Vehicle,
    build_track,
    car_bounds,
    load_track_csv,
    optimize_lap_time,
    optimize_min_curvature,
    raceline_from_alphas,
    solve,
)
from engine.geometry import fill_alphas


def test_circle_pushes_outward(circle_track):
    s_ctrl, alphas = optimize_min_curvature(circle_track, n_ctrl=24)
    assert np.all(alphas > 3.0)


def test_respects_track_bounds(circle_track):
    s_ctrl, alphas = optimize_min_curvature(circle_track, margin=1.0)
    w_right, w_left = circle_track.widths_at(s_ctrl)
    assert np.all(alphas <= w_right - 1.0 + 1e-6)
    assert np.all(alphas >= -(w_left - 1.0) - 1e-6)


def test_optimized_lap_beats_centerline():
    x, y, w_right, w_left = load_track_csv("data/tracks/silverstone.csv")
    track = build_track(x, y, w_right, w_left)
    vehicle = Vehicle(
        name="test", mass=1300.0, power=370_000.0, a_accel_max=9.0,
        a_brake_max=16.0, a_lat_max=14.0, cd_a=1.0, crr=0.012, v_max=85.0,
    )
    n = 48
    s_center = np.linspace(0.0, track.length, n, endpoint=False)
    center = solve(vehicle, raceline_from_alphas(track, s_center, np.zeros(n)))

    s_ctrl, alphas = optimize_min_curvature(track)
    optimized = solve(vehicle, raceline_from_alphas(track, s_ctrl, alphas))

    assert optimized.lap_time < center.lap_time


FORMULA = Vehicle(
    name="formula", mass=750.0, power=520_000.0, a_accel_max=13.0, a_brake_max=20.0,
    a_lat_max=17.0, cd_a=1.2, cl_a=3.5, crr=0.012, v_max=95.0,
)
GT = Vehicle(
    name="gt", mass=1300.0, power=370_000.0, a_accel_max=9.0, a_brake_max=14.0,
    a_lat_max=13.0, cd_a=1.0, cl_a=1.2, crr=0.012, v_max=85.0,
)
KART = Vehicle(
    name="kart", mass=165.0, power=22_000.0, a_accel_max=8.0, a_brake_max=13.0,
    a_lat_max=18.0, cd_a=0.6, crr=0.015, v_max=40.0,
)


def lap_time(track, vehicle, s_ctrl, alphas):
    return solve(vehicle, raceline_from_alphas(track, s_ctrl, alphas, bounds=car_bounds(track, vehicle))).lap_time


@pytest.mark.parametrize("path", sorted(Path("data/tracks").glob("*.csv")), ids=lambda p: p.stem)
def test_lap_time_beats_other_lines(path):
    track = build_track(*load_track_csv(path))
    optimized = lap_time(track, GT, *optimize_lap_time(track, GT))
    # Traçado padrão do seed: 24 pontos na center line.
    s_default = np.linspace(0.0, track.length, 24, endpoint=False)
    assert optimized < lap_time(track, GT, s_default, np.zeros(24))
    assert optimized < lap_time(track, GT, *optimize_min_curvature(track, margin=GT.edge_margin))


def test_each_car_is_faster_on_its_own_line():
    track = build_track(*load_track_csv("data/tracks/silverstone.csv"))
    formula_line = optimize_lap_time(track, FORMULA)
    kart_line = optimize_lap_time(track, KART)
    assert lap_time(track, FORMULA, *formula_line) < lap_time(track, FORMULA, *kart_line) - 1.0
    assert lap_time(track, KART, *kart_line) < lap_time(track, KART, *formula_line)


@pytest.mark.parametrize("name", ["melbourne", "silverstone", "spielberg"])
def test_tiny_car_changes_do_not_change_the_lap(name):
    # Mudar o carro em até 0,5% quase não muda a melhor linha. Antes, a busca travava em
    # pontos diferentes, e estas pistas variavam cerca de 1%.
    track = build_track(*load_track_csv(f"data/tracks/{name}.csv"))
    car = Vehicle(**next(spec for spec in VEHICLES if spec["name"] == "Fórmula 1 2025"))
    times = [lap_time(track, car, *optimize_lap_time(track, car))]
    for seed in range(4):
        rng = np.random.default_rng(seed)
        nudged = replace(car, **{
            field: getattr(car, field) * (1.0 + 5e-3 * rng.uniform(-1.0, 1.0))
            for field in ("mass", "power", "a_accel_max", "a_brake_max", "a_lat_max", "cd_a")
        })
        times.append(lap_time(track, car, *optimize_lap_time(track, nudged)))
    assert max(times) < 1.0025 * min(times)


@pytest.mark.parametrize("width", [0.7, 2.0, 3.0])
def test_whole_car_stays_on_track_and_uses_all_of_it(width):
    track = build_track(*load_track_csv("data/tracks/brands_hatch.csv"))
    car = replace(GT, width=width)
    line = raceline_from_alphas(track, *optimize_lap_time(track, car), n_samples=6000, bounds=car_bounds(track, car))
    x, y = track.position_at(line.station, np.zeros(len(line.station)))
    offset = np.hypot(line.x - x, line.y - y)
    w_right, w_left = track.widths_at(line.station)
    # Pela distância ao centro não se sabe o lado; vale o mais largo dos dois.
    room = np.maximum(w_right, w_left) - 0.5 * width - offset
    assert room.min() > -0.05
    assert room.min() < 0.05


def test_car_leaves_the_track_only_over_the_kerbs():
    track = build_track(*load_track_csv("data/tracks/spa.csv"))
    car = replace(GT, width=2.0, kerb_use=1.0)
    s_ctrl, alphas = optimize_lap_time(track, car)
    offset = fill_alphas(track, s_ctrl, alphas, car_bounds(track, car))
    over_right, over_left = offset + 1.0 - track.w_right, -offset + 1.0 - track.w_left
    assert np.all(over_right <= track.kerb_right + 1e-6)
    assert np.all(over_left <= track.kerb_left + 1e-6)
    assert max(over_right.max(), over_left.max()) > 0.9  # e usa tudo o que pode


@pytest.mark.parametrize("name", ["norisring", "shanghai"])
def test_kerbs_never_make_the_lap_slower(name):
    # Regressão: nos grampos mais fechados, os pontos da linha se amontoavam por cima da zebra
    # de dentro, e a volta saía até 3,5% mais lenta.
    track = build_track(*load_track_csv(f"data/tracks/{name}.csv"))
    cars = [replace(GT, width=2.0, kerb_use=use) for use in (0.0, 1.0)]
    without, with_kerbs = (lap_time(track, car, *optimize_lap_time(track, car)) for car in cars)
    assert with_kerbs < without


def test_one_side_of_a_narrow_car_stays_on_the_track():
    track = build_track(*load_track_csv("data/tracks/spa.csv"))
    lower, upper = car_bounds(track, replace(GT, width=0.7, kerb_use=1.5))
    assert np.all(upper <= track.w_right + 0.35 + 1e-9)
    assert np.all(lower >= -track.w_left - 0.35 - 1e-9)


def test_wider_car_is_slower():
    track = build_track(*load_track_csv("data/tracks/brands_hatch.csv"))
    times = [lap_time(track, car, *optimize_lap_time(track, car)) for car in (replace(GT, width=w) for w in (0.7, 1.4, 2.0))]
    assert times[0] < times[1] < times[2]


@pytest.mark.parametrize("n_ctrl", [12, 40, 96])
def test_lap_time_respects_budget_and_bounds(n_ctrl):
    track = build_track(*load_track_csv("data/tracks/spa.csv"))
    s_ctrl, alphas = optimize_lap_time(track, replace(GT, width=2.0), n_ctrl=n_ctrl)
    assert 3 <= len(s_ctrl) <= n_ctrl
    assert np.all(np.diff(s_ctrl) > 0)
    w_right, w_left = track.widths_at(s_ctrl)
    assert np.all(alphas <= w_right - 1.0 + 1e-6)
    assert np.all(alphas >= -(w_left - 1.0) - 1e-6)


@pytest.mark.parametrize("overrides", [dict(v_max=0.0), dict(cl_a=-5.0), dict(power=1.0), dict(a_lat_max=0.1)])
def test_lap_time_survives_odd_vehicles(circle_track, overrides):
    # O painel da UI deixa digitar qualquer valor.
    s_ctrl, alphas = optimize_lap_time(circle_track, replace(GT, **overrides))
    assert len(s_ctrl) >= 3
    assert np.all(np.isfinite(alphas))
