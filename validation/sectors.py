"""Acha onde ficam as divisas oficiais dos setores e gera data/official_sectors.json.

A OpenF1 dá o tempo de cada setor da pole, e a telemetria diz onde o carro estava naquele
instante. Os dois relógios não batem: o da volta está atrasado em relação ao do carro.

Uso: python -m validation.sectors
"""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.interpolate import PchipInterpolator

from engine import Track
from app.track_data import OFFICIAL_SECTORS_FILE
from validation.alignment import RealSpeed
from validation.comparison import all_real_laps
from validation.openf1 import SEASON, PoleLap, download_missing


def clock_lag(laps: list[PoleLap]) -> tuple[float, float]:
    """Atraso do relógio da volta (s) e o erro de velocidade que sobra com ele (m/s).

    É o atraso que faz a velocidade da telemetria, no fim dos setores 1 e 2, ser a oficial.
    Uma volta sozinha não o define, porque na reta a velocidade quase não muda; todas juntas,
    sim.
    """
    lags = np.arange(-1.0, 1.501, 0.01)
    errors = np.concatenate([
        PchipInterpolator(lap.car_time, lap.speed)(np.cumsum(lap.sectors)[:2] - lags[:, None]) - lap.sector_speeds
        for lap in laps
    ], axis=1)
    mean_error = np.abs(errors).mean(axis=1)
    best = mean_error.argmin()
    return float(lags[best]), float(mean_error[best])


def official_starts(track: Track, on_track: RealSpeed, lap: PoleLap, lag: float) -> np.ndarray:
    """Onde começa cada setor, em metros na linha central."""
    order = np.argsort(on_track.time)
    station = np.unwrap(on_track.station[order], period=track.length)
    # O setor 1 começa na linha de chegada: vale a passagem do fim da volta, já com o atraso.
    crossings = np.array([lap.lap_time, *np.cumsum(lap.sectors)[:2]]) - lag
    return np.interp(crossings, on_track.time[order], station) % track.length


def main() -> None:
    download_missing()
    with ProcessPoolExecutor() as pool:
        laps = all_real_laps(pool)
    # O atraso não depende do mapa: valem também as pistas que mudaram de traçado.
    lag, error = clock_lag([real.lap for real in laps])
    sectors = {
        real.title: dict(
            season=SEASON,
            starts=official_starts(real.track, real.on_track, real.lap, lag).round().astype(int).tolist(),
            pole=real.lap.sectors.tolist(),
        )
        for real in laps if real.usable
    }
    lines = [f"  {json.dumps(name)}: {json.dumps(entry)}" for name, entry in sectors.items()]
    OFFICIAL_SECTORS_FILE.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8", newline="\n")
    print(OFFICIAL_SECTORS_FILE)
    print(f"atraso do relógio: {lag:.2f} s; erro médio de velocidade nas divisas: {error * 3.6:.1f} km/h")


if __name__ == "__main__":
    main()
