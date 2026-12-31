"""Confere a asa ideal com a que as equipes usam e gera docs/telemetria/asa.md.

Também ajusta os dois números de `engine/wing.py`. Eles não sabem nada de cada pista: um faz a asa do carro calibrado
ser a ideal na média delas, e o outro faz o arrasto variar de uma pista para a outra tanto quanto nas equipes. A ordem
das pistas, que é o que se confere, sai do modelo.

Uso: python -m validation.wings   (baixa o que faltar na primeira vez, em uns 5 minutos)
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.optimize import brentq
from scipy.stats import spearmanr

from app.seed import VEHICLES
from app.track_data import track_altitude, track_grip
from engine import Vehicle, car_bounds, optimize_lap_time, raceline_from_alphas, solve
from engine.vehicle import G, RHO_AIR
from engine.wing import TESTED_SIZES, WING_DRAG, WING_SATURATION, WingLap, smooth_times, wing_laps, with_wing
from validation.alignment import smooth
from validation.calibrate import LEFT_OUT, NAME
from validation.comparison import all_real_laps, real_lap
from validation.markdown import number, percent, table
from validation.openf1 import ROOT, SEASON, TeamLap, download_missing, team_laps

CAR = Vehicle(**next(vehicle for vehicle in VEHICLES if vehicle["name"] == NAME))
# Nota de downforce, de 1 a 5, nos gráficos de prévia de cada GP de 2025 (press.pirelli.com).
PIRELLI = {
    "austin": 4, "budapest": 5, "catalunya": 4, "imola": 3, "melbourne": 3, "mexico_city": 5, "miami": 3,
    "montreal": 1, "monza": 1, "sakhir": 3, "sao_paulo": 4, "shanghai": 3, "silverstone": 4, "spa": 2, "spielberg": 3,
    "suzuka": 4, "yas_marina": 3, "zandvoort": 4,
}
# Arrasto em relação ao da asa testada, para refazer a conta com outros custos de asa.
_DRAG_RATIOS = np.array([0.4, 0.6, 0.8, 1.0, 1.25, 1.6, 2.2, 3.0])
_FINE_SIZES = np.linspace(TESTED_SIZES[0], TESTED_SIZES[-1], 351)


def straight_line_samples(name: str, laps: list[TeamLap]) -> list[tuple]:
    """Momentos de acelerador cravado em reta: (equipe, velocidade, aceleração, DRS aberto, densidade do ar).

    A volta das equipes vem sem posição: subidas e curvas são as da volta da pole, na mesma fração da volta.
    """
    pole = real_lap(name)
    clock = np.arange(0.0, pole.lap.lap_time, 0.1)
    speed = np.interp(clock, pole.lap.car_time, pole.lap.speed)
    driven = np.cumsum(speed) / np.sum(speed)
    height = smooth(np.interp(clock, pole.lap.position_time, pole.lap.position[:, 2]), 8)
    slope = np.gradient(height, clock) / np.maximum(speed, 5.0)
    order = np.argsort(pole.on_track.time)
    station = np.interp(
        clock, pole.on_track.time[order], np.unwrap(pole.on_track.station[order], period=pole.track.length)
    )
    kappa = np.interp(station % pole.track.length, pole.track.s, smooth(np.abs(pole.track.kappa), 10))

    samples = []
    for lap in laps:
        clock = np.arange(0.0, lap.lap_time, 0.1)
        speed = smooth(np.interp(clock, lap.time, lap.speed), 2)
        here = np.cumsum(speed) / np.sum(speed)
        accel = np.gradient(speed, clock) + G * np.interp(here, driven, slope)
        flat_out = (np.interp(clock, lap.time, lap.throttle) > 97) & (np.interp(clock, lap.time, lap.brake) < 1)
        # Só depois de 0,8 s cravado: antes, o motor ainda está enchendo.
        settled = np.convolve(flat_out, np.ones(9), "full")[: len(clock)] > 8.5
        drs = np.interp(clock, lap.time, lap.drs_open.astype(float))
        straight = speed**2 * np.interp(here, driven, kappa) < G
        used = settled & straight & (speed * 3.6 > 200) & ((drs < 0.02) | (drs > 0.98))
        samples += [
            (lap.team, v, a, opened, pole.air_density / RHO_AIR)
            for v, a, opened in zip(speed[used], accel[used], drs[used] > 0.5)
        ]
    return samples


def drag_by_track(samples: dict[str, list[tuple]], teams: list[str]) -> np.ndarray:
    """Cd·A de cada pista com o DRS fechado: a = P/(m·v) - arrasto·v², com a potência de cada equipe."""
    columns, target = [], []
    for track, rows in enumerate(samples.values()):
        for team, v, accel, opened, air in rows:
            if team not in teams:
                continue
            row = np.zeros(len(teams) + 2 * len(samples))
            row[teams.index(team)] = 1e5 / (CAR.mass * v)
            row[len(teams) + 2 * track + int(opened)] = -0.5 * RHO_AIR * air * v**2 / CAR.mass
            columns.append(row)
            target.append(accel + CAR.crr * G)
    terms, target = np.array(columns), np.array(target)
    weight = np.ones(len(target))
    for _ in range(15):
        fitted = np.linalg.lstsq(terms * weight[:, None], target * weight, rcond=None)[0]
        weight = 1.0 / np.sqrt(np.maximum(np.abs(target - terms @ fitted), 0.2))
    return fitted[len(teams)::2]


def lap_time_table(name: str) -> np.ndarray:
    """Tempo de volta para cada asa testada (linhas) e cada arrasto que ela poderia ter (colunas)."""
    real = real_lap(name)
    surroundings = track_altitude(real.title), track_grip(real.title) or 1.0
    cars = [with_wing(CAR, size) for size in TESTED_SIZES]
    bounds = car_bounds(real.track, CAR)
    lines = [
        raceline_from_alphas(
            real.track, *optimize_lap_time(real.track, car.on_track(*surroundings)), n_samples=2400, bounds=bounds
        )
        for car in cars
    ]
    return np.array([
        [
            min(solve(replace(car, cd_a=car.cd_a * ratio).on_track(*surroundings), line).lap_time for line in lines)
            for ratio in _DRAG_RATIOS
        ]
        for car in cars
    ])


def fit_wing(tables: list[np.ndarray], drag_spread: float) -> tuple[float, float]:
    """Os dois números de `engine/wing.py`: custo da asa em arrasto e quanto ele cresce."""
    today = [with_wing(CAR, size).cd_a for size in TESTED_SIZES]
    curves = [[CubicSpline(_DRAG_RATIOS * cd_a, times) for cd_a, times in zip(today, rows)] for rows in tables]

    def drag(size: np.ndarray, cost: float, saturation: float) -> np.ndarray:
        return CAR.cd_a + cost * CAR.cl_a * ((size - 1.0) + saturation * (size - 1.0) ** 2)

    def best_sizes(cost: float, saturation: float) -> np.ndarray:
        cd_a = drag(TESTED_SIZES, cost, saturation)
        times = [np.array([curve(value) for curve, value in zip(rows, cd_a)]) for rows in curves]
        return np.array([_FINE_SIZES[np.argmin(smooth_times(row, _FINE_SIZES))] for row in times])

    def cost_for(saturation: float) -> float:
        return brentq(lambda cost: best_sizes(cost, saturation).mean() - 1.0, 0.2, 1.0, xtol=1e-3)

    def extra_spread(saturation: float) -> float:
        cost = cost_for(saturation)
        cd_a = drag(best_sizes(cost, saturation), cost, saturation)
        return cd_a.std() / cd_a.mean() - drag_spread

    saturation = brentq(extra_spread, 1.0, 6.0, xtol=0.02)
    return cost_for(saturation), saturation


def sweep(name: str) -> list[WingLap]:
    real = real_lap(name)
    return wing_laps(real.track, CAR, track_altitude(real.title), track_grip(real.title) or 1.0)


def halves_agreement(samples: dict[str, list[tuple]], teams: list[str]) -> float:
    """Correlação de ordem entre o arrasto medido com metade das equipes e com a outra metade."""
    rng = np.random.default_rng(0)
    scores = []
    for _ in range(8):
        mixed = [str(team) for team in rng.permutation(teams)]
        half = len(teams) // 2
        scores.append(spearmanr(drag_by_track(samples, mixed[:half]), drag_by_track(samples, mixed[half:]))[0])
    return float(np.mean(scores))


def build_document(
    sweeps: dict[str, list[WingLap]], measured: dict[str, float], agreement: float, fitted: tuple[float, float]
) -> str:
    best = {name: min(laps, key=lambda lap: lap.lap_time) for name, laps in sweeps.items()}
    size = {name: lap.cl_a / CAR.cl_a for name, lap in best.items()}
    average = np.mean(list(measured.values()))
    rows = []
    for name in sorted(size, key=size.get):
        today = min(sweeps[name], key=lambda lap: abs(lap.cl_a - CAR.cl_a))
        rows.append([
            name.replace("_", " ").title(),
            percent(size[name] - 1.0),
            percent(best[name].cd_a / CAR.cd_a - 1.0),
            percent(measured[name] / average - 1.0) if name in measured else "",
            str(PIRELLI[name]),
            number(today.lap_time - best[name].lap_time, 2) + " s",
        ])
    ideal = [size[name] for name in measured]
    against_drag, chance = spearmanr(ideal, list(measured.values()))
    against_pirelli = spearmanr(ideal, [PIRELLI[name] for name in measured])[0]
    against_all = spearmanr(list(size.values()), [PIRELLI[name] for name in size])[0]
    return f"""# Asa ideal de cada pista

