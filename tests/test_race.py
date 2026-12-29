import json
from collections import Counter
from datetime import datetime, timezone

import httpx
import numpy as np
import pytest

from app import track_data
from app.seed import DATA_DIR
from validation import openf1, race

WEAR, GAIN, PIT_LOSS, LAPS = 0.08, 0.05, 22.0, 50
START = 1_700_000_000


def simulate(stops, late=0, safety_car=()):
    """Voltas e pneus como a OpenF1 os entrega. `stops`: em que voltas cada carro para; `late`: quantas voltas a
    menos a numeração dos pneus tem."""
    rng = np.random.default_rng(1)
    laps, stints = [], []
    for car, own_stops in enumerate(stops, start=1):
        edges = [0, *own_stops, LAPS]
        clock = START
        for number, (first, last) in enumerate(zip(edges, edges[1:])):
            compound = "MEDIUM" if number % 2 == 0 else "HARD"
            stints.append([car, number + 1, first + 1 - (late if first else 0), last - (late if last < LAPS else 0), compound, 0])
            for lap in range(first + 1, last + 1):
                time = 90.0 + 0.1 * car - GAIN * lap + WEAR * (lap - first - 1) + 0.3 * (compound == "HARD") + rng.normal(0, 0.05)
                time += 0.4 * PIT_LOSS * (lap == last < LAPS) + 0.6 * PIT_LOSS * (lap == first + 1 > 1) + 30.0 * (lap in safety_car)
                from_pits = lap == first + 1 and lap > 1
                laps.append([car, lap, _iso(clock), time, from_pits])
                clock += time
    return dict(track="monza", season=2024, laps=laps, stints=stints)


def _iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()


STOPS = [(18 + car % 7, 34 + car % 5) if car % 2 else (24 + car % 6,) for car in range(16)]


@pytest.mark.parametrize("late", [0, 1])
def test_recovers_wear_gain_and_pit_loss(late):
    fit = race.analyse(race.build_race(**simulate(STOPS, late=late)))
    assert fit.wear == pytest.approx(WEAR, abs=0.004)
    assert fit.gain == pytest.approx(GAIN, abs=0.004)
    assert fit.pit_loss == pytest.approx(PIT_LOSS, abs=1.0)
    assert fit.laps == LAPS and sum(fit.stops.values()) == 10
    assert set(fit.stops) == {1, 2}


def test_laps_behind_the_safety_car_do_not_count():
    sim = race.build_race(**simulate(STOPS, safety_car=range(28, 33)))
    assert race.slow_laps(sim)[27:34].all() and not race.slow_laps(sim)[36:46].any()
    assert race.fit_wear(sim)[0] == pytest.approx(WEAR, abs=0.006)


def test_only_real_tire_changes_are_stops():
    # O carro 1 para na volta 20; depois, passa pelos boxes atrás do safety car com o mesmo jogo.
    raw = simulate([(20,)] * 3)
    for row in raw["laps"]:
        if row[0] == 1 and row[1] == 41:
            row[4] = True
    raw["stints"] = [row for row in raw["stints"] if row[:2] != [1, 2]] + [[1, 2, 21, 40, "HARD", 0], [1, 3, 41, 50, "HARD", 20]]
    sim = race.build_race(**raw)
    assert np.flatnonzero(sim.new_tires[0]).tolist() == [21]
    assert race.count_stops(sim) == Counter({1: 3})
    # Com a corrida parada, trocar de pneu não custa tempo: não é uma parada.
    for row in raw["laps"]:
        if row[1] == 20:
            row[3] = 1500.0
    assert race.count_stops(race.build_race(**raw)) == Counter({0: 3})


def test_the_first_ten_are_those_who_finish_first():
    raw = simulate([(25,)] * 12)
    raw["laps"] = [row for row in raw["laps"] if not (row[0] == 1 and row[1] > 48)]  # o carro 1, o mais rápido, abandona
    assert race.build_race(**raw).top_ten == list(range(1, 11))


def test_races_with_rain_tires_are_left_out():
    raw = simulate([(25,)] * 4)
    assert race.is_dry(race.build_race(**raw))
    raw["stints"][0][4] = "INTERMEDIATE"
    assert not race.is_dry(race.build_race(**raw))


def test_more_wear_asks_for_more_stops():
    assert race.race_cost(1, 5, 0.5, 20.0) == 20.0 + 0.5 * (0 + 1 + 2 + 0 + 1)
    assert [race.best_stops(57, wear, 23.0) for wear in (0.0, 0.05, 0.12, 0.2)] == [1, 1, 2, 3]


def test_forecast_uses_the_other_seasons_of_the_track():
    fit = lambda track, season, wear, loss: race.RaceFit(track, season, 50, wear, 0.05, loss, Counter({1: 10}))
    fits = [fit("spa", 2023, 0.1, 18.0), fit("spa", 2024, 0.06, None), fit("spa", 2025, 0.02, 20.0), fit("monza", 2024, 0.04, 25.0)]
    assert race.forecast(fits[1], fits) == pytest.approx((0.06, 19.0))
    assert race.forecast(fits[3], fits) == pytest.approx((0.06, 19.0))  # sem outro ano, valem as outras pistas


def test_race_laps_skip_cancelled_races_and_come_from_the_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(openf1, "CACHE_DIR", tmp_path)

    def answer(client, path):
        if path.startswith("/sessions"):
            return [dict(session_key=key, circuit_short_name=circuit, session_name=name)
                    for key, circuit, name in ((1, "Suzuka", "Race"), (2, "Monza", "Race"), (3, "Monaco", "Race"), (4, "Suzuka", "Sprint"))]
        if path == "/laps?session_key=2":
            raise httpx.HTTPStatusError("404", request=None, response=httpx.Response(404))
        if path == "/laps?session_key=1":
            return [dict(driver_number=4, lap_number=1, date_start=None, lap_duration=None, is_pit_out_lap=None)]
        assert path == "/stints?session_key=1"
        return [dict(driver_number=4, stint_number=1, lap_start=1, lap_end=9, compound="HARD", tyre_age_at_start=2)]

    monkeypatch.setattr(openf1, "_get", answer)
    first = openf1.race_laps(["suzuka", "monza"], (2024,))
    assert first == [dict(track="suzuka", season=2024, laps=[[4, 1, None, None, False]], stints=[[4, 1, 1, 9, "HARD", 2]])]
    monkeypatch.setattr(openf1, "_get", None)
    assert openf1.race_laps(["suzuka", "monza"], (2024,)) == first


def test_race_facts_come_from_the_measured_races():
    known = json.loads(track_data.RACE_FILE.read_text(encoding="utf-8"))
    assert set(known) <= {file.stem.replace("_", " ").title() for file in DATA_DIR.glob("*.csv")}
    for name, facts in known.items():
        assert 40 <= facts["laps"] <= 80 and 15 < facts["pit_loss"] < 30
        assert all(0.0 < wear < 0.2 for wear in facts["wear"].values())
        low, high = min(facts["wear"].values()), max(facts["wear"].values())
        assert low <= track_data.race_facts(name, 5000.0)["typical_wear"] <= high
    # Sem corridas medidas, as voltas saem da distância de um GP, e o resto, da média.
    other = track_data.race_facts("Norisring", 2300.0)
    assert (other["laps"], other["wear"]) == (133, {})
    assert 18 < other["pit_loss"] < 26 and 0.03 < other["typical_wear"] < 0.1
