"""O que mais melhora a volta: o efeito de melhorar um pouco cada parâmetro do carro."""
from __future__ import annotations

from dataclasses import dataclass, replace
from math import floor, log, log10

from engine.geometry import Raceline
from engine.solver import solve
from engine.vehicle import Vehicle

# Todos melhoram na mesma proporção, para poderem ser comparados entre si e entre carros.
_IMPROVEMENT = 0.02
# Para que lado cada parâmetro melhora.
_DIRECTION = {
    "mass": -1, "power": 1, "a_accel_max": 1, "a_brake_max": 1, "a_brake_cap": 1, "a_lat_max": 1,
    "cd_a": -1, "cl_a": 1, "crr": -1, "v_max": 1,
}
# O passo é redondo na unidade que a tela mostra: a velocidade máxima, em km/h.
_SHOWN_UNIT = {"v_max": 3.6}
_ROUND_NUMBERS = (1.0, 1.2, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0)


@dataclass
class Gain:
    field: str
    step: float  # quanto o parâmetro muda, com sinal
    lap_delta: float  # quanto a volta muda (s); negativo: mais rápida


def _round_number(value: float) -> float:
    """O número redondo mais próximo: 16,2 → 15; 0,37 → 0,4."""
    scale = 10.0 ** floor(log10(value))
    return scale * min(_ROUND_NUMBERS, key=lambda number: abs(log(value / scale / number)))


def improvement_steps(vehicle: Vehicle) -> dict[str, float]:
    """Uma melhora de cerca de 2% em cada parâmetro, em números redondos."""
    steps = {}
    for field, direction in _DIRECTION.items():
        reference = getattr(vehicle, field) or 0.0
        if field == "cl_a":
            # Um carro sem asa também pode ganhar downforce: vale a escala do arrasto dele.
            reference = max(abs(reference), vehicle.cd_a)
        if reference > 0.0:
            unit = _SHOWN_UNIT.get(field, 1.0)
            steps[field] = direction * _round_number(_IMPROVEMENT * reference * unit) / unit
    return steps


def lap_gains(vehicle: Vehicle, raceline: Raceline, altitude: float, grip: float) -> list[Gain]:
    """Efeito de cada melhora na volta, uma de cada vez, da maior para a menor.

    O traçado fica o mesmo: numa mudança deste tamanho, otimizar de novo muda o resultado em
    0,01 s, menos que a variação do próprio otimizador.
    """

    def lap_time(car: Vehicle) -> float:
        return solve(car.on_track(altitude, grip), raceline).lap_time

    today = lap_time(vehicle)
    gains = [
        Gain(field, step, lap_time(replace(vehicle, **{field: (getattr(vehicle, field) or 0.0) + step})) - today)
        for field, step in improvement_steps(vehicle).items()
    ]
    return sorted(gains, key=lambda gain: gain.lap_delta)