> Gerado por `python -m validation.wings`. Não edite à mão: as conclusões estão no [README](README.md).

A aplicação testa asas de {100 * TESTED_SIZES[0]:.0f}% a {100 * TESTED_SIZES[-1]:.0f}% do downforce do carro, cada uma no traçado otimizado para ela, e mostra qual dá a
melhor volta. Aqui, a asa ideal da "{NAME}" é comparada com o que as equipes fizeram em {SEASON}.

## A ordem das pistas está certa?

| Comparação | Pistas | Correlação de ordem |
| --- | ---: | ---: |
| Com o arrasto medido das equipes | {len(measured)} | {number(against_drag, 2)} |
| Com a nota de downforce da Pirelli | {len(measured)} | {number(against_pirelli, 2)} |
| Com a nota da Pirelli, em todas as pistas de {SEASON} do projeto | {len(size)} | {number(against_all, 2)} |

1 é a mesma ordem; 0, nenhuma relação. Uma ordem ao acaso teria {percent(chance)[1:]} de chance de ficar tão perto, para mais ou para
menos, do arrasto medido.

## Pista por pista

{table(["Pista", "Downforce ideal", "Arrasto ideal", "Arrasto das equipes", "Nota da Pirelli", "Ganho na volta"], rows)}

Os valores ideais são em relação ao carro calibrado, e o arrasto das equipes, à média das {len(measured)} pistas.

