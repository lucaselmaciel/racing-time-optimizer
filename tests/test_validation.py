import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from app.seed import VEHICLES
from engine import Vehicle, build_track, load_track_csv, optimize_min_curvature, raceline_from_alphas, solve
from engine.vehicle import RHO_AIR
from validation import openf1
from app.track_data import OFFICIAL_SECTORS, SURFACE_GRIP
from validation.alignment import real_speed_on_track, slowest_points
from validation.calibrate import START, cornering_grip, fit_cornering_grip, fit_straight_line
from validation.comparison import MAX_BEYOND_EDGE, longitudinal_samples, sector_times
from validation import grip, rain
from validation.poles import CAR, SAMPLES, pole_trace
from validation.sectors import clock_lag, official_starts


FORMULA = Vehicle(**VEHICLES[0])


@pytest.fixture(scope="module")
def suzuka():
    return build_track(*load_track_csv("data/tracks/suzuka.csv"))


@pytest.fixture(scope="module")
def simulated(suzuka):
    line = raceline_from_alphas(suzuka, *optimize_min_curvature(suzuka), n_samples=2400)
    return line, solve(FORMULA, line)


def test_each_team_is_represented_by_its_best_lap(monkeypatch):
    lap = lambda driver, time, out=False: dict(
        driver_number=driver, lap_duration=time, date_start="2025-09-06T14:00:00+00:00", is_pit_out_lap=out)
    answers = {
        "/drivers": [dict(driver_number=d, team_name=team) for d, team in ((1, "A"), (2, "A"), (3, "B"))],
        "/laps": [lap(1, 80.0), lap(2, 79.5), lap(2, None), lap(3, 78.0, out=True), lap(3, 81.0)],
        "/car_data": [dict(date="2025-09-06T14:00:01+00:00", speed=300, throttle=100, brake=0, drs=12)],
    }
    monkeypatch.setattr(openf1, "_get", lambda client, path: answers[path.split("?")[0]])
    teams = openf1._download_teams(None, 9)
    assert {team: data["lap"] for team, data in teams.items()} == {"A": 79.5, "B": 81.0}
    assert teams["A"]["car"] == [["2025-09-06T14:00:01+00:00", 300, 100, 0, 12]]


SUZUKA_LENGTH = build_track(*load_track_csv("data/tracks/suzuka.csv")).length
# Onde a velocidade muda depressa, para ela localizar as divisas no tempo.
SECTOR_STARTS = np.array([5700.0, 2150.0, 4650.0])


def fake_pole_lap(line, result, start=SECTOR_STARTS[0], lag=0.15, detour=0.0, late=0.0):
    """Volta do modelo como a OpenF1 a entregaria: ~4 amostras por segundo, outro sistema de
    coordenadas, largada em outro ponto e os dois canais fora de sincronia. O relógio da volta atrasa `late`."""
    rng = np.random.default_rng(0)
    offset = np.interp(start, line.station, result.time) + late

    def at(clock, values):
        return np.interp((clock + offset) % result.lap_time, result.time, values, period=result.lap_time)

    car_time = np.arange(-3.0, result.lap_time + 3.0, 0.27)
    position_time = np.arange(-2.9, result.lap_time + 3.0, 0.26)
    z = at(position_time + lag, line.x) + 1j * at(position_time + lag, line.y)
    # Um desvio no meio da volta imita um trecho que mudou de traçado.
    middle = np.abs(position_time - 0.5 * result.lap_time) < 6.0
    z = z + np.where(middle, detour, 0.0)
    z = z * np.exp(1j * 2.1) + (1500.0 - 700.0j)
    noise = rng.normal(0.0, 0.3, (len(z), 2))
    return openf1.PoleLap(
        lap_time=result.lap_time,
        rain=False,
        car_time=car_time,
        speed=np.round(at(car_time, result.v) * 3.6) / 3.6,
        throttle=np.zeros(len(car_time)),
        brake=np.zeros(len(car_time)),
        drs_open=np.zeros(len(car_time), dtype=bool),
        position_time=position_time,
        position=np.column_stack([z.real + noise[:, 0], z.imag + noise[:, 1], np.zeros(len(z))]),
        sectors=sector_times(line.station, result.time, result.lap_time, SUZUKA_LENGTH, SECTOR_STARTS),
        sector_speeds=np.interp(SECTOR_STARTS[1:], line.station, result.v),
    )


