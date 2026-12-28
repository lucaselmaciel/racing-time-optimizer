from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline


@dataclass
class Track:
    x: np.ndarray
    y: np.ndarray
    w_right: np.ndarray
    w_left: np.ndarray
    s: np.ndarray
    normal_x: np.ndarray
    normal_y: np.ndarray
    kappa: np.ndarray
    length: float
    # Quanto há de zebra em cada borda: 0 sem, 1 com, e uma rampa nas pontas.
    kerb_right: np.ndarray
    kerb_left: np.ndarray

    @property
    def n_points(self) -> int:
        return len(self.x)

    def position_at(self, s: float | np.ndarray, alpha: float | np.ndarray = 0.0):
        s = np.asarray(s) % self.length
        x = np.interp(s, self.s, self.x, period=self.length)
        y = np.interp(s, self.s, self.y, period=self.length)
        nx = np.interp(s, self.s, self.normal_x, period=self.length)
        ny = np.interp(s, self.s, self.normal_y, period=self.length)
        return x + alpha * nx, y + alpha * ny

    def widths_at(self, s: float | np.ndarray):
        s = np.asarray(s) % self.length
        wr = np.interp(s, self.s, self.w_right, period=self.length)
        wl = np.interp(s, self.s, self.w_left, period=self.length)
        return wr, wl


def load_track_csv(path: str | Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    data = np.genfromtxt(path, delimiter=",", comments="#")
    if data.ndim != 2 or data.shape[1] < 4:
        raise ValueError(f"CSV de pista inválido: esperado 4 colunas, obtido {data.shape}")
    x, y, w_right, w_left = data[:, 0], data[:, 1], data[:, 2], data[:, 3]
    if np.hypot(x[0] - x[-1], y[0] - y[-1]) < 1e-6:
        x, y, w_right, w_left = x[:-1], y[:-1], w_right[:-1], w_left[:-1]
    return x, y, w_right, w_left


# Curvatura a partir da qual há zebra: por dentro da curva (raio de 200 m) e por fora, na saída
# (raio de 125 m). A de fora aparece alguns metros depois do trecho mais fechado.
_KERB_INSIDE = 5e-3
_KERB_EXIT = 8e-3
_KERB_EXIT_DISTANCE = 42.0
_KERB_RAMP = 12.0
# Raio mínimo da borda de dentro para caber uma zebra. Em grampos mais fechados que isso, os
# pontos de uma linha por cima dela se amontoariam no centro da curva.
_KERB_EDGE_RADIUS = 3.0


def _kerbs(
    heading: np.ndarray, curvature: np.ndarray, w_right: np.ndarray, w_left: np.ndarray, spacing: float
) -> tuple[np.ndarray, np.ndarray]:
    """Zebras à direita e à esquerda. O mapa da pista não as traz: a posição é estimada."""
    reach = max(round(10.0 / spacing), 1)
    turn = np.roll(heading, -reach) - np.roll(heading, reach)
    kappa = np.arctan2(np.sin(turn), np.cos(turn)) / (2.0 * reach * spacing)
    earlier = np.roll(kappa, round(_KERB_EXIT_DISTANCE / spacing))
    half_ramp = max(round(0.5 * _KERB_RAMP / spacing), 1)

    def around(values: np.ndarray) -> np.ndarray:
        return np.array([np.roll(values, k) for k in range(-half_ramp, half_ramp + 1)])

    def with_ramps(present: np.ndarray, width: np.ndarray, inward: np.ndarray) -> np.ndarray:
        # Raio da borda: o da linha central menos a largura, quando a borda está por dentro.
        fits = 1.0 - inward * (width + _KERB_EDGE_RADIUS) > 0.0
        return around(present & around(fits).all(axis=0)).mean(axis=0)

    # Curvatura positiva é curva para a esquerda.
    return (
        with_ramps((kappa < -_KERB_INSIDE) | (earlier > _KERB_EXIT), w_right, -curvature),
        with_ramps((kappa > _KERB_INSIDE) | (earlier < -_KERB_EXIT), w_left, curvature),
    )


def build_track(
    x: np.ndarray,
    y: np.ndarray,
    w_right: np.ndarray,
    w_left: np.ndarray,
    n_samples: int = 1000,
) -> Track:
    xc = np.append(x, x[0])
    yc = np.append(y, y[0])

    chord = np.concatenate(([0.0], np.cumsum(np.hypot(np.diff(xc), np.diff(yc)))))
    spline_x = CubicSpline(chord, xc, bc_type="periodic")
    spline_y = CubicSpline(chord, yc, bc_type="periodic")

    t_dense = np.linspace(0.0, chord[-1], 20 * len(xc))
    dx = spline_x(t_dense, 1)
    dy = spline_y(t_dense, 1)
    arc_dense = np.concatenate(([0.0], np.cumsum(np.hypot(np.diff(spline_x(t_dense)), np.diff(spline_y(t_dense))))))
    length = float(arc_dense[-1])

    s_uniform = np.linspace(0.0, length, n_samples, endpoint=False)
    t_uniform = np.interp(s_uniform, arc_dense, t_dense)

    xs = spline_x(t_uniform)
    ys = spline_y(t_uniform)
    dxs = spline_x(t_uniform, 1)
    dys = spline_y(t_uniform, 1)
    norm = np.hypot(dxs, dys)
    tx, ty = dxs / norm, dys / norm
    nx, ny = ty, -tx

    ddxs = spline_x(t_uniform, 2)
    ddys = spline_y(t_uniform, 2)
    kappa = (dxs * ddys - dys * ddxs) / np.maximum(norm**3, 1e-12)

    wr = np.interp(t_uniform, chord[:-1], w_right, period=chord[-1])
    wl = np.interp(t_uniform, chord[:-1], w_left, period=chord[-1])

    kerb_right, kerb_left = _kerbs(np.arctan2(ty, tx), kappa, wr, wl, length / n_samples)
    return Track(
        x=xs,
        y=ys,
        w_right=wr,
        w_left=wl,
        s=s_uniform,
        normal_x=nx,
        normal_y=ny,
        kappa=kappa,
        length=length,
        kerb_right=kerb_right,
        kerb_left=kerb_left,
    )