- **Arrasto das equipes:** Cd·A com o DRS fechado, pela aceleração em reta na melhor volta de cada equipe na classificação.
  Medido com metade das equipes e com a outra metade, dá quase a mesma ordem (correlação de {number(agreement, 2)}).
- **O que foi ajustado:** só dois números para todas as pistas, custo de {number(fitted[0], 2)} m² de arrasto por m² de downforce e
  saturação de {number(fitted[1], 1)}. O primeiro faz a asa do carro ser a ideal na média das {sum(name not in LEFT_OUT for name in measured)} pistas com mapa da TUM; o segundo, o arrasto
  variar entre elas tanto quanto nas equipes. A ordem não entra no ajuste. `engine/wing.py` usa {number(WING_DRAG, 2)} e {number(WING_SATURATION, 1)}.
"""


def main() -> None:
    download_missing()
    with ProcessPoolExecutor() as pool:
        used = [real.name for real in all_real_laps(pool) if real.usable]
        laps = team_laps(used)
        samples = dict(zip(used, pool.map(straight_line_samples, used, laps.values())))
        teams = sorted({lap.team for rows in laps.values() for lap in rows})
        measured = drag_by_track(samples, teams)
        tables = list(pool.map(lap_time_table, used))
        sweeps = dict(zip(PIRELLI, pool.map(sweep, PIRELLI)))
    # O ajuste, como o do carro, não usa os mapas medidos em fotos.
    fitting = np.array([name not in LEFT_OUT for name in used])
    fitted = fit_wing([lap_times for lap_times, use in zip(tables, fitting) if use], measured[fitting].std() / measured[fitting].mean())
    document = ROOT / "docs" / "telemetria" / "asa.md"
    document.write_text(
        build_document(sweeps, dict(zip(used, measured)), halves_agreement(samples, teams), fitted),
        encoding="utf-8", newline="\n",
    )
    print(document)
    print(f"WING_DRAG = {fitted[0]:.3f}, WING_SATURATION = {fitted[1]:.2f}")


if __name__ == "__main__":
    main()
