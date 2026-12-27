"""Compara o modelo com as voltas da pole e gera docs/telemetria/resultados.md e os gráficos.

Uso: python -m validation.report   (baixa o que faltar na primeira vez)
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace

import numpy as np

from app.seed import VEHICLES
from engine import Vehicle, build_track, load_track_csv, optimize_lap_time, raceline_from_alphas, solve
from engine.vehicle import G
from validation.alignment import real_speed_on_track, slowest_points, smooth
from validation.charts import corner_chart, speed_chart
from validation.openf1 import CIRCUITS, ROOT, SEASON, PoleLap, download_missing, load_pole_lap

OUTPUT_DIR = ROOT / "docs" / "telemetria"
FORMULA = Vehicle(**VEHICLES[0])
# Acima disso (m), o mapa da pista não é o da volta real. O erro de posição chega a uns 4 m.
MAX_BEYOND_EDGE = 6.0
TRACE_TRACK = "suzuka"
CORNER_CLASSES = ((0, 100, "Lentas"), (100, 150, "Médias"), (150, 200, "Rápidas"), (200, 400, "Muito rápidas"))


@dataclass
class TrackResult:
    name: str
    lap: PoleLap
    beyond_edge: float
    station: np.ndarray
    real: np.ndarray
    model: np.ndarray
    model_time: float
    corners_real: np.ndarray
    corners_model: np.ndarray

    @property
    def title(self) -> str:
        return self.name.replace("_", " ").title()

    @property
    def usable(self) -> bool:
        return self.beyond_edge <= MAX_BEYOND_EDGE and not self.lap.rain


def _model_lap(name: str, vehicle: Vehicle):
    track = build_track(*load_track_csv(ROOT / "data" / "tracks" / f"{name}.csv"))
    line = raceline_from_alphas(track, *optimize_lap_time(track, vehicle), n_samples=2400)
    return track, line, solve(vehicle, line)


def compare(name: str) -> TrackResult:
    lap = load_pole_lap(name)
    track, line, result = _model_lap(name, FORMULA)
    real = real_speed_on_track(track, lap)
    model = np.interp(real.station, line.station, result.v, period=track.length)
    corners = slowest_points(real.speed)
    # O ápice do modelo pode ficar alguns metros antes ou depois: vale o mínimo em ±60 m.
    around = np.arange(-12, 13)
    corners_model = np.array([np.take(model, i + around, mode="wrap").min() for i in corners])
    return TrackResult(
        name, lap, real.beyond_edge, real.station, real.speed, model, result.lap_time, real.speed[corners], corners_model
    )


def lap_time_with(name: str, vehicle: Vehicle) -> float:
    return _model_lap(name, vehicle)[2].lap_time


def cornering_grip(real: np.ndarray, model: np.ndarray) -> np.ndarray:
    """Aceleração lateral que explica a velocidade real, supondo o mesmo raio de curva do modelo."""
    return FORMULA.a_lat_at(model) * (real / model) ** 2


def fit_cornering_grip(real: np.ndarray, model: np.ndarray) -> tuple[float, float]:
    """Ajusta a_lat = base + slope·v² com pouco peso para as curvas fora da tendência."""
    needed = cornering_grip(real, model)
    terms = np.column_stack([np.ones(len(real)), real**2])
    weight = np.ones(len(real))
    for _ in range(30):
        base, slope = np.linalg.lstsq(terms * weight[:, None], needed * weight, rcond=None)[0]
        weight = 1.0 / np.sqrt(np.maximum(np.abs(needed - terms @ (base, slope)), 0.5))
    return float(base), float(slope)


def all_corners(results: list[TrackResult]) -> tuple[np.ndarray, np.ndarray]:
    return np.concatenate([r.corners_real for r in results]), np.concatenate([r.corners_model for r in results])


def with_cornering_grip(vehicle: Vehicle, base: float, slope: float) -> Vehicle:
    """O mesmo veículo com a_lat = base + slope·v²; downforce_gain é proporcional a cl_a."""
    return replace(vehicle, a_lat_max=base, cl_a=vehicle.cl_a * slope / base / vehicle.downforce_gain)


def longitudinal_samples(lap: PoleLap) -> dict[str, np.ndarray]:
    """Velocidade e aceleração a cada 0,1 s, já sem o efeito de subidas e descidas."""
    clock = np.arange(0.0, lap.lap_time, 0.1)
    speed = smooth(np.interp(clock, lap.car_time, lap.speed), 2)
    height = smooth(np.interp(clock, lap.position_time, lap.position[:, 2]), 8)
    climb = np.gradient(height, clock)
    return dict(
        speed=speed,
        accel=np.gradient(speed, clock) + G * climb / np.maximum(speed, 5.0),
        throttle=np.interp(clock, lap.car_time, lap.throttle),
        brake=np.interp(clock, lap.car_time, lap.brake),
        drs=np.interp(clock, lap.car_time, lap.drs_open.astype(float)) > 0.5,
    )


def _number(value: float, digits: int = 1, sign: bool = False) -> str:
    return f"{value:{'+' if sign else ''}.{digits}f}".replace(".", ",").replace("-", "−")


def _percent(ratio: float) -> str:
    return _number(100.0 * ratio, 1, sign=True) + "%"


def _table(header: list[str], rows: list[list[str]]) -> str:
    align = ["---"] + ["---:"] * (len(header) - 1)
    return "\n".join("| " + " | ".join(row) + " |" for row in [header, align, *rows])


def _limits_table(laps: list[PoleLap]) -> str:
    samples = [longitudinal_samples(lap) for lap in laps]
    data = {key: np.concatenate([s[key] for s in samples]) for key in samples[0]}
    rows = []
    for low in range(100, 320, 40):
        band = (data["speed"] * 3.6 >= low) & (data["speed"] * 3.6 < low + 40)
        braking = band & (data["brake"] > 50)
        # Acelerador cravado e carro acelerando: exclui trocas de pé e saídas de curva.
        flat_out = band & (data["throttle"] > 97) & (data["brake"] < 1) & (low >= 180)
        middle = np.array([(low + 20) / 3.6])

        def cell(mask: np.ndarray, percentile: float, sign: float = 1.0) -> str:
            return _number(np.percentile(sign * data["accel"][mask], percentile)) if mask.sum() >= 20 else "–"

        rows.append([
            f"{low}–{low + 40}",
            cell(braking, 95, -1.0),
            _number(FORMULA.brake_available(middle, 0.0)[0]),
            cell(flat_out & ~data["drs"], 50),
            cell(flat_out & data["drs"], 50),
            _number(FORMULA.accel_available(middle, 0.0)[0]),
        ])
    return _table(
        ["Velocidade (km/h)", "Freada real", "Freada modelo", "Aceleração real", "Aceleração real com DRS", "Aceleração modelo"],
        rows,
    )


def build_report(results: list[TrackResult], corrected: dict[str, float]) -> str:
    used = [r for r in results if r.usable]
    real, model = all_corners(used)
    before = np.array([r.model_time / r.lap.lap_time - 1.0 for r in used])
    after = np.array([corrected[r.name] / r.lap.lap_time - 1.0 for r in used])

    laps = _table(
        ["Pista", "Pole (s)", "Modelo (s)", "Diferença", "Só com o grip corrigido"],
        [
            [r.title, _number(r.lap.lap_time, 2), _number(r.model_time, 2), _percent(b), _percent(a)]
            for r, b, a in zip(used, before, after)
        ]
        + [["**Erro médio, sem sinal**", "", "", _number(100 * np.abs(before).mean()) + "%", _number(100 * np.abs(after).mean()) + "%"]],
    )
    classes = []
    for low, high, label in CORNER_CLASSES:
        group = (real * 3.6 >= low) & (real * 3.6 < high)
        if group.any():
            limits = f"até {high}" if low == 0 else f"acima de {low}" if high >= 400 else f"{low}–{high}"
            classes.append([
                f"{label} ({limits} km/h)",
                str(group.sum()),
                _percent(np.median(model[group] / real[group] - 1.0)),
                _number(np.median(cornering_grip(real[group], model[group]))),
                _number(np.median(FORMULA.a_lat_at(real[group]))),
            ])
    corners = _table(["Curvas", "Quantidade", "Velocidade do modelo", "Grip real estimado", "Grip do modelo"], classes)
    excluded = [
        f"- {r.title}: " + ("sessão com chuva" if r.lap.rain else f"a volta real passa {_number(r.beyond_edge, 0)} m da borda do mapa")
        for r in results
        if not r.usable
    ]
    base, slope = fit_cornering_grip(real, model)
    return f"""# Resultados da validação com telemetria

