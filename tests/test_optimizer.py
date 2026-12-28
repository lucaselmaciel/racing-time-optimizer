from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from app.seed import VEHICLES
from engine import (
    Vehicle,
    build_track,
    load_track_csv,
    optimize_lap_time,
    optimize_min_curvature,
    raceline_from_alphas,
    solve,
)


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
    return solve(vehicle, raceline_from_alphas(track, s_ctrl, alphas)).lap_time


@pytest.mark.parametrize("path", sorted(Path("data/tracks").glob("*.csv")), ids=lambda p: p.stem)
def test_lap_time_beats_other_lines(path):
    track = build_track(*load_track_csv(path))
    optimized = lap_time(track, GT, *optimize_lap_time(track, GT))
    # Traçado padrão do seed: 24 pontos na center line.
    s_default = np.linspace(0.0, track.length, 24, endpoint=False)
    assert optimized < lap_time(track, GT, s_default, np.zeros(24))
    assert optimized < lap_time(track, GT, *optimize_min_curvature(track, margin=0.5))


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


def test_margin_below_the_drawn_one_changes_nothing():
    # A linha nunca é desenhada a menos de EDGE_MARGIN da borda.
    track = build_track(*load_track_csv("data/tracks/spa.csv"))
    s_default, default = optimize_lap_time(track, GT)
    s_zero, zero = optimize_lap_time(track, GT, margin=0.0)
    assert np.array_equal(s_zero, s_default)
    assert np.array_equal(zero, default)


@pytest.mark.parametrize("n_ctrl", [12, 40, 96])
def test_lap_time_respects_budget_and_bounds(n_ctrl):
    track = build_track(*load_track_csv("data/tracks/spa.csv"))
    s_ctrl, alphas = optimize_lap_time(track, GT, n_ctrl=n_ctrl, margin=1.0)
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
