"""Mede quanto grip a chuva tira e gera docs/telemetria/chuva.md.

Usa a volta mais rápida com pneu intermediário e com pneu de chuva em cada sessão desde 2023, e acha
o grip com que o carro calibrado a repete. O resultado vai, à mão, para `SURFACE_GRIP`, em
`app/track_data.py`. Depende da aderência das pistas: refaça depois de `python -m validation.grip`.

Uso: python -m validation.rain   (baixa o que faltar na primeira vez, em uns 2 minutos)
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import brentq

from app.track_data import SURFACE_GRIP, track_grip
from validation.calibrate import NAME
from validation.comparison import all_real_laps, model_lap
from validation.grip import CAR, OTHER_SEASONS
from validation.markdown import number, percent, table
from validation.openf1 import ROOT, SEASON, PoleTime, RainLap, download_missing, pole_times, rain_laps

TIRES = {"damp": ("INTERMEDIATE", "Intermediário"), "wet": ("WET", "Chuva")}
# Sessões em que pouca gente andou com o pneu não mostram o ritmo dele.
_MIN_WINDOWS = 3
# De tanque cheio, o carro é mais lento por outro motivo.
_RACES = ("Race", "Sprint")
_RANGE = (0.25, 1.1)
# Na chuva o DRS não é usado, e o arrasto do carro calibrado é a média de uma volta com ele.
_MORE_DRAG = 1.1
_SESSIONS = {
    "Practice 1": "Treino 1", "Practice 2": "Treino 2", "Practice 3": "Treino 3", "Qualifying": "Classificação",
    "Sprint Qualifying": "Classificação da sprint", "Sprint Shootout": "Classificação da sprint",
}


@dataclass
class RainFit:
    lap: RainLap
    slowdown: float  # tempo de volta dividido pelo da pista seca, no mesmo ano
    grip: float  # em relação ao da pista seca
    draggy_grip: float  # o mesmo, com o carro com mais arrasto
    sector_errors: list[float]


def season_level(poles: dict[str, PoleTime], reference: dict[str, float]) -> float:
    """Quanto os carros de um ano são mais lentos que os da pole de referência, nas pistas secas."""
    dry = [name for name in reference if name in poles and poles[name].dry]
    return float(np.exp(np.mean([np.log(poles[name].lap_time / reference[name]) for name in dry])))


def usable(lap: RainLap) -> bool:
    return lap.session not in _RACES and lap.windows >= _MIN_WINDOWS


def fit_rain(lap: RainLap, dry_time: float, level: float) -> RainFit:
    """`dry_time`: a pole seca da pista no ano de referência; `level`: o ritmo do ano desta volta."""
    target = lap.lap_time / level
    dry_grip = track_grip(lap.track.replace("_", " ").title()) or 1.0

    def grip_for(car) -> float:
        return brentq(lambda g: model_lap(lap.track, car, dry_grip * g).lap_time - target, *_RANGE, xtol=1e-3)

    grip = grip_for(CAR)
    model = model_lap(lap.track, CAR, dry_grip * grip)
    return RainFit(
        lap=lap,
        slowdown=target / dry_time,
        grip=grip,
        draggy_grip=grip_for(replace(CAR, cd_a=CAR.cd_a * _MORE_DRAG)),
        sector_errors=[ours * level / real - 1.0 for ours, real in zip(model.sectors, lap.sectors)],
    )


def build_document(fits: list[RainFit]) -> str:
    summary, rows, shifts = [], [], []
    for condition, (compound, tire) in TIRES.items():
        group = sorted((fit for fit in fits if fit.lap.compound == compound), key=lambda fit: -fit.grip)
        grips = np.array([fit.grip for fit in group])
        low, high = np.quantile(grips, [0.25, 0.75])
        shifts += [abs(fit.draggy_grip - fit.grip) for fit in group]
        summary.append([
            tire, str(len(group)), number(100.0 * np.median([fit.slowdown for fit in group]), 0) + "%",
            number(np.median(grips), 2), f"{number(low, 2)} a {number(high, 2)}",
            number(100.0 * np.mean([np.abs(fit.sector_errors) for fit in group]), 1) + "%",
            number(SURFACE_GRIP[condition], 2),
        ])
        rows += [
            [fit.lap.track.replace("_", " ").title(), str(fit.lap.season), _SESSIONS.get(fit.lap.session, fit.lap.session),
             tire, number(100.0 * fit.slowdown, 0) + "%", number(fit.grip, 2), *map(percent, fit.sector_errors)]
            for fit in group
        ]
    return f"""# Quanto grip a chuva tira

> Gerado por `python -m validation.rain`. Não edite à mão: as conclusões estão no [README](README.md).

O grip na chuva é o que faz a "{NAME}" repetir a volta mais rápida com pneu de chuva em cada treino e classificação, já com
a aderência da pista e descontado o ritmo dos carros daquele ano. 1 é o grip da pista seca.

## Resultado

{table(["Pneu", "Sessões", "Volta, em relação à seca", "Grip (mediana)", "Metade das sessões", "Erro por setor", "Na aplicação"], summary)}

O erro por setor é médio e sem sinal: mostra se um número só, para curva, freada e tração, basta para a volta inteira.

## Sessão por sessão

{table(["Pista", "Ano", "Sessão", "Pneu", "Volta, em relação à seca", "Grip", "Setor 1", "Setor 2", "Setor 3"], rows)}

Setores: erro do modelo. Positivo: ele é mais lento que a volta real.

- **O que entra:** sessões em que alguém completou voltas com o pneu em pelo menos {_MIN_WINDOWS} períodos de 5 minutos. As corridas
  ficam de fora, porque o carro anda de tanque cheio.
- **Sem DRS:** ele não é usado na chuva. Com {percent(_MORE_DRAG - 1.0)[1:]} de arrasto a mais no carro, o grip muda no máximo {number(max(shifts), 2)}.
"""


def main() -> None:
    download_missing()
    with ProcessPoolExecutor() as pool:
        dry = {real.name: real.lap.lap_time for real in all_real_laps(pool) if real.usable}
        levels = {SEASON: 1.0, **{year: season_level(pole_times(year, list(dry)), dry) for year in OTHER_SEASONS}}
        laps = [lap for lap in rain_laps(list(dry), tuple(sorted(levels))) if usable(lap)]
        fits = list(pool.map(fit_rain, laps, [dry[lap.track] for lap in laps], [levels[lap.season] for lap in laps]))
    document = ROOT / "docs" / "telemetria" / "chuva.md"
    document.write_text(build_document(fits), encoding="utf-8", newline="\n")
    print(document)


if __name__ == "__main__":
    main()
