"""Mede o desgaste dos pneus e o tempo perdido na parada, e gera data/race.json e docs/telemetria/corrida.md.

Usa as corridas secas de F1 desde 2023. Também confere, com critérios fixados antes, se daria para prever a
estratégia de uma corrida com os números de outros anos. Não deu: por isso a aplicação deixa a pessoa escolher o
desgaste, e só mostra os medidos como referência.

Uso: python -m validation.race   (baixa o que faltar na primeira vez, em uns 5 minutos)
"""
from __future__ import annotations

import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime

import numpy as np

from app.track_data import RACE_FILE, track_altitude, track_grip
from engine import car_bounds, optimize_lap_time, raceline_from_alphas, solve
from validation.comparison import real_lap
from validation.grip import CAR, OTHER_SEASONS
from validation.markdown import number, table
from validation.openf1 import CIRCUITS, ROOT, SEASON, race_laps

SEASONS = tuple(sorted((*OTHER_SEASONS, SEASON)))
DRY_TIRES = ("SOFT", "MEDIUM", "HARD")
RACE_FUEL = 105.0  # combustível gasto numa corrida (kg); o regulamento permite até 110
_NEARBY = 5  # voltas em volta da parada que mostram o ritmo normal
_MOST_STOPS = 5

# Critérios fixados antes de medir.
MAX_PIT_CHANGE = 1.5  # diferença entre anos no tempo perdido na parada (s, mediana)
MAX_WEAR_ERROR = 0.5  # erro do desgaste previsto para outro ano, em 20 voltas (s, média)
MAX_FUEL_ERROR = 0.3  # diferença entre o ganho por volta medido e o do modelo
MIN_STOPS_RIGHT = 0.7  # corridas em que a previsão acerta o número de paradas


@dataclass
class Race:
    """Uma corrida, em matrizes de carro por volta; a volta 0 não existe."""

    track: str
    season: int
    time: np.ndarray  # s; NaN onde falta
    pit_out: np.ndarray  # a volta começou na saída dos boxes
    new_tires: np.ndarray  # e com outro jogo de pneus
    tire: np.ndarray
    age: np.ndarray  # voltas que o pneu já tinha
    top_ten: list[int]

    @property
    def laps(self) -> int:
        return self.time.shape[1] - 1


@dataclass
class RaceFit:
    track: str
    season: int
    laps: int
    wear: float  # quanto o pneu piora a cada volta (s)
    gain: float  # quanto a volta melhora ao longo da corrida, sem o desgaste (s por volta)
    pit_loss: float | None
    stops: Counter  # paradas de cada um dos dez primeiros


def build_race(track: str, season: int, laps: list, stints: list) -> Race:
    drivers = sorted({row[0] for row in laps})
    shape = len(drivers), max(row[1] for row in laps) + 1
    time, age = np.full(shape, np.nan), np.full(shape, np.nan)
    pit_out, new_tires = np.zeros(shape, bool), np.zeros(shape, bool)
    tire = np.full(shape, "", dtype=object)
    finish: dict[int, tuple] = {}
    for driver, lap, start, duration, left_pits in laps:
        car = drivers.index(driver)
        pit_out[car, lap] = left_pits
        if duration:
            time[car, lap] = duration
            if start:
                finish[car] = max(finish.get(car, (0, 0.0)), (lap, -datetime.fromisoformat(start).timestamp() - duration))

    sets = [row for row in stints if row[0] in drivers and row[2] and row[3] and row[3] >= row[2]]
    # Em algumas corridas os pneus vêm numerados com uma volta a menos que as voltas.
    starts = [(drivers.index(row[0]), row[2]) for row in sets if row[2] > 1]
    on_time, late = (sum(pit_out[car, min(lap + shift, shape[1] - 1)] for car, lap in starts) for shift in (0, 1))
    shift = int(late > on_time)
    before: dict[int, tuple] = {}
    for driver, _, first, last, compound, used in sorted(sets, key=lambda row: (row[0], row[1])):
        car, used, first = drivers.index(driver), used or 0, first + (shift if first > 1 else 0)
        last = min(last + shift, shape[1] - 1)
        tire[car, first:last + 1] = compound
        age[car, first:last + 1] = used + np.arange(max(last + 1 - first, 0))
        # Atrás do safety car, a passagem pelos boxes aparece como um jogo novo, com a idade do anterior.
        same_set = car in before and before[car][0] == compound and abs(used - before[car][1]) <= 2
        if first < shape[1] and first > 1 and not same_set:
            new_tires[car, first] = True
        before[car] = compound, used + last + 1 - first
    top_ten = sorted(finish, key=finish.get, reverse=True)[:10]
    return Race(track, season, time, pit_out, new_tires, tire, age, top_ten)


