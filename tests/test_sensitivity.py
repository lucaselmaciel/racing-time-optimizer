from dataclasses import replace

import numpy as np
import pytest

from engine import Vehicle, build_track, load_track_csv, optimize_min_curvature, raceline_from_alphas
from engine.geometry import line_shape
from engine.sensitivity import lap_time_sensitivities
from engine.solver import speed_profile

FORMULA = Vehicle(
    name="formula", mass=750.0, power=520_000.0, a_accel_max=13.0, a_brake_max=20.0,
    a_lat_max=17.0, cd_a=1.2, cl_a=3.5, crr=0.012, v_max=95.0,
)
KART = Vehicle(
    name="kart", mass=165.0, power=22_000.0, a_accel_max=8.0, a_brake_max=13.0,
    a_lat_max=18.0, cd_a=0.6, crr=0.015, v_max=40.0,
)

CAPPED = replace(FORMULA, name="capped", a_brake_cap=30.0)


@pytest.fixture(scope="module")
def silverstone():
    return build_track(*load_track_csv("data/tracks/silverstone.csv"))


@pytest.mark.parametrize("vehicle", [FORMULA, KART, CAPPED], ids=lambda v: v.name)
def test_matches_finite_differences(silverstone, vehicle):
    line = raceline_from_alphas(silverstone, *optimize_min_curvature(silverstone), n_samples=1000)
    profile = speed_profile(vehicle, line.kappa, line.ds)
    by_kappa, by_length = lap_time_sensitivities(vehicle, line.kappa, line.ds, profile)

    def lap_time(kappa, ds):
        return speed_profile(vehicle, kappa, ds).lap_time

    angle = 2.0 * np.pi * np.arange(1000) / 1000
    h = 1e-4
    for wave in (1, 2, 5):
        # Variação relativa suave ao longo da volta, sempre positiva.
        change = 1.0 + 0.8 * np.cos(wave * angle)
        measured = (lap_time(line.kappa * (1 + h * change), line.ds) - lap_time(line.kappa * (1 - h * change), line.ds)) / (2 * h)
        assert by_kappa @ (np.abs(line.kappa) * change) == pytest.approx(measured, rel=0.05)
        measured = (lap_time(line.kappa, line.ds * (1 + h * change)) - lap_time(line.kappa, line.ds * (1 - h * change))) / (2 * h)
        assert by_length @ (line.ds * change) == pytest.approx(measured, rel=0.05)


def test_line_shape_gradients(silverstone):
    rng = np.random.default_rng(0)
    offset = rng.uniform(-2.0, 2.0, silverstone.n_points)
    direction = rng.normal(size=silverstone.n_points)
    shape = line_shape(silverstone, offset)
    h = 1e-6
    ahead = line_shape(silverstone, offset + h * direction)
    behind = line_shape(silverstone, offset - h * direction)

    neighbours = (np.roll(direction, 1), direction, np.roll(direction, -1))
    kappa_change = sum(g * d for g, d in zip(shape.kappa_gradient, neighbours))
    assert np.allclose(kappa_change, (ahead.kappa - behind.kappa) / (2 * h), atol=1e-6)
    bending_change = sum(g * d for g, d in zip(shape.bending_gradient, neighbours))
    measured = (ahead.kappa * ahead.root_length - behind.kappa * behind.root_length) / (2 * h)
    assert np.allclose(bending_change, measured, atol=1e-6)
    ds_change = sum(g * d for g, d in zip(shape.ds_gradient, neighbours[1:]))
    assert np.allclose(ds_change, (ahead.ds - behind.ds) / (2 * h), atol=1e-6)
