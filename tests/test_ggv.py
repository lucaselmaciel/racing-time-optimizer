import numpy as np

from engine import Vehicle, raceline_from_alphas, solve
from engine.vehicle import RHO_AIR, air_density


def make_vehicle(**overrides):
    params = dict(
        name="test",
        mass=750.0,
        power=520_000.0,
        a_accel_max=13.0,
        a_brake_max=20.0,
        a_lat_max=17.0,
        cd_a=1.2,
        cl_a=0.0,
        crr=0.012,
        v_max=95.0,
    )
    params.update(overrides)
    return Vehicle(**params)


def test_no_downforce_is_constant_gg():
    v = make_vehicle(cl_a=0.0)
    speeds = np.array([10.0, 50.0, 90.0])
    assert np.allclose(v.load_factor(speeds), 1.0)
    assert np.allclose(v.a_lat_at(speeds), v.a_lat_max)


def test_load_factor_grows_with_speed():
    v = make_vehicle(cl_a=3.5)
    assert v.load_factor(0.0) == 1.0
    lf_70 = float(v.load_factor(70.0))
    assert lf_70 > 2.0
    assert float(v.a_lat_at(70.0)) > 2.0 * v.a_lat_max


def test_downforce_faster_in_corners(circle_track):
    s_ctrl = np.linspace(0.0, circle_track.length, 24, endpoint=False)
    raceline = raceline_from_alphas(circle_track, s_ctrl, np.zeros(24))
    no_wing = solve(make_vehicle(cl_a=0.0), raceline)
    winged = solve(make_vehicle(cl_a=3.5), raceline)
    assert winged.lap_time < no_wing.lap_time
    assert winged.v.mean() > no_wing.v.mean()


def test_grip_speed_fixed_point_converges(circle_track):
    s_ctrl = np.linspace(0.0, circle_track.length, 24, endpoint=False)
    raceline = raceline_from_alphas(circle_track, s_ctrl, np.zeros(24))
    vehicle = make_vehicle(cl_a=2.0, v_max=200.0)
    result = solve(vehicle, raceline)
    mid = len(result.v) // 2
    v = result.v[mid]
    kappa = abs(raceline.kappa[mid])
    assert abs(v**2 * kappa - float(vehicle.a_lat_at(v))) / float(vehicle.a_lat_at(v)) < 0.05


def test_air_gets_thinner_with_altitude():
    assert air_density(0.0) == RHO_AIR
    # Na Cidade do México a pressão é de uns 780 hPa, contra 1013 hPa no nível do mar.
    assert abs(air_density(2234.0) / RHO_AIR - 780.0 / 1013.0) < 0.01
    densities = [air_density(h) for h in (-50.0, 0.0, 200.0, 700.0, 2200.0)]
    assert densities == sorted(densities, reverse=True)


def test_thin_air_is_faster_on_straights_and_slower_in_corners(circle_track):
    low, high = make_vehicle(cl_a=3.5), make_vehicle(cl_a=3.5, air_density=air_density(2234.0))
    assert high.top_speed > low.top_speed + 5.0
    assert high.accel_available(80.0, 0.0) > low.accel_available(80.0, 0.0) + 0.5
    assert float(high.a_lat_at(0.0)) == float(low.a_lat_at(0.0))
    line = raceline_from_alphas(circle_track, np.linspace(0.0, circle_track.length, 24, endpoint=False), np.zeros(24))
    assert solve(high, line).lap_time > solve(low, line).lap_time


def test_track_grip_changes_everything_the_tyre_does():
    car = make_vehicle(cl_a=3.5, a_brake_cap=30.0)
    same = car.on_track(0.0, 1.0)
    assert same == car
    grippy = car.on_track(0.0, 1.1)
    assert np.isclose(grippy.a_lat_at(60.0), 1.1 * car.a_lat_at(60.0))
    for speed in (20.0, 80.0):
        drag = car.drag_decel(speed)  # não depende do asfalto
        assert np.isclose(grippy.drag_decel(speed), drag)
        assert np.isclose(grippy.brake_available(speed, 0.0) - drag, 1.1 * (car.brake_available(speed, 0.0) - drag))
    assert (grippy.power, grippy.top_speed) == (car.power, car.top_speed)
    assert make_vehicle().on_track(0.0, 1.1).a_brake_cap is None
