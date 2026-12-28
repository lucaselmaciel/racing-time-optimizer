from dataclasses import replace

import numpy as np
import pytest

from app.seed import VEHICLES
from engine import Vehicle, build_track, car_bounds, load_track_csv, optimize_lap_time, raceline_from_alphas, solve
from engine.wing import TESTED_SIZES, wing_laps, with_wing
from validation import wings

CARS = {vehicle["name"]: Vehicle(**vehicle) for vehicle in VEHICLES}
WINGED = {name: car for name, car in CARS.items() if car.cl_a > 0.0}
F1 = CARS["Fórmula 1 2025"]


def load(name):
    return build_track(*load_track_csv(f"data/tracks/{name}.csv"))


def test_every_bigger_wing_costs_more_drag_than_the_last():
    big = replace(F1, cl_a=100.0, cd_a=100.0)  # longe do arredondamento
    cars = [with_wing(big, size) for size in np.linspace(TESTED_SIZES[0], TESTED_SIZES[-1], 9)]
    cost = np.diff([car.cd_a for car in cars]) / np.diff([car.cl_a for car in cars])
    assert cost[0] > 0.0 and np.all(np.diff(cost) > 0.0)


@pytest.mark.parametrize("car", WINGED.values(), ids=WINGED)
def test_the_wing_of_the_car_is_one_of_the_tested(car):
    assert with_wing(car, 1.0) == car
    assert 0.0 < with_wing(car, TESTED_SIZES[0]).cd_a < car.cd_a + 1e-3 < with_wing(car, TESTED_SIZES[-1]).cd_a + 2e-3


def test_drag_never_becomes_negative():
    assert with_wing(replace(F1, cd_a=0.01), 0.88).cd_a == 0.0


def test_ideal_wing_depends_on_the_track_and_keeps_its_promise():
    ideal = {}
    for name in ("monza", "budapest"):
        track = load(name)
        laps = wing_laps(track, F1, altitude=200.0, grip=1.03)
        best, own = min(laps, key=lambda lap: lap.lap_time), next(lap for lap in laps if lap.cl_a == F1.cl_a)
        ideal[name] = best.cl_a / F1.cl_a

        def optimized(wing):
            car = replace(F1, cl_a=wing.cl_a, cd_a=wing.cd_a).on_track(200.0, 1.03)
            line = raceline_from_alphas(track, *optimize_lap_time(track, car), n_samples=2400, bounds=car_bounds(track, car))
            return solve(car, line).lap_time

        gain = optimized(own) - optimized(best)
        assert gain > 0.05 and gain == pytest.approx(own.lap_time - best.lap_time, abs=0.15)
        # No traçado feito para a asa do carro, a menor de todas pareceria mais lenta do que é.
        assert laps[0].lap_time == pytest.approx(optimized(laps[0]), abs=0.1)
    assert ideal["monza"] < 0.97 and ideal["budapest"] > 1.05


def test_a_car_without_wing_is_refused(circle_track):
    with pytest.raises(ValueError, match="não tem asa"):
        wing_laps(circle_track, replace(F1, cl_a=0.0), altitude=0.0, grip=1.0)


def test_drag_of_each_track_is_recovered_from_the_accelerations():
    rng, teams = np.random.default_rng(0), ["A", "B", "C"]
    power, drag = {"A": 5.8e5, "B": 6.0e5, "C": 6.1e5}, {"low": (1.2, 1.0), "high": (1.7, 1.3)}
    samples = {
        track: [
            (team, v, power[team] / (wings.CAR.mass * v) - 0.5 * wings.RHO_AIR * 0.9 * cd_a[opened] * v**2 / wings.CAR.mass
             - wings.CAR.crr * wings.G + rng.normal(0.0, 0.3), bool(opened), 0.9)
            for team in teams for opened in (0, 1) for v in rng.uniform(56.0, 92.0, 200)
        ]
        for track, cd_a in drag.items()
    }
    assert wings.drag_by_track(samples, teams) == pytest.approx([1.2, 1.7], abs=0.05)
