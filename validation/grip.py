"""Mede a aderência de cada pista e gera data/track_grip.json e docs/telemetria/aderencia.md.

A aderência é ajustada com a pole de 2025 e conferida com as de outras temporadas, que não entram
no ajuste. Depende do carro calibrado: refaça depois de `python -m validation.calibrate`.

Uso: python -m validation.grip   (baixa o que faltar na primeira vez)
"""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.optimize import brentq

from app.seed import VEHICLES
from app.track_data import TRACK_GRIP_FILE
from engine import Vehicle
from validation.calibrate import NAME
from validation.comparison import ModelLap, all_real_laps, model_lap
from validation.markdown import number, percent, table
from validation.openf1 import ROOT, SEASON, PoleTime, download_missing, pole_times

CAR = Vehicle(**next(vehicle for vehicle in VEHICLES if vehicle["name"] == NAME))
OTHER_SEASONS = (2024, 2023)
_RANGE = (0.7, 1.4)


def fit_grip(name: str, lap_time: float) -> float:
    """Aderência que faz o carro de referência repetir `lap_time` nesta pista."""
    grip = brentq(lambda g: model_lap(name, CAR, g).lap_time - lap_time, *_RANGE, xtol=5e-4)
    return round(float(grip), 3)


def season_errors(model: np.ndarray, real: np.ndarray) -> np.ndarray:
    """Erro do modelo em cada pista, em voltas de outra temporada; linhas são pistas, e a primeira
    coluna é a volta inteira.

    Os carros de cada ano são mais lentos ou mais rápidos como um todo. Esse nível é medido nas
    outras pistas e descontado: o que sobra é o que o modelo erra de uma pista para a outra.
    """
    error = np.log(model / real)
    others = (error[:, 0].sum() - error[:, 0]) / (len(error) - 1)
    return error - others[:, None]


def _times(laps: list[ModelLap]) -> np.ndarray:
    return np.array([[lap.lap_time, *lap.sectors] for lap in laps])


def build_document(
    titles: dict[str, str], grips: dict[str, float], plain: dict[str, ModelLap], gripped: dict[str, ModelLap],
    seasons: dict[int, dict[str, PoleTime]],
) -> str:
    cells = {name: [titles[name], percent(grips[name] - 1.0)] for name in grips}
    summary = []
    for season, poles in seasons.items():
        dry = [name for name in grips if name in poles and poles[name].dry]
        real = np.array([[poles[name].lap_time, *poles[name].sectors] for name in dry])
        before, after = (season_errors(_times([laps[name] for name in dry]), real) for laps in (plain, gripped))
        for name in grips:
            row = dry.index(name) if name in dry else None
            cells[name] += ["chuva" if name in poles else "sem dados", ""] if row is None else [percent(before[row, 0]), percent(after[row, 0])]
        summary.append([
            str(season), str(len(dry)),
            *(number(100.0 * np.abs(error[:, columns]).mean(), 2) + "%"
              for columns in (slice(0, 1), slice(1, 4)) for error in (before, after)),
        ])
    return f"""# Aderência de cada pista

> Gerado por `python -m validation.grip`. Não edite à mão: as conclusões estão no [README](README.md).

A aderência multiplica tudo o que depende do pneu: curva, freada e tração. O valor de cada pista é o que faz a "{NAME}"
repetir a pole de {SEASON}, então nesse ano o tempo de volta bate por construção. A conferência é com as poles de outras
temporadas, que não entram no ajuste.

## Conferência em outras temporadas

{table(["Poles", "Pistas secas", "Volta, sem aderência", "Volta, com", "Setores, sem aderência", "Setores, com"], summary)}

Erro médio, sem sinal. Os carros de cada ano são mais lentos ou mais rápidos como um todo; esse nível é medido nas outras
pistas e descontado. Pista seca: pole com pneu liso e nenhuma chuva na meia hora anterior.

## Pista por pista

{table(["Pista", "Aderência", *(title for season in seasons for title in (f"{season}, sem", f"{season}, com"))], list(cells.values()))}

Erro no tempo de volta. Positivo: o modelo é mais lento que a pole.
"""


def main() -> None:
    download_missing()
    with ProcessPoolExecutor() as pool:
        used = [real for real in all_real_laps(pool) if real.usable]
        names = [real.name for real in used]
        seasons = {season: pole_times(season, names) for season in OTHER_SEASONS}
        grips = dict(zip(names, pool.map(fit_grip, names, [real.lap.lap_time for real in used])))
        plain = dict(zip(names, pool.map(model_lap, names, [CAR] * len(names))))
        gripped = dict(zip(names, pool.map(model_lap, names, [CAR] * len(names), grips.values())))

    titles = {real.name: real.title for real in used}
    lines = [f"  {json.dumps(titles[name])}: {grip}" for name, grip in grips.items()]
    TRACK_GRIP_FILE.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8", newline="\n")
    document = ROOT / "docs" / "telemetria" / "aderencia.md"
    document.write_text(build_document(titles, grips, plain, gripped, seasons), encoding="utf-8", newline="\n")
    print(TRACK_GRIP_FILE)
    print(document)


if __name__ == "__main__":
    main()
