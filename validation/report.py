"""Compara o modelo com as voltas da pole e gera docs/telemetria/resultados.md e os gráficos.

Uso: python -m validation.report   (baixa o que faltar na primeira vez)
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor

import numpy as np

from app.seed import VEHICLES
from engine import Vehicle
from validation.calibrate import NAME, cornering_grip
from validation.charts import corner_chart, speed_chart
from validation.comparison import ModelLap, RealLap, all_real_laps, longitudinal_samples, model_lap
from validation.markdown import number, percent, table
from validation.openf1 import ROOT, SEASON, download_missing

OUTPUT_DIR = ROOT / "docs" / "telemetria"
GENERIC = Vehicle(**VEHICLES[0])
CALIBRATED = Vehicle(**next(v for v in VEHICLES if v["name"] == NAME))
TRACE_TRACK = "suzuka"
CORNER_CLASSES = ((0, 100, "Lentas"), (100, 150, "Médias"), (150, 200, "Rápidas"), (200, 400, "Muito rápidas"))


def _limits_table(used: list[RealLap]) -> str:
    data = longitudinal_samples(used)
    rows = []
    for low in range(100, 320, 40):
        band = (data["speed"] * 3.6 >= low) & (data["speed"] * 3.6 < low + 40)
        middle = np.array([(low + 20) / 3.6])

        def cell(mask: np.ndarray, percentile: float, sign: float = 1.0) -> str:
            return number(np.percentile(sign * data["accel"][mask], percentile)) if mask.sum() >= 20 else "–"

        # Abaixo de 180 km/h quem limita é a tração, e o acelerador cravado é raro.
        flat_out = band & data["flat_out"] & (low >= 180)
        rows.append([
            f"{low}–{low + 40}",
            cell(band & data["braking"], 95, -1.0),
            *(number(v.brake_available(middle, 0.0)[0]) for v in (GENERIC, CALIBRATED)),
            cell(flat_out, 50),
            *(number(v.accel_available(middle, 0.0)[0]) for v in (GENERIC, CALIBRATED)),
        ])
    return table(
        ["Velocidade (km/h)", "Freada real", "Alto grip", "F1 2025", "Aceleração real", "Alto grip", "F1 2025"], rows
    )


def _sector_table(used: list[RealLap], calibrated: dict[str, ModelLap]) -> str:
    errors = np.array([calibrated[real.name].sectors / real.lap.sectors - 1.0 for real in used])
    rows = [
        [real.title, *(cell for time, error in zip(real.lap.sectors, row) for cell in (number(time, 2), percent(error)))]
        for real, row in zip(used, errors)
    ]
    mean = [cell for column in np.abs(errors).mean(axis=0) for cell in ("", number(100 * column) + "%")]
    return table(
        ["Pista", *(title for k in (1, 2, 3) for title in (f"Setor {k} da pole (s)", "F1 2025"))],
        [*rows, ["**Erro médio, sem sinal**", *mean]],
    )


def build_report(laps: list[RealLap], generic: dict[str, ModelLap], calibrated: dict[str, ModelLap]) -> str:
    used = [real for real in laps if real.usable]
    errors = np.array([
        [model[real.name].lap_time / real.lap.lap_time - 1.0 for model in (generic, calibrated)] for real in used
    ])
    lap_times = table(
        ["Pista", "Pole (s)", "Alto grip (s)", "Diferença", "F1 2025 (s)", "Diferença"],
        [
            [
                real.title, number(real.lap.lap_time, 2),
                number(generic[real.name].lap_time, 2), percent(before),
                number(calibrated[real.name].lap_time, 2), percent(after),
            ]
            for real, (before, after) in zip(used, errors)
        ]
        + [["**Média**", "", "", percent(errors[:, 0].mean()), "", percent(errors[:, 1].mean())],
           ["**Erro médio, sem sinal**", "", "", *(
               cell for column in np.abs(errors).mean(axis=0) for cell in (number(100 * column) + "%", "")
           )][:6]],
    )

    speed, before, after, air = (
        np.concatenate(parts) for parts in (
            [real.corner_speed for real in used],
            [generic[real.name].corner_speed for real in used],
            [calibrated[real.name].corner_speed for real in used],
            [real.corner_air for real in used],
        )
    )
    classes = []
    for low, high, label in CORNER_CLASSES:
        group = (speed * 3.6 >= low) & (speed * 3.6 < high)
        if group.any():
            limits = f"até {high}" if low == 0 else f"acima de {low}" if high >= 400 else f"{low}–{high}"
            classes.append([
                f"{label} ({limits} km/h)",
                str(group.sum()),
                percent(np.median(before[group] / speed[group] - 1.0)),
                percent(np.median(after[group] / speed[group] - 1.0)),
                number(np.median(cornering_grip(CALIBRATED, speed[group], after[group], air[group]))),
                number(np.median(CALIBRATED.a_lat_at(speed[group] * np.sqrt(air[group])))),
            ])
    corners = table(["Curvas", "Quantidade", "Alto grip", "F1 2025", "Grip real estimado", "Grip da F1 2025"], classes)
    excluded = [
        f"- {real.title}: " + (
            "sessão com chuva" if real.lap.rain
            else f"a volta real passa {number(real.on_track.beyond_edge, 0)} m da borda do mapa"
        )
        for real in laps
        if not real.usable
    ]
    return f"""# Resultados da validação com telemetria