def is_dry(race: Race) -> bool:
    return bool(np.isin(race.tire[:, 1:], ["INTERMEDIATE", "WET"]).mean() < 0.01)


def field_time(race: Race) -> np.ndarray:
    """Tempo mediano do pelotão em cada volta, a partir da primeira; NaN onde ninguém tem tempo."""
    timed = [column[np.isfinite(column)] for column in race.time[:, 1:].T]
    return np.array([np.median(column) if len(column) else np.nan for column in timed])


def slow_laps(race: Race) -> np.ndarray:
    """Voltas em que o pelotão inteiro anda devagar: largada, safety car e bandeira vermelha."""
    typical = field_time(race)
    pace = np.array([np.nanpercentile(typical[max(i - 12, 0):i + 13], 30) for i in range(race.laps)])
    slow = np.concatenate([[True], ~(typical < 1.035 * pace)])
    slow[:3] = True
    return slow | np.roll(slow, 1) | np.roll(slow, -1)


def racing_laps(race: Race) -> np.ndarray:
    """Voltas em ritmo de corrida, sem as de entrada e de saída dos boxes."""
    pit_in = np.roll(race.pit_out, -1, axis=1)
    pit_in[:, -1] = False
    good = np.isfinite(race.time) & np.isfinite(race.age) & np.isin(race.tire, DRY_TIRES)
    return good & ~race.pit_out & ~pit_in & ~slow_laps(race)


def pit_losses(race: Race) -> list[float]:
    """Quanto as voltas de entrada e de saída de cada parada foram mais lentas que as vizinhas."""
    good, slow = racing_laps(race), slow_laps(race)
    losses = []
    for car, lap in zip(*np.nonzero(race.new_tires & race.pit_out)):
        nearby = [i for i in (*range(lap - _NEARBY, lap - 1), *range(lap + 1, lap + _NEARBY)) if 0 < i <= race.laps and good[car, i]]
        loss = race.time[car, lap - 1:lap + 1].sum() - 2.0 * np.median(race.time[car, nearby]) if len(nearby) >= 5 else np.nan
        if np.isfinite(loss) and not slow[lap - 1:lap + 1].any():
            losses.append(float(loss))
    return losses


def fit_wear(race: Race) -> tuple[float, float]:
    """Desgaste e ganho ao longo da corrida (s por volta), por mínimos quadrados que toleram voltas ruins.

    Os dois só se separam porque os carros param em voltas diferentes: numa mesma volta, uns têm pneu novo e outros,
    velho. Cada carro tem o próprio ritmo, e cada tipo de pneu, a própria vantagem.
    """
    good = racing_laps(race)
    columns, target = [], []
    for car in np.flatnonzero(good.sum(axis=1) >= 0.4 * race.laps):
        time = np.where(good[car], race.time[car], np.nan)
        for lap in np.flatnonzero(good[car]):
            # Bem acima das vizinhas, a volta foi de trânsito ou de erro.
            if time[lap] < 1.012 * np.nanmedian(time[max(lap - 4, 1):lap + 5]):
                row = np.zeros(len(race.time) + len(DRY_TIRES) + 2)
                row[[car, len(race.time) + DRY_TIRES.index(race.tire[car, lap])]] = 1.0
                row[-2:] = lap, race.age[car, lap]
                columns.append(row)
                target.append(time[lap])
    terms, target = np.array(columns), np.array(target)
    weight = np.ones(len(target))
    for _ in range(12):
        fitted = np.linalg.lstsq(terms * weight[:, None], target * weight, rcond=None)[0]
        error = np.abs(target - terms @ fitted)
        weight = np.sqrt(np.minimum(1.0, 1.5 * 1.48 * np.median(error) / np.maximum(error, 1e-9)))
    return float(fitted[-1]), float(-fitted[-2])


