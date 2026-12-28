import numpy as np
import pytest

from engine import Vehicle, build_track, load_track_csv, raceline_from_alphas, solve
from engine.solver import speed_profile


def make_vehicle(**overrides):
    params = dict(
        name="test",
        mass=1000.0,
        power=300_000.0,
        a_accel_max=10.0,
        a_brake_max=15.0,
        a_lat_max=15.0,
        cd_a=0.0,
        crr=0.0,
        v_max=90.0,
    )
    params.update(overrides)
    return Vehicle(**params)


def centerline_raceline(track, n_ctrl=24):
    s_ctrl = np.linspace(0.0, track.length, n_ctrl, endpoint=False)
    return raceline_from_alphas(track, s_ctrl, np.zeros(n_ctrl))


def test_circle_steady_state(circle_track):
    raceline = centerline_raceline(circle_track)
    vehicle = make_vehicle()
    result = solve(vehicle, raceline)
    v_expected = np.sqrt(vehicle.a_lat_max * 100.0)
    assert np.all(np.abs(result.v - v_expected) / v_expected < 0.1)
    t_expected = raceline.length / v_expected
    assert abs(result.lap_time - t_expected) / t_expected < 0.1


def test_speed_never_exceeds_grip(circle_track):
    raceline = centerline_raceline(circle_track)
    result = solve(make_vehicle(), raceline)
    assert np.all(result.v <= result.v_grip + 1e-6)


def test_more_grip_is_faster(circle_track):
    raceline = centerline_raceline(circle_track)
    slow = solve(make_vehicle(a_lat_max=10.0), raceline)
    fast = solve(make_vehicle(a_lat_max=20.0), raceline)
    assert fast.lap_time < slow.lap_time


def test_more_power_is_faster_on_real_track():
    x, y, w_right, w_left = load_track_csv("data/tracks/silverstone.csv")
    track = build_track(x, y, w_right, w_left)
    s_ctrl = np.linspace(0.0, track.length, 40, endpoint=False)
    raceline = raceline_from_alphas(track, s_ctrl, np.zeros(40), n_samples=800)
    weak = solve(make_vehicle(power=150_000.0), raceline)
    strong = solve(make_vehicle(power=450_000.0), raceline)
    assert strong.lap_time < weak.lap_time


def test_silverstone_laptime_plausible():
    x, y, w_right, w_left = load_track_csv("data/tracks/silverstone.csv")
    track = build_track(x, y, w_right, w_left)
    s_ctrl = np.linspace(0.0, track.length, 60, endpoint=False)
    raceline = raceline_from_alphas(track, s_ctrl, np.zeros(60), n_samples=1000)
    vehicle = make_vehicle(mass=1300.0, power=370_000.0, a_lat_max=14.0, cd_a=1.0, crr=0.012, v_max=85.0)
    result = solve(vehicle, raceline)
    assert 90.0 < result.lap_time < 200.0


def test_time_and_station_cover_the_whole_lap():
    track = build_track(*load_track_csv("data/tracks/silverstone.csv"))
    raceline = centerline_raceline(track)
    result = solve(make_vehicle(), raceline)
    assert result.time[0] == 0.0 and raceline.station[0] == 0.0
    assert np.all(np.diff(result.time) > 0.0) and np.all(np.diff(raceline.station) > 0.0)
    v_last = 0.5 * (result.v[-1] + result.v[0])
    assert result.time[-1] + raceline.ds[-1] / v_last == pytest.approx(result.lap_time)

    # Em cada posição, a linha está sobre a normal da pista naquele ponto.
    x, y = track.position_at(raceline.station)
    tangent_x = -np.interp(raceline.station, track.s, track.normal_y, period=track.length)
    tangent_y = np.interp(raceline.station, track.s, track.normal_x, period=track.length)
    along = (raceline.x - x) * tangent_x + (raceline.y - y) * tangent_y
    assert np.abs(along).max() < 1.0


def reference_speeds(vehicle, kappa, ds, v_grip):
    """Forward-backward escrito direto com as fórmulas de Vehicle, sem otimização."""
    v = v_grip.copy()
    n = len(v)
    for _ in range(2):
        for i in range(n):
            a = vehicle.accel_available(v[i], v[i] ** 2 * abs(kappa[i]))
            v[(i + 1) % n] = np.fmin(v[(i + 1) % n], np.sqrt(v[i] ** 2 + 2.0 * a * ds[i]))
    for _ in range(2):
        for i in range(n - 1, -1, -1):
            j = (i + 1) % n
            a = vehicle.brake_available(v[j], v[j] ** 2 * abs(kappa[j]))
            v[i] = np.fmin(v[i], np.sqrt(v[j] ** 2 + 2.0 * a * ds[i]))
    return v


@pytest.mark.parametrize(
    "overrides",
    [
        dict(cd_a=1.0, crr=0.012),
        dict(mass=750.0, power=520_000.0, cd_a=1.2, cl_a=3.5, crr=0.012),
        dict(mass=165.0, power=22_000.0, cd_a=0.6, crr=0.015, v_max=40.0),
        dict(cl_a=-0.5, cd_a=0.8),
        dict(mass=808.0, power=540_000.0, cd_a=1.2, cl_a=4.5, crr=0.012, a_brake_cap=25.0),
        dict(mass=750.0, power=520_000.0, cd_a=1.2, cl_a=3.5, crr=0.012, air_density=0.93),
    ],
    ids=["no_wing", "downforce", "kart", "lift", "brake_cap", "thin_air"],
)
def test_fast_loop_matches_vehicle_model(overrides):
    track = build_track(*load_track_csv("data/tracks/silverstone.csv"))
    raceline = centerline_raceline(track)
    vehicle = make_vehicle(**overrides)
    profile = speed_profile(vehicle, raceline.kappa, raceline.ds)
    expected = reference_speeds(vehicle, raceline.kappa, raceline.ds, profile.v_grip)
    assert np.allclose(profile.v, expected, rtol=0.0, atol=1e-9)


def test_brake_cap_limits_only_hard_braking():
    speeds = np.array([20.0, 90.0])
    free = make_vehicle(mass=800.0, cl_a=4.5)
    capped = make_vehicle(mass=800.0, cl_a=4.5, a_brake_cap=30.0)
    assert capped.brake_available(speeds, 0.0)[0] == free.brake_available(speeds, 0.0)[0]
    assert capped.brake_available(speeds, 0.0)[1] == pytest.approx(30.0)
    assert free.brake_available(speeds, 0.0)[1] > 50.0


def test_flat_out_lap_stays_at_the_speed_the_engine_sustains(circle_track):
    # Nenhuma curva limita este carro: só o arrasto segura a velocidade, bem abaixo de v_max.
    vehicle = make_vehicle(a_lat_max=200.0, cd_a=1.5, crr=0.01, v_max=140.0)
    result = solve(vehicle, centerline_raceline(circle_track))
    resistance = float(vehicle.drag_decel(result.v[0])) * vehicle.mass
    assert np.ptp(result.v) < 1e-6
    assert result.v[0] < 0.9 * vehicle.v_max
    assert resistance * result.v[0] == pytest.approx(vehicle.power, rel=1e-6)


def test_top_speed_is_v_max_when_power_is_left_over():
    assert make_vehicle(cd_a=0.1, v_max=50.0).top_speed == 50.0