def test_recovers_speed_from_rotated_and_shifted_lap(suzuka, simulated):
    line, result = simulated
    real = real_speed_on_track(suzuka, fake_pole_lap(line, result))
    expected = np.interp(real.station, line.station, result.v)
    error = np.abs(real.speed - expected) * 3.6
    assert real.beyond_edge < 4.0
    assert np.median(error) < 2.0
    # O que o relatório usa: a velocidade mínima de cada curva.
    corners = slowest_points(expected)
    assert len(corners) >= 5
    assert np.abs(real.speed[corners] - expected[corners]).max() * 3.6 < 6.0


def test_flags_a_track_whose_layout_changed(suzuka, simulated):
    line, result = simulated
    real = real_speed_on_track(suzuka, fake_pole_lap(line, result, detour=40.0))
    assert real.beyond_edge > 2.0 * MAX_BEYOND_EDGE


def test_slowest_points_ignores_small_lifts_and_wraps_around():
    s = np.arange(1000)
    dip = lambda center, depth: depth * np.exp(-(((s - center + 500) % 1000 - 500) / 30.0) ** 2)
    speed = 80.0 - dip(5, 40.0) - dip(400, 30.0) - dip(700, 4.0)
    assert slowest_points(speed).tolist() == [5, 400]


def test_fits_known_cornering_grip():
    model = np.linspace(20.0, 65.0, 60)
    air = np.where(np.arange(60) % 3 == 0, 0.76, 1.0)  # uma em cada três curvas no alto
    # Curvas de mesmo raio, feitas por um carro com grip 20 + 0,006·v² no nível do mar.
    radius = model**2 / FORMULA.a_lat_at(model * np.sqrt(air))
    real = np.sqrt(20.0 / (1.0 / radius - 0.006 * air))
    fast_enough = real < 90.0
    real, model, air = real[fast_enough], model[fast_enough], air[fast_enough]
    assert np.allclose(cornering_grip(FORMULA, real, model, air), 20.0 + 0.006 * air * real**2)
    speeds = np.array([10.0, 50.0, 80.0])
    fitted = fit_cornering_grip(FORMULA, real, model, air)
    assert np.allclose(fitted.a_lat_at(speeds), 20.0 + 0.006 * speeds**2, rtol=0.01)


def test_recovers_a_known_car_from_straight_line_samples():
    car = replace(
        START, power=560_000.0, cd_a=1.1, a_accel_max=10.0, a_brake_max=16.0, a_brake_cap=38.0, cl_a=4.5
    )
    speed = np.tile(np.linspace(20.0, 90.0, 2000), 2)
    braking = np.arange(len(speed)) >= 2000
    # Metade das amostras no nível do mar e metade no alto.
    high, thin = np.arange(len(speed)) % 2 == 0, replace(car, air_density=0.76 * RHO_AIR)
    accel, thin_accel = (
        np.where(braking, -vehicle.brake_available(speed, 0.0), vehicle.accel_available(speed, 0.0))
        for vehicle in (car, thin)
    )
    samples = dict(
        speed=speed,
        air_speed=speed * np.where(high, np.sqrt(0.76), 1.0),
        accel=np.where(high, thin_accel, accel),
        braking=braking,
        flat_out=~braking,
        on_throttle=~braking,
        drs=np.zeros(len(speed), dtype=bool),
    )
    fitted = fit_straight_line(replace(START, cl_a=car.cl_a), samples)
    for name in ("power", "cd_a", "a_accel_max", "a_brake_max", "a_brake_cap"):
        assert getattr(fitted, name) == pytest.approx(getattr(car, name), rel=0.03), name


def test_climb_is_removed_from_acceleration(simulated):
    lap = fake_pole_lap(*simulated)
    lap.speed = np.full(len(lap.car_time), 50.0)
    lap.position[:, 2] = 50.0 * 0.04 * lap.position_time  # subida constante de 4%
    samples = longitudinal_samples([SimpleNamespace(lap=lap, air_density=0.81 * RHO_AIR)])
    assert np.median(samples["accel"]) == pytest.approx(9.81 * 0.04, rel=0.02)
    assert samples["air_speed"] == pytest.approx(0.9 * samples["speed"])


