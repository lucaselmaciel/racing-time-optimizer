from dataclasses import replace

import numpy as np
import pytest

from app.seed import VEHICLES
from engine import Vehicle, build_track, car_bounds, load_track_csv, optimize_lap_time, raceline_from_alphas, solve
from engine.gains import improvement_steps, lap_gains

CARS = {vehicle["name"]: Vehicle(**vehicle) for vehicle in VEHICLES}
F1 = CARS["Fórmula 1 2025"]


@pytest.fixture(scope="module")
def monza():
    return build_track(*load_track_csv("data/tracks/monza.csv"))


def best_line(track, car):
    return raceline_from_alphas(track, *optimize_lap_time(track, car), n_samples=2400, bounds=car_bounds(track, car))


@pytest.fixture(scope="module")
def monza_line(monza):
    return best_line(monza, F1)


@pytest.mark.parametrize("car", CARS.values(), ids=CARS)
def test_steps_are_about_two_percent_and_round(car):
    steps = improvement_steps(car)
    for field, step in steps.items():
        reference = max(car.cl_a, car.cd_a) if field == "cl_a" else getattr(car, field)
        assert 0.017 < abs(step) / reference < 0.023, field
        shown = abs(step) * (3.6 if field == "v_max" else 1.0)
        assert float(f"{shown:.2g}") == pytest.approx(shown), field
    assert {field for field, step in steps.items() if step < 0} == {"mass", "cd_a", "crr"}
    assert ("a_brake_cap" in steps) == (car.a_brake_cap is not None)


def test_a_parameter_that_is_already_zero_has_no_step():
    assert not {"cd_a", "crr", "cl_a"} & set(improvement_steps(replace(F1, cd_a=0.0, crr=0.0, cl_a=0.0)))


def test_gains_are_what_the_lap_really_changes(monza_line):
    gains = lap_gains(F1, monza_line, altitude=189.0, grip=1.05)
    assert [gain.lap_delta for gain in gains] == sorted(gain.lap_delta for gain in gains)
    today = solve(F1.on_track(189.0, 1.05), monza_line).lap_time
    for gain in gains:
        car = replace(F1, **{gain.field: getattr(F1, gain.field) + gain.step})
        assert solve(car.on_track(189.0, 1.05), monza_line).lap_time - today == pytest.approx(gain.lap_delta, abs=1e-9)


def test_answer_depends_on_the_track_and_on_the_car(monza_line, circle_track):
    circle = raceline_from_alphas(circle_track, np.linspace(0.0, circle_track.length, 24, endpoint=False), np.zeros(24))
    first = lambda car, line: lap_gains(car, line, 0.0, 1.0)[0].field
    delta = lambda car, line, field: next(g.lap_delta for g in lap_gains(car, line, 0.0, 1.0) if g.field == field)
    # Um kart em Monza vive de motor; num círculo, só o grip importa.
    assert first(CARS["Kart (racing)"], monza_line) in ("power", "cd_a")
    assert first(F1, circle) == "a_lat_max"
    assert delta(F1, monza_line, "power") < -0.1 and abs(delta(F1, circle, "power")) < 0.01


def test_same_line_is_as_good_as_optimizing_again(monza, monza_line):
    today = solve(F1, monza_line).lap_time
    grip = next(gain for gain in lap_gains(F1, monza_line, 0.0, 1.0) if gain.field == "a_lat_max")
    better = replace(F1, a_lat_max=F1.a_lat_max + grip.step)
    again = solve(better, best_line(monza, better)).lap_time - today
    assert grip.lap_delta < -0.2 and abs(grip.lap_delta - again) < 0.1