> Gerado por `python -m validation.report`. Não edite à mão: as conclusões estão no [README](README.md).

Volta da pole de {SEASON} contra dois veículos do projeto, cada um no traçado otimizado para ele, em {len(used)} pistas:
"{GENERIC.name}" e "{CALIBRATED.name}", esta calibrada com estas mesmas voltas. O erro em pistas fora do ajuste está em
[calibracao.md](calibracao.md). Diferença positiva: o modelo é mais lento. Acelerações em m/s².

## Tempo de volta

{lap_times}

## Tempo por setor

{_sector_table(used, calibrated)}

Setores oficiais da F1. A posição das divisas vem da telemetria (`python -m validation.sectors`) e tem erro de uns 10 m,
o que desloca cerca de 0,15 s de um setor para o vizinho.

## Velocidade nas curvas

{corners}

Mediana de cada grupo. O grip real é estimado pela velocidade mínima, supondo o mesmo raio de curva do modelo.

![Velocidade mínima em cada curva, real e modelo](curvas.svg)

![Velocidade ao longo da volta em {TRACE_TRACK.title()}, real e modelo](velocidade.svg)

## Freada e aceleração

{_limits_table(used)}

Freada: percentil 95. Aceleração: mediana com o acelerador cravado, com e sem DRS. As duas já descontam subidas e
descidas. Os valores do modelo são os do nível do mar.

## Pistas fora da comparação

{chr(10).join(excluded) or "Nenhuma."}
"""


def main() -> None:
    download_missing()
    with ProcessPoolExecutor() as pool:
        laps = all_real_laps(pool)
        used = [real for real in laps if real.usable]
        names = [real.name for real in used]
        generic, calibrated = (
            dict(zip(names, pool.map(model_lap, names, [vehicle] * len(names)))) for vehicle in (GENERIC, CALIBRATED)
        )

    trace = next(real for real in used if real.name == TRACE_TRACK)
    speed, before, after = (
        3.6 * np.concatenate(parts) for parts in (
            [real.corner_speed for real in used],
            [generic[name].corner_speed for name in names],
            [calibrated[name].corner_speed for name in names],
        )
    )
    files = {
        "resultados.md": build_report(laps, generic, calibrated),
        "curvas.svg": corner_chart(speed, {GENERIC.name: before, CALIBRATED.name: after}),
        "velocidade.svg": speed_chart(
            trace.on_track.station, trace.on_track.speed * 3.6, calibrated[trace.name].speed * 3.6, trace.title, CALIBRATED.name
        ),
    }
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (OUTPUT_DIR / name).write_text(text, encoding="utf-8", newline="\n")
        print(OUTPUT_DIR / name)


if __name__ == "__main__":
    main()
