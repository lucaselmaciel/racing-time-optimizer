"""Calibra a "Fórmula 1 2025" com as voltas da pole e gera docs/telemetria/calibracao.md.

O arquivo traz os parâmetros ajustados com todas as pistas, para copiar em app/seed.py, e o
erro em cada pista quando ela fica de fora do ajuste.

Uso: python -m validation.calibrate
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np

from app.seed import VEHICLES
from engine import Vehicle
from engine.vehicle import G, RHO_AIR
from validation.comparison import RealLap, all_real_laps, longitudinal_samples, model_lap
from validation.markdown import number, percent, table
from validation.openf1 import ROOT, SEASON, download_missing

NAME = "Fórmula 1 2025"
# Mínimo do regulamento com o piloto (800 kg) mais o combustível de uma volta de classificação.
MASS = 808.0
# Acima da maior velocidade medida: quem limita a reta é o arrasto.
V_MAX = 100.0
WIDTH = 2.0  # máximo do regulamento de 2025 (m)
KERB_USE = 1.0  # meio carro por cima da zebra: aproxima o modelo das voltas reais
# Os mapas feitos por este projeto ficam fora do ajuste. Em Barcelona, a largura dos trechos refeitos é estimada
# (validation/osm_map.py); em Ímola, a medida na foto é quase 1 m maior que a da TUM (validation/photo_map.py).
# Assim, as duas também servem de conferência.
LEFT_OUT = ("catalunya", "imola")
# O ajuste do grip depende da linha, que depende do grip.
ITERATIONS = 4

START = replace(Vehicle(**VEHICLES[0]), name=NAME, mass=MASS, v_max=V_MAX, width=WIDTH, kerb_use=KERB_USE)


def cornering_grip(vehicle: Vehicle, real: np.ndarray, model: np.ndarray, air: np.ndarray | float = 1.0) -> np.ndarray:
    """Aceleração lateral que explica a velocidade real, supondo o mesmo raio de curva do modelo.

    `air` é a densidade do ar na pista dividida pela do nível do mar.
    """
    return vehicle.a_lat_at(model * np.sqrt(air)) * (real / model) ** 2


def fit_cornering_grip(vehicle: Vehicle, real: np.ndarray, model: np.ndarray, air: np.ndarray | float = 1.0) -> Vehicle:
    """Ajusta a_lat = base + slope·air·v² com pouco peso para as curvas fora da tendência."""
    needed = cornering_grip(vehicle, real, model, air)
    terms = np.column_stack([np.ones(len(real)), air * real**2])
    weight = np.ones(len(real))
    for _ in range(30):
        base, slope = np.linalg.lstsq(terms * weight[:, None], needed * weight, rcond=None)[0]
        weight = 1.0 / np.sqrt(np.maximum(np.abs(needed - terms @ (base, slope)), 0.5))
    # a_lat·(1 + ganho·v²), com o ganho de downforce proporcional a cl_a.
    cl_a = slope / base * vehicle.mass * G / (0.5 * RHO_AIR)
    return replace(vehicle, a_lat_max=float(base), cl_a=float(cl_a))


def _limit(speed: np.ndarray, values: np.ndarray, low: int, high: int) -> float:
    """O que o carro entrega no limite: percentil 95 em faixas de 20 km/h, e a mediana delas."""
    limits = []
    for start in range(low, high, 20):
        band = (speed * 3.6 >= start) & (speed * 3.6 < start + 20)
        if band.sum() >= 20:
            limits.append(np.percentile(values[band], 95))
    return float(np.median(limits))


def fit_straight_line(vehicle: Vehicle, samples: dict[str, np.ndarray]) -> Vehicle:
    """Ajusta potência, arrasto, tração e freada.

    O modelo não tem DRS: os trechos com ele aberto entram no ajuste, e o arrasto sai como a
    média de uma volta de classificação. Sem eles, o carro fica lento nas pistas de reta longa.
    """
    speed, accel = samples["speed"], samples["accel"]
    # Arrasto e downforce dependem da velocidade e do ar: `air_speed` é a velocidade que faria
    # a mesma força no nível do mar.
    air_speed = samples["air_speed"]

    # Aceleração cravada: a = P/(m·v) - arrasto·v² - rolamento.
    flat_out = samples["flat_out"] & (speed * 3.6 > 180)
    v, a = speed[flat_out], accel[flat_out]
    rolling = vehicle.crr * G
    terms = np.column_stack([1.0 / v, -air_speed[flat_out] ** 2])
    weight = np.ones(len(v))
    for _ in range(30):
        power, drag = np.linalg.lstsq(terms * weight[:, None], (a + rolling) * weight, rcond=None)[0]
        weight = 1.0 / np.sqrt(np.maximum(np.abs(a + rolling - terms @ (power, drag)), 0.3))
    drag -= rolling * vehicle.downforce_gain  # parte do rolamento que cresce com o downforce
    vehicle = replace(vehicle, power=float(power * vehicle.mass), cd_a=float(drag * vehicle.mass / (0.5 * RHO_AIR)))

    # Sem o arrasto, o que sobra é o pneu. Onde ele cresce com o downforce, divide-se pela
    # carga antes de tirar o percentil: ela já varia dentro de uma faixa.
    braking, pushing = samples["braking"], samples["on_throttle"]
    v_brake, v_push = speed[braking], speed[pushing]
    air_brake, air_push = air_speed[braking], air_speed[pushing]
    brake = -accel[braking] - vehicle.drag_decel(air_brake)
    push = accel[pushing] + vehicle.drag_decel(air_push)
    return replace(
        vehicle,
        a_brake_max=_limit(v_brake, brake / vehicle.load_factor(air_brake), 140, 220),
        a_brake_cap=_limit(v_brake, brake, 220, 320),
        # Saída de curva: abaixo de 140 km/h quem limita é a tração, não a potência.
        a_accel_max=_limit(v_push, push / vehicle.load_factor(air_push), 80, 140),
    )


def calibrate(groups: list[list[RealLap]], pool) -> list[Vehicle]:
    """Um veículo ajustado para cada grupo de pistas."""
    samples = [longitudinal_samples(group) for group in groups]
    vehicles = [fit_straight_line(START, s) for s in samples]
    for _ in range(ITERATIONS):
        jobs = [(real.name, vehicle) for group, vehicle in zip(groups, vehicles) for real in group]
        laps = iter(list(pool.map(model_lap, *zip(*jobs), chunksize=4)))
        for i, group in enumerate(groups):
            real = np.concatenate([lap.corner_speed for lap in group])
            model = np.concatenate([next(laps).corner_speed for _ in group])
            air = np.concatenate([lap.corner_air for lap in group])
            vehicles[i] = fit_straight_line(fit_cornering_grip(vehicles[i], real, model, air), samples[i])
    return vehicles


def build_calibration(used: list[RealLap], vehicle: Vehicle, errors: np.ndarray) -> str:
    rows = [
        ["Massa", f"{number(vehicle.mass, 0)} kg", "fixada: 800 kg do regulamento mais o combustível de uma volta"],
        ["Potência", f"{number(vehicle.power / 1000, 0)} kW", "aceleração cravada acima de 180 km/h"],
        ["Cd·A", f"{number(vehicle.cd_a, 2)} m²", "junto com a potência; média da volta, com e sem DRS"],
        ["Aceleração máxima", f"{number(vehicle.a_accel_max)} m/s²", "saída de curva entre 80 e 140 km/h"],
        ["Frenagem máxima", f"{number(vehicle.a_brake_max)} m/s²", "freadas entre 140 e 220 km/h"],
        ["Teto de freada", f"{number(vehicle.a_brake_cap)} m/s²", "freadas acima de 220 km/h"],
        ["Grip lateral", f"{number(vehicle.a_lat_max)} m/s²", "velocidade mínima nas curvas"],
        ["Cl·A", f"{number(vehicle.cl_a, 2)} m²", "junto com o grip lateral"],
        ["Largura", f"{number(vehicle.width)} m", "fixada: máximo do regulamento"],
        ["Uso da zebra", f"{number(vehicle.kerb_use)} m", "fixado: meio carro, só onde há zebra"],
        ["Rolamento", number(vehicle.crr, 3), "o mesmo dos outros veículos"],
        ["Velocidade máxima", f"{number(vehicle.v_max * 3.6, 0)} km/h", "acima da medida: quem limita é o arrasto"],
    ]
    laps = [[real.title, percent(fitted), percent(unseen)] for real, (fitted, unseen) in zip(used, errors)]
    laps.append(["**Média**", *(percent(value) for value in errors.mean(axis=0))])
    laps.append(["**Erro médio, sem sinal**", *(number(100 * value) + "%" for value in np.abs(errors).mean(axis=0))])
    return f"""# Calibração da "{NAME}"