def test_reads_cached_lap(tmp_path, monkeypatch):
    monkeypatch.setattr(openf1, "CACHE_DIR", tmp_path)
    car = dict(date="2025-04-05T06:00:01.500000+00:00", speed=180, throttle=99, brake=0, drs=12)
    place = dict(date="2025-04-05T06:00:02+00:00", x=10, y=-20, z=30)
    data = dict(
        lap=dict(
            date_start="2025-04-05T06:00:00+00:00", lap_duration=86.983, duration_sector_1=30.387,
            duration_sector_2=39.355, duration_sector_3=17.241, i1_speed=288, i2_speed=306,
        ),
        rain_minutes=0,
        car=[car, dict(car, date="2025-04-05T06:00:00.500000+00:00", speed=90, drs=None), car],
        location=[place],
    )
    (tmp_path / f"suzuka_{openf1.SEASON}.json").write_text(json.dumps(data), encoding="utf-8")
    assert openf1._is_cached("suzuka") and not openf1._is_cached("spa")
    lap = openf1.load_pole_lap("suzuka")
    assert lap.sectors.sum() == pytest.approx(lap.lap_time)
    assert lap.sector_speeds.tolist() == [80.0, 85.0]
    assert lap.car_time.tolist() == [0.5, 1.5]
    assert lap.speed.tolist() == [25.0, 50.0]
    assert lap.drs_open.tolist() == [False, True]
    assert lap.position.tolist() == [[1.0, -2.0, 3.0]]


def test_old_cache_without_sectors_is_downloaded_again(tmp_path, monkeypatch):
    monkeypatch.setattr(openf1, "CACHE_DIR", tmp_path)
    old = dict(lap=dict(date_start="2025-04-05T06:00:00+00:00", lap_duration=86.983))
    (tmp_path / f"suzuka_{openf1.SEASON}.json").write_text(json.dumps(old), encoding="utf-8")
    assert not openf1._is_cached("suzuka")


@pytest.mark.parametrize("late", [0.0, 0.5])
def test_finds_the_sector_boundaries_despite_the_clock_lag(suzuka, simulated, late):
    lap = fake_pole_lap(*simulated, late=late)
    lag, error = clock_lag([lap])
    assert lag == pytest.approx(late, abs=0.05)
    assert error * 3.6 < 2.0
    starts = official_starts(suzuka, real_speed_on_track(suzuka, lap), lap, lag)
    assert np.abs(starts - SECTOR_STARTS).max() < 6.0


def test_sector_times_wrap_around_the_start_of_the_map():
    # Volta de 100 m a 10 m/s; o primeiro setor vai dos 90 m aos 30 m da volta seguinte.
    station = np.arange(0.0, 100.0, 5.0)
    times = sector_times(station, station / 10.0, 10.0, 100.0, np.array([90.0, 30.0, 60.0]))
    assert times.tolist() == pytest.approx([4.0, 3.0, 3.0])


def test_official_sectors_fit_the_tracks():
    lengths = {
        path.stem.replace("_", " ").title(): build_track(*load_track_csv(path)).length
        for path in sorted(Path("data/tracks").glob("*.csv"))
    }
    assert len(OFFICIAL_SECTORS) == 11
    for name, sectors in OFFICIAL_SECTORS.items():
        share = np.diff(sectors["starts"], append=sectors["starts"][0]) % lengths[name] / lengths[name]
        assert share.sum() == pytest.approx(1.0), name
        assert share.min() > 0.15 and share.max() < 0.55, name
        # A linha de chegada fica perto do início do mapa.
        assert min(sectors["starts"][0], lengths[name] - sectors["starts"][0]) < 0.06 * lengths[name], name
        assert len(sectors["pole"]) == 3 and 55.0 < sum(sectors["pole"]) < 110.0, name


def test_pole_trace_keeps_the_real_pace(suzuka, simulated):
    line, result = simulated
    on_track = real_speed_on_track(suzuka, fake_pole_lap(line, result))
    trace = pole_trace(suzuka, on_track, result.lap_time)
    assert {len(trace[key]) for key in ("x", "y", "s", "v", "station", "time")} == {SAMPLES}
    assert trace["station"][0] == trace["time"][0] == 0.0
    assert np.all(np.diff(trace["time"]) > 0.0) and trace["time"][-1] < result.lap_time
    # O tempo em cada ponto da pista é o da volta de origem.
    expected = np.interp(trace["station"], line.station, result.time)
    assert np.abs(trace["time"] - expected).max() < 0.12
    # A linha é aproximada, mas fica dentro da pista e perto da original.
    center_x, center_y = suzuka.position_at(trace["station"])
    right, left = suzuka.widths_at(trace["station"])
    away = np.hypot(trace["x"] - center_x, trace["y"] - center_y)
    assert np.all(away <= np.maximum(right, left) - 0.5 * CAR.width + CAR.kerb_use + 0.1)
    true_x, true_y = np.interp(trace["station"], line.station, line.x), np.interp(trace["station"], line.station, line.y)
    assert np.median(np.hypot(trace["x"] - true_x, trace["y"] - true_y)) < 1.0


