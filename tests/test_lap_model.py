import numpy as np
import pytest

from app.seed import VEHICLES
from engine import Vehicle, build_track, load_track_csv, optimize_min_curvature, raceline_from_alphas
from engine.geometry import fill_alphas, line_shape
from engine.lap_model import driven_curvature, linearize_lap
from engine.lap_qp import _gather
from engine.solver import speed_profile

CARS = {spec["name"]: Vehicle(**spec) for spec in VEHICLES}


@pytest.fixture(scope="module")
def silverstone():
    return build_track(*load_track_csv("data/tracks/silverstone.csv"))


@pytest.fixture(scope="module")
def offset(silverstone):
    return fill_alphas(silverstone, *optimize_min_curvature(silverstone))


def lap_time(shape, v):
    return float(np.sum(2.0 * shape.ds / (v + np.roll(v, -1))))


@pytest.mark.parametrize("name", ["Fórmula 1 2025", "GT (grip moderado)", "Kart (racing)"])
def test_model_matches_finite_differences(silverstone, offset, name):
    car = CARS[name]
    shape = line_shape(silverstone, offset)
    v = 0.97 * speed_profile(car, shape.kappa, shape.ds).v
    model = linearize_lap(car, shape, v)

    # Um passo pequeno e suave na linha e na velocidade.
    phase = 2.0 * np.pi * np.arange(silverstone.n_points) / silverstone.n_points
    x = 1e-4 * np.column_stack([np.sin(9.0 * phase), 0.02 * np.cos(7.0 * phase)])
    moved = line_shape(silverstone, offset + x[:, 0])
    moved_v = np.sqrt(v**2 + x[:, 1] * model.speed_scale)
    after = linearize_lap(car, moved, moved_v)

    change = lap_time(moved, moved_v) - lap_time(shape, v)
    assert float(np.sum(model.linear * x)) == pytest.approx(change, rel=1e-2)

    # Tangentes à elipse (tração e freada) e potência: a folga cai o que o modelo prevê.
    predicted = -(model.rows @ _gather(x)[:, :, None])[:, :, 0]
    for index in (0, 5, 10):
        slack, new_slack = model.limits[:, index], after.limits[:, index]
        loose = (slack > 0.02) & (slack < 0.95)
        assert loose.sum() > 50
        error = np.abs(new_slack - slack - predicted[:, index])[loose]
        assert error.max() < 0.02 * np.abs(predicted[loose, index]).max()


def test_driven_curvature_sees_the_spline_peaks(silverstone):
    # Pontos em zigue-zague: a curvatura muda de inclinação de repente em cada um.
    s_ctrl = np.linspace(0.0, silverstone.length, 100, endpoint=False)
    alphas = np.where(np.arange(100) % 2 == 0, 0.6, -0.6)
    shape = line_shape(silverstone, fill_alphas(silverstone, s_ctrl, alphas))
    line = raceline_from_alphas(silverstone, s_ctrl, alphas, n_samples=20_000)
    nodes = np.arange(0, 1000, 10)
    real = np.interp(silverstone.s[nodes], line.station, line.kappa)
    driven_error = np.abs(driven_curvature(shape)[nodes] - real)
    sampled_error = np.abs(shape.kappa[nodes] - real)
    assert driven_error.mean() < 0.25 * sampled_error.mean()