> Gerado por `python -m validation.calibrate`. Não edite à mão.

Ajuste às voltas da pole de {SEASON} em {len(used)} pistas. São valores efetivos, que fazem o modelo andar como o carro, e não
a ficha técnica dele: potência e arrasto, por exemplo, saem do mesmo ajuste e compensam um ao outro. Arrasto e downforce
são calculados com a densidade do ar na altitude de cada pista.

{table(["Parâmetro", "Valor", "De onde vem"], rows, text_columns=(0, 2))}

## Erro no tempo de volta

{table(["Pista", "Dentro do ajuste", "Fora do ajuste"], laps)}

Fora do ajuste: o carro é calibrado de novo sem aquela pista e só então testado nela. É o erro a esperar numa pista
nova. Positivo: o modelo é mais lento que a pole.
"""


def main() -> None:
    download_missing()
    with ProcessPoolExecutor() as pool:
        used = [real for real in all_real_laps(pool) if real.usable and real.name not in LEFT_OUT]
        # O último grupo tem todas as pistas; cada um dos outros deixa uma de fora.
        groups = [[other for other in used if other is not real] for real in used] + [used]
        *held_out, final = calibrate(groups, pool)
        names = [real.name for real in used]
        inside = pool.map(model_lap, names, [final] * len(used))
        outside = pool.map(model_lap, names, held_out)
        errors = np.array([
            [lap.lap_time / real.lap.lap_time - 1.0 for lap in pair] for real, *pair in zip(used, inside, outside)
        ])

    path = ROOT / "docs" / "telemetria" / "calibracao.md"
    path.write_text(build_calibration(used, final, errors), encoding="utf-8", newline="\n")
    print(path)
    print(final)


if __name__ == "__main__":
    main()
