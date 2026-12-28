from pathlib import Path

import numpy as np
import pytest

from engine import Vehicle, build_track, load_track_csv, optimize_min_curvature, raceline_from_alphas, solve
from engine.geometry import clamp_alphas, lateral_bounds

TRACK_FILES = sorted(Path("data/tracks").glob("*.csv"))


def make_formula():
    return Vehicle(
        name="test", mass=750.0, power=520_000.0, a_accel_max=13.0, a_brake_max=20.0,
        a_lat_max=17.0, cd_a=1.2, cl_a=3.5, crr=0.012, v_max=95.0,
    )


def lateral_offsets(track, raceline):
    """Offset lateral de cada ponto do traçado e o índice da amostra de pista mais próxima."""
    d2 = (raceline.x[:, None] - track.x) ** 2 + (raceline.y[:, None] - track.y) ** 2
    nearest = d2.argmin(axis=1)
    dx = raceline.x - track.x[nearest]
    dy = raceline.y - track.y[nearest]
    return dx * track.normal_x[nearest] + dy * track.normal_y[nearest], nearest


def assert_lap_time_ignores_sampling(track, s_ctrl, alphas):
    coarse, fine = (
        solve(make_formula(), raceline_from_alphas(track, s_ctrl, alphas, n_samples=n)).lap_time
        for n in (600, 2400)
    )
    assert coarse == pytest.approx(fine, rel=0.015)


def test_circle_curvature(circle_track):
    s_ctrl = np.linspace(0.0, circle_track.length, 12, endpoint=False)
    raceline = raceline_from_alphas(circle_track, s_ctrl, np.zeros(12))
    assert np.all(np.abs(raceline.kappa - 0.01) < 0.002)


def test_alpha_changes_radius(circle_track):
    s_ctrl = np.linspace(0.0, circle_track.length, 16, endpoint=False)
    inner = raceline_from_alphas(circle_track, s_ctrl, np.full(16, -4.0))
    outer = raceline_from_alphas(circle_track, s_ctrl, np.full(16, 4.0))
    assert inner.length < outer.length


def test_clamp_alphas(circle_track):
    s_ctrl = np.array([0.0, 100.0, 200.0])
    alphas = np.array([-10.0, 0.0, 10.0])
    clamped = clamp_alphas(circle_track, s_ctrl, alphas, lateral_bounds(circle_track, margin=0.5))
    assert np.all(clamped >= -4.5 - 1e-9)
    assert np.all(clamped <= 4.5 + 1e-9)


def test_requires_three_points(circle_track):
    with pytest.raises(ValueError):
        raceline_from_alphas(circle_track, np.array([0.0, 100.0]), np.zeros(2))


def test_passes_through_control_points():
    track = build_track(*load_track_csv("data/tracks/silverstone.csv"))
    s_ctrl = track.s[::40]
    alphas = np.where(np.arange(len(s_ctrl)) % 2 == 0, 2.0, -2.0)
    raceline = raceline_from_alphas(track, s_ctrl, alphas, n_samples=6000)
    x, y = track.position_at(s_ctrl, alphas)
    distance = np.hypot(raceline.x[:, None] - x, raceline.y[:, None] - y).min(axis=0)
    assert np.all(distance < 0.6)  # metade do espaçamento entre as amostras do traçado


@pytest.mark.parametrize("n_ctrl", [3, 24])
@pytest.mark.parametrize("path", TRACK_FILES, ids=lambda p: p.stem)
def test_raceline_is_legal_and_smooth(path, n_ctrl):
    # Regressão: a linha era cortada na borda da pista, e as quinas do corte
    # faziam o tempo de volta crescer com o número de amostras.
    track = build_track(*load_track_csv(path))
    s_ctrl = np.linspace(0.0, track.length, n_ctrl, endpoint=False)
    alphas = np.zeros(n_ctrl)

    raceline = raceline_from_alphas(track, s_ctrl, alphas, n_samples=2400)
    offsets, nearest = lateral_offsets(track, raceline)
    assert np.all(offsets <= track.w_right[nearest])
    assert np.all(offsets >= -track.w_left[nearest])
    assert np.abs(raceline.kappa).max() < 0.2  # raio mínimo de 5 m
    assert_lap_time_ignores_sampling(track, s_ctrl, alphas)


def test_optimized_lap_time_ignores_sampling():
    track = build_track(*load_track_csv("data/tracks/spa.csv"))
    assert_lap_time_ignores_sampling(track, *optimize_min_curvature(track))


def test_dragging_a_point_changes_lap_time_smoothly():
    # Regressão: com o ajuste interrompido cedo demais, mover o ponto 10 cm
    # fazia o tempo de volta saltar quase 1 s.
    track = build_track(*load_track_csv("data/tracks/spielberg.csv"))
    s_ctrl = np.linspace(0.0, track.length, 24, endpoint=False)
    lap_times = []
    for alpha in np.arange(0.3, 1.1, 0.1):
        alphas = np.zeros(24)
        alphas[7] = alpha
        lap_times.append(solve(make_formula(), raceline_from_alphas(track, s_ctrl, alphas)).lap_time)
    assert np.abs(np.diff(lap_times)).max() < 0.05
