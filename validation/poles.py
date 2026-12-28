"""Prepara a volta real da pole de cada pista, para a aplicação comparar com ela.

Os arquivos ficam em data/telemetry/poles/, fora do Git: a OpenF1 libera os dados para uso
pessoal e não comercial, mas não é dona deles nem dá permissão explícita para republicá-los.

Uso: python -m validation.poles   (baixa o que faltar na primeira vez)
"""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from app.seed import VEHICLES
from app.track_data import POLE_LAPS_DIR
from engine import Track, Vehicle, car_bounds, raceline_from_alphas
from engine.geometry import clamp_alphas
from validation.alignment import RealSpeed
from validation.calibrate import NAME
from validation.comparison import all_real_laps
from validation.openf1 import SEASON, download_missing

SAMPLES = 600  # o mesmo que a API devolve para uma volta calculada
CAR = Vehicle(**next(vehicle for vehicle in VEHICLES if vehicle["name"] == NAME))
# A posição lateral medida erra alguns metros: a linha passa pela média de cada trecho destes (m).
LINE_STEP = 90.0


def pole_trace(track: Track, on_track: RealSpeed, lap_time: float) -> dict[str, np.ndarray]:
    """A volta real nos mesmos campos de uma volta calculada, começando no início do mapa.

    Tempo e velocidade são os medidos. A linha é aproximada: a posição medida, suavizada e
    puxada para dentro da pista.
    """
    station, spacing = on_track.station, on_track.station[1]
    count = round(track.length / LINE_STEP)
    nodes = np.linspace(0.0, track.length, count, endpoint=False)
    reach = round(0.5 * LINE_STEP / spacing)
    window = np.hanning(2 * reach + 3)[1:-1]
    padded = np.pad(on_track.offset, reach, mode="wrap")
    smooth_offset = np.convolve(padded, window / window.sum(), "valid")
    bounds = car_bounds(track, CAR)
    alphas = clamp_alphas(track, nodes, np.interp(nodes, station, smooth_offset, period=track.length), bounds)
    line = raceline_from_alphas(track, nodes, alphas, n_samples=SAMPLES, bounds=bounds)

    clock = np.maximum.accumulate((on_track.time - on_track.time[0]) % lap_time)
    return dict(
        x=line.x, y=line.y, s=line.s, station=line.station,
        v=np.interp(line.station, station, on_track.speed, period=track.length),
        time=np.interp(line.station, np.append(station, track.length), np.append(clock, lap_time)),
        length=line.length,
    )


def main() -> None:
    download_missing()
    with ProcessPoolExecutor() as pool:
        laps = all_real_laps(pool)
    POLE_LAPS_DIR.mkdir(parents=True, exist_ok=True)
    for real in laps:
        if not real.usable:
            continue
        trace = pole_trace(real.track, real.on_track, real.lap.lap_time)
        values = {key: np.round(value, 4).tolist() for key, value in trace.items()}
        path = POLE_LAPS_DIR / f"{real.name}.json"
        path.write_text(json.dumps(dict(season=SEASON, lap_time=real.lap.lap_time, **values)), encoding="utf-8")
        print(f"{real.title}: {real.lap.lap_time:.3f} s")


if __name__ == "__main__":
    main()