def test_season_errors_ignore_how_fast_the_cars_of_the_year_are():
    real = np.array([[80.0, 25.0, 30.0, 25.0], [90.0, 30.0, 30.0, 30.0], [70.0, 20.0, 30.0, 20.0], [100.0, 40.0, 30.0, 30.0]])
    assert np.allclose(grip.season_errors(1.03 * real, real), 0.0)
    # Só a primeira pista destoa: o erro dela aparece inteiro.
    model = real * np.array([[1.05], [1.02], [1.02], [1.02]])
    assert grip.season_errors(model, real)[0, 0] == pytest.approx(np.log(1.05 / 1.02))


def test_fits_the_grip_that_repeats_a_lap(monkeypatch):
    times = lambda name, car, factor: SimpleNamespace(lap_time=90.0 * factor**-0.4)
    monkeypatch.setattr(grip, "model_lap", times)
    assert grip.fit_grip("suzuka", 90.0 * 1.07**-0.4) == pytest.approx(1.07, abs=0.002)
    assert grip.fit_grip("suzuka", 90.0) == pytest.approx(1.0, abs=0.002)


@pytest.mark.parametrize("compound, rain, dry", [("SOFT", 0, True), ("MEDIUM", 0, True), ("SOFT", 5, False), ("INTERMEDIATE", 0, False)])
def test_only_dry_poles_are_compared(compound, rain, dry):
    assert openf1.PoleTime(lap_time=80.0, sectors=[25.0, 30.0, 25.0], compound=compound, rain_minutes=rain).dry is dry


def test_finds_the_pole_of_another_season(tmp_path, monkeypatch):
    monkeypatch.setattr(openf1, "CACHE_DIR", tmp_path)
    lap = dict(driver_number=4, lap_duration=80.0, lap_number=7, date_start="2024-05-01T14:00:00+00:00",
               duration_sector_1=25.0, duration_sector_2=30.0, duration_sector_3=25.0)
    answers = {
        "/sessions": [dict(circuit_short_name="Suzuka", session_key=1), dict(circuit_short_name="Monaco", session_key=2)],
        "/session_result": [dict(driver_number=4, duration=[81.0, 80.5, 80.0])],
        "/laps": [dict(lap, lap_duration=80.5, lap_number=3), lap, dict(lap, lap_duration=None)],
        "/stints": [dict(lap_start=1, lap_end=4, compound="MEDIUM"), dict(lap_start=5, lap_end=9, compound="SOFT")],
        # Chuva uma hora antes e depois da volta não contam; dez minutos antes, sim.
        "/weather": [dict(date=f"2024-05-01T{at}:00+00:00", rainfall=1) for at in ("13:00", "13:50", "14:20")],
    }
    monkeypatch.setattr(openf1, "_get", lambda client, path: answers[path.split("?")[0]])
    expected = openf1.PoleTime(lap_time=80.0, sectors=[25.0, 30.0, 25.0], compound="SOFT", rain_minutes=1)
    assert openf1.pole_times(2024, ["suzuka"]) == {"suzuka": expected}
    monkeypatch.setattr(openf1, "_get", None)  # na segunda vez, vem do cache
    assert openf1.pole_times(2024, ["suzuka"]) == {"suzuka": expected}


def rain_lap(lap_time, number, driver=1, minute=0, **changes):
    third = None if lap_time is None else lap_time / 3
    return dict(lap_duration=lap_time, lap_number=number, driver_number=driver, date_start=f"2024-05-01T14:{minute:02}:00+00:00",
                is_pit_out_lap=False, duration_sector_1=third, duration_sector_2=third, duration_sector_3=third) | changes


