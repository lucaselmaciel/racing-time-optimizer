from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import brentq

RHO_AIR = 1.225  # densidade do ar no nível do mar (kg/m³)
G = 9.81
DEFAULT_WIDTH = 1.9  # carro de corrida típico (m)
KERB_WIDTH = 1.5  # o máximo que um carro pode usar de zebra (m)


def air_density(altitude: float) -> float:
    """Densidade do ar (kg/m³) numa pista a `altitude` metros.

    Só a pressão cai com a altitude: a temperatura é a mesma em toda pista. A atmosfera padrão
    supõe que esfria (0 °C a 2.200 m), mas as corridas são em dias quentes também no alto.
    """
    return RHO_AIR * (1.0 - 2.25577e-5 * altitude) ** 5.2559


@dataclass
class Vehicle:
    name: str
    mass: float
    power: float
    a_accel_max: float
    a_brake_max: float
    a_lat_max: float
    cd_a: float = 0.0
    cl_a: float = 0.0
    crr: float = 0.0
    v_max: float = 100.0
    # Teto da freada (m/s²), sem contar o arrasto. None: cresce sempre com o downforce.
    a_brake_cap: float | None = None
    width: float = DEFAULT_WIDTH
    # Quanto o carro pode passar da borda onde há zebra (m).
    kerb_use: float = 0.0
    # Densidade do ar na pista (kg/m³): ver `air_density`.
    air_density: float = RHO_AIR

    def on_track(self, altitude: float, grip: float) -> Vehicle:
        """O mesmo carro no ar e no asfalto de uma pista: `grip` multiplica os limites do pneu."""
        return replace(
            self,
            air_density=air_density(altitude),
            a_accel_max=self.a_accel_max * grip,
            a_brake_max=self.a_brake_max * grip,
            a_brake_cap=None if self.a_brake_cap is None else self.a_brake_cap * grip,
            a_lat_max=self.a_lat_max * grip,
        )

    @property
    def edge_margin(self) -> float:
        """Distância mínima do centro do carro até a borda, para ele caber inteiro na pista."""
        return 0.5 * self.width

    @property
    def downforce_gain(self) -> float:
        return 0.5 * self.air_density * self.cl_a / (self.mass * G)

    @property
    def drag_gain(self) -> float:
        return 0.5 * self.air_density * self.cd_a / self.mass

    @property
    def top_speed(self) -> float:
        """Velocidade em que a potência só empata com o arrasto, limitada a `v_max`."""
        rolling = self.crr * G

        def missing_power(v: float) -> float:
            resistance = self.drag_gain * v**2 + rolling * (1.0 + self.downforce_gain * v**2)
            return resistance * v - self.power / self.mass

        if missing_power(self.v_max) <= 0.0:
            return self.v_max
        return float(brentq(missing_power, 0.0, self.v_max))

    def load_factor(self, v: np.ndarray) -> np.ndarray:
        return 1.0 + self.downforce_gain * np.asarray(v) ** 2

    def a_lat_at(self, v: np.ndarray) -> np.ndarray:
        return self.a_lat_max * self.load_factor(v)

    def _ellipse_factor(self, v: np.ndarray, a_y: np.ndarray) -> np.ndarray:
        ratio = np.clip(np.abs(a_y) / self.a_lat_at(v), 0.0, 1.0)
        return np.sqrt(1.0 - ratio**2)

    def drag_decel(self, v: np.ndarray) -> np.ndarray:
        v = np.asarray(v)
        return self.drag_gain * v**2 + self.crr * G * self.load_factor(v)

    def accel_available(self, v: np.ndarray, a_y: np.ndarray) -> np.ndarray:
        v = np.maximum(v, 1.0)
        a_grip = self.a_accel_max * self.load_factor(v) * self._ellipse_factor(v, a_y)
        a_power = self.power / (self.mass * v)
        return np.maximum(np.minimum(a_grip, a_power) - self.drag_decel(v), 0.0)

    def brake_available(self, v: np.ndarray, a_y: np.ndarray) -> np.ndarray:
        grip = self.a_brake_max * self.load_factor(v)
        if self.a_brake_cap is not None:
            grip = np.minimum(grip, self.a_brake_cap)
        return grip * self._ellipse_factor(v, a_y) + self.drag_decel(v)