def count_stops(race: Race) -> Counter:
    """Trocas de pneu de cada um dos dez primeiros, fora as feitas com a corrida parada."""
    typical = np.concatenate([[0.0], np.nan_to_num(field_time(race))])
    stopped = typical > 3.0 * np.median(typical[1:])
    stopped = stopped | np.roll(stopped, 1) | np.roll(stopped, -1)
    return Counter(int((race.new_tires[car] & ~stopped).sum()) for car in race.top_ten)


def analyse(race: Race) -> RaceFit:
    wear, gain = fit_wear(race)
    losses = pit_losses(race)
    return RaceFit(race.track, race.season, race.laps, wear, gain, float(np.median(losses)) if len(losses) >= 5 else None, count_stops(race))


def race_cost(stops: int, laps: int, wear: float, pit_loss: float) -> float:
    """Tempo perdido com paradas e desgaste, com trechos iguais: a mesma conta de `ui/strategy.js`."""
    stints = [laps // (stops + 1) + (i < laps % (stops + 1)) for i in range(stops + 1)]
    return stops * pit_loss + wear * sum(stint * (stint - 1) / 2.0 for stint in stints)


def best_stops(laps: int, wear: float, pit_loss: float) -> int:
    """O número de paradas mais rápido. Em pista seca, o regulamento da F1 obriga a pelo menos uma."""
    return min(range(1, _MOST_STOPS + 1), key=lambda stops: race_cost(stops, laps, wear, pit_loss))


def forecast(fit: RaceFit, fits: list[RaceFit]) -> tuple[float, float]:
    """Desgaste e tempo de parada esperados pelos outros anos na mesma pista ou, sem eles, pelas outras pistas."""
    others = [other for other in fits if other.track == fit.track and other.season != fit.season]
    others = others or [other for other in fits if other.track != fit.track]
    losses = [other.pit_loss for other in others if other.pit_loss] or [other.pit_loss for other in fits if other.pit_loss and other is not fit]
    return float(np.mean([other.wear for other in others])), float(np.mean(losses))


def fuel_gain(name: str, laps: int) -> float:
    """Quanto o modelo diz que a volta melhora por volta de corrida, só por queimar combustível (s)."""
    real = real_lap(name)
    surroundings = track_altitude(real.title), track_grip(real.title) or 1.0
    line = raceline_from_alphas(
        real.track, *optimize_lap_time(real.track, CAR.on_track(*surroundings)), n_samples=2400,
        bounds=car_bounds(real.track, CAR),
    )
    light, heavy = (solve(replace(CAR, mass=CAR.mass + fuel).on_track(*surroundings), line).lap_time for fuel in (0.0, RACE_FUEL))
    return (heavy - light) / laps


def build_document(fits: list[RaceFit], model_gains: list[float]) -> str:
    title = lambda name: name.replace("_", " ").title()
    by_track: dict[str, list[RaceFit]] = {}
    for fit in fits:
        by_track.setdefault(fit.track, []).append(fit)

    changes = [abs(a.pit_loss - b.pit_loss) for group in by_track.values() for i, a in enumerate(group) for b in group[i + 1:]
               if a.pit_loss and b.pit_loss]
    predicted = [20.0 * abs(np.mean([other.wear for other in group if other is not fit]) - fit.wear)
                 for group in by_track.values() if len(group) == len(SEASONS) for fit in group]
    fuel = float(np.median([fit.gain / model for fit, model in zip(fits, model_gains)])) - 1.0

    common = [[stops for stops, count in fit.stops.items() if count == max(fit.stops.values())] for fit in fits]
    share = lambda guesses: float(np.mean([guess in real for guess, real in zip(guesses, common)]))
    right = share([best_stops(fit.laps, *forecast(fit, fits)) for fit in fits])
    fixed = {stops: share([stops] * len(fits)) for stops in (1, 2, 3)}
    favorite = max(fixed, key=fixed.get)
    own = share([best_stops(fit.laps, fit.wear, fit.pit_loss or forecast(fit, fits)[1]) for fit in fits])
    verdict = lambda passed: "sim" if passed else "**não**"
    whole = lambda ratio: number(100.0 * ratio, 0) + "%"
    criteria = [
        ["Tempo perdido na parada: diferença entre anos, na mesma pista", f"até {number(MAX_PIT_CHANGE)} s",
         number(np.median(changes), 2) + " s", verdict(np.median(changes) <= MAX_PIT_CHANGE)],
        ["Desgaste previsto pelos outros dois anos: erro em 20 voltas", f"até {number(MAX_WEAR_ERROR)} s",
         number(np.mean(predicted), 2) + " s", verdict(np.mean(predicted) <= MAX_WEAR_ERROR)],
        ["Ganho por volta com o combustível: diferença para o modelo", f"até {whole(MAX_FUEL_ERROR)}", whole(abs(fuel)),
         verdict(abs(fuel) <= MAX_FUEL_ERROR)],
        ["Número de paradas, com os números de outros anos", f"{whole(MIN_STOPS_RIGHT)} de acerto, e mais que um chute fixo",
         f"{whole(right)}; dizer sempre {favorite}, {whole(fixed[favorite])}", verdict(right >= MIN_STOPS_RIGHT and right > fixed[favorite])],
    ]
    rows = []
    for name, group in sorted(by_track.items()):
        seasons = {fit.season: fit for fit in group}
        losses = [fit.pit_loss for fit in group if fit.pit_loss]
        stops = [
            f"{season}: " + " ou ".join(str(n) for n in sorted(n for n, count in fit.stops.items() if count == max(fit.stops.values())))
            for season, fit in sorted(seasons.items())
        ]
        rows.append([
            title(name), *(number(seasons[season].wear, 3) if season in seasons else "" for season in SEASONS),
            number(np.mean(losses)) + " s" if losses else "", "; ".join(stops),
        ])
    return f"""# Desgaste dos pneus e paradas

> Gerado por `python -m validation.race`. Não edite à mão: as conclusões estão no [README](README.md).

Medido nas {len(fits)} corridas secas de F1 de {SEASONS[0]} a {SEASONS[-1]} nas pistas do projeto. O desgaste é quanto a volta fica mais lenta a cada
volta que o pneu dá, em segundos.

## Dá para prever a estratégia?

{table(["Critério, fixado antes de medir", "Limite", "Resultado", "Passou"], criteria, text_columns=(0, 1, 2))}

Com o desgaste medido na própria corrida, a conta acerta o número de paradas em {whole(own)} delas. O que não se sabe antes é o
desgaste. Por isso, a aplicação não prevê a estratégia: a pessoa escolhe o desgaste, e os valores abaixo são só referência.

## Pista por pista

{table(["Pista", *(f"Desgaste em {season}" for season in SEASONS), "Tempo perdido na parada", "Paradas mais comuns entre os dez primeiros"], rows)}

Faltam as corridas com chuva e as que não aconteceram.

- **Como o desgaste é separado do combustível:** numa mesma volta, uns carros têm pneu novo e outros, velho. Cada carro tem o próprio
  ritmo, e cada tipo de pneu, a própria vantagem. O desgaste é a média dos tipos usados.
- **O que fica de fora:** a largada, o safety car, a bandeira vermelha e as voltas de trânsito ou de erro, 1,2% mais lentas que as vizinhas.
- **As paradas** não contam as trocas feitas com a corrida parada.
"""


def main() -> None:
    races = [build_race(**row) for row in race_laps(list(CIRCUITS), SEASONS)]
    with ProcessPoolExecutor() as pool:
        fits = list(pool.map(analyse, [race for race in races if is_dry(race)]))
        gains = list(pool.map(fuel_gain, [fit.track for fit in fits], [fit.laps for fit in fits]))
    known = {}
    for fit in sorted(fits, key=lambda fit: (fit.track, fit.season)):
        entry = known.setdefault(fit.track.replace("_", " ").title(), dict(laps=0, losses=[], wear={}))
        entry["laps"] = fit.laps
        entry["losses"] += [fit.pit_loss] if fit.pit_loss else []
        entry["wear"][str(fit.season)] = round(fit.wear, 3)
    lines = [
        f"  {json.dumps(name)}: " + json.dumps(dict(laps=entry["laps"], pit_loss=round(float(np.mean(entry["losses"])), 1), wear=entry["wear"]))
        for name, entry in known.items()
    ]
    RACE_FILE.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8", newline="\n")
    document = ROOT / "docs" / "telemetria" / "corrida.md"
    document.write_text(build_document(fits, gains), encoding="utf-8", newline="\n")
    print(RACE_FILE)
    print(document)


if __name__ == "__main__":
    main()