def test_finds_the_best_lap_with_each_rain_tire():
    stints = [
        dict(driver_number=1, lap_start=1, lap_end=3, compound="WET"),
        dict(driver_number=1, lap_start=7, lap_end=9, compound="INTERMEDIATE"),
        dict(driver_number=2, lap_start=1, lap_end=9, compound="INTERMEDIATE"),
    ]
    laps = [
        rain_lap(99.0, 2, minute=1), rain_lap(96.0, 3, minute=4), rain_lap(93.0, 3, is_pit_out_lap=True),
        rain_lap(80.0, 5, minute=10),  # sem pneu de chuva
        rain_lap(90.0, 8, minute=21), rain_lap(87.0, 4, driver=2, minute=31), rain_lap(None, 5, driver=2),
        rain_lap(70.0, 6, driver=2, duration_sector_2=None),
    ]
    found = openf1.best_rain_laps(laps, stints, track="spa", season=2024, session="Qualifying")
    assert [(lap.compound, lap.lap_time, lap.windows) for lap in found] == [("INTERMEDIATE", 87.0, 2), ("WET", 96.0, 1)]
    assert found[0].sectors == [29.0, 29.0, 29.0] and found[0].track == "spa"


def test_rain_laps_come_from_the_cache_the_second_time(tmp_path, monkeypatch):
    monkeypatch.setattr(openf1, "CACHE_DIR", tmp_path)
    answers = {
        "/sessions": [
            dict(session_key=1, circuit_short_name="Suzuka", session_name="Practice 2"),
            dict(session_key=2, circuit_short_name="Monte Carlo", session_name="Race"),
            dict(session_key=3, circuit_short_name="Suzuka", session_name="Day 1"),
        ],
        "/stints": [dict(session_key=key, driver_number=1, lap_start=1, lap_end=9, compound="WET") for key in (1, 2, 3)],
        "/laps": [rain_lap(105.0, 4)],
    }
    asked = []
    monkeypatch.setattr(openf1, "_get", lambda client, path: asked.append(path) or answers[path.split("?")[0]])
    first = openf1.rain_laps(["suzuka"], (2024,))
    assert [(lap.track, lap.season, lap.session) for lap in first] == [("suzuka", 2024, "Practice 2")]
    assert [path for path in asked if path.startswith("/laps")] == ["/laps?session_key=1"]
    monkeypatch.setattr(openf1, "_get", None)
    assert openf1.rain_laps(["suzuka"], (2024,)) == first


def test_season_level_ignores_wet_poles():
    pole = lambda lap_time, compound: openf1.PoleTime(lap_time=lap_time, sectors=[], compound=compound, rain_minutes=0)
    poles = dict(spa=pole(102.0, "SOFT"), monza=pole(81.6, "MEDIUM"), suzuka=pole(120.0, "INTERMEDIATE"))
    assert rain.season_level(poles, dict(spa=100.0, monza=80.0, suzuka=88.0, sakhir=90.0)) == pytest.approx(1.02)


@pytest.mark.parametrize("session, windows, used", [("Qualifying", 3, True), ("Practice 1", 2, False), ("Race", 20, False), ("Sprint", 9, False)])
def test_races_and_rare_tires_are_left_out(session, windows, used):
    lap = openf1.RainLap("spa", 2024, session, "WET", 130.0, [40.0, 50.0, 40.0], windows)
    assert rain.usable(lap) is used


def test_finds_how_much_grip_is_left_in_the_rain(monkeypatch):
    # Uma pista com 10% a mais de aderência, um ano 2% mais lento, e sobrou 60% do grip.
    def model(name, car, factor):
        lap_time = 100.0 * (factor / 1.1) ** -0.4
        return SimpleNamespace(lap_time=lap_time, sectors=[0.3 * lap_time, 0.4 * lap_time, 0.3 * lap_time])

    monkeypatch.setattr(rain, "model_lap", model)
    monkeypatch.setattr(rain, "track_grip", {"Spa": 1.1}.get)
    lap_time = 1.02 * 100.0 * 0.6**-0.4
    lap = openf1.RainLap("spa", 2023, "Qualifying", "WET", lap_time, [0.3 * lap_time, 0.5 * lap_time, 0.2 * lap_time], 5)
    fit = rain.fit_rain(lap, dry_time=100.0, level=1.02)
    assert fit.grip == pytest.approx(0.6, abs=0.002)
    assert fit.slowdown == pytest.approx(0.6**-0.4)
    assert fit.sector_errors == pytest.approx([0.0, -0.2, 0.5], abs=0.003)


def test_the_app_uses_the_measured_rain_grip():
    lines = Path("docs/telemetria/chuva.md").read_text(encoding="utf-8").splitlines()
    for condition, (_, tire) in rain.TIRES.items():
        cells = next(line for line in lines if line.startswith(f"| {tire} |")).split(" | ")
        assert float(cells[3].replace(",", ".")) == SURFACE_GRIP[condition]