> Gerado por `python -m validation.report`. Não edite à mão: as conclusões estão no [README](README.md).

Volta da pole de {SEASON} contra o veículo "{FORMULA.name}" no traçado otimizado, em {len(used)} pistas.
Diferença positiva: o modelo é mais lento. Acelerações em m/s².

## Tempo de volta

{laps}

Na última coluna, só o grip em curva muda. Para cada pista ele é ajustado com as curvas das outras, nunca com as dela.
Com todas juntas, o ajuste dá a_lat = {_number(base)} + {_number(1000 * slope, 2)}·v²/1000; o modelo usa
{_number(FORMULA.a_lat_max)} + {_number(1000 * FORMULA.a_lat_max * FORMULA.downforce_gain, 2)}·v²/1000.

## Curvas

{corners}

Mediana de cada grupo. O grip real é estimado pela velocidade mínima, supondo o mesmo raio de curva do modelo.

![Velocidade mínima em cada curva, real e modelo](curvas.svg)

![Velocidade ao longo da volta em {TRACE_TRACK.title()}, real e modelo](velocidade.svg)

## Freada e aceleração

{_limits_table([r.lap for r in used])}

Freada: percentil 95. Aceleração: mediana com o acelerador cravado. As duas já descontam subidas e descidas.

## Pistas fora da comparação

{chr(10).join(excluded) or "Nenhuma."}
"""


def main() -> None:
    download_missing()
    with ProcessPoolExecutor() as pool:
        results = list(pool.map(compare, sorted(CIRCUITS)))
        used = [r for r in results if r.usable]
        # Para cada pista, o grip é ajustado só com as curvas das outras: assim o erro mostrado
        # vale para uma pista que o ajuste nunca viu.
        corrected = [
            with_cornering_grip(FORMULA, *fit_cornering_grip(*all_corners([o for o in used if o is not r])))
            for r in used
        ]
        names = [r.name for r in used]
        times = dict(zip(names, pool.map(lap_time_with, names, corrected)))

    real, model = all_corners(used)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    trace = next(r for r in used if r.name == TRACE_TRACK)
    files = {
        "resultados.md": build_report(results, times),
        "curvas.svg": corner_chart(real * 3.6, model * 3.6),
        "velocidade.svg": speed_chart(trace.station, trace.real * 3.6, trace.model * 3.6, trace.title),
    }
    for name, text in files.items():
        (OUTPUT_DIR / name).write_text(text, encoding="utf-8", newline="\n")
        print(OUTPUT_DIR / name)


if __name__ == "__main__":
    main()
