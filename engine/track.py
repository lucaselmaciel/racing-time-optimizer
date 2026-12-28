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
    # Onde começa cada um dos três setores (m). O primeiro começa na largada.
    sector_starts: np.ndarray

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


def _smooth_curvature(heading: np.ndarray, spacing: float) -> np.ndarray:
    """Curvatura média em 20 m, para um tremor do mapa não parecer uma curva."""
    reach = max(round(10.0 / spacing), 1)
    turn = np.roll(heading, -reach) - np.roll(heading, reach)
    return np.arctan2(np.sin(turn), np.cos(turn)) / (2.0 * reach * spacing)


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
    kappa: np.ndarray, curvature: np.ndarray, w_right: np.ndarray, w_left: np.ndarray, spacing: float
) -> tuple[np.ndarray, np.ndarray]:
    """Zebras à direita e à esquerda. O mapa da pista não as traz: a posição é estimada."""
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


# Uma divisa de setor fica numa reta (raio acima de 300 m), a pelo menos 50 m de uma curva, e
# não se afasta do terço da volta mais que 1/12 dela.
_SECTOR_STRAIGHT = 1.0 / 300.0
_SECTOR_MARGIN = 50.0
_SECTOR_MAX_SHIFT = 1.0 / 12.0


def _sector_starts(kappa: np.ndarray, s: np.ndarray, spacing: float) -> np.ndarray:
    """Início dos três setores: a pista dividida em partes parecidas, sem cortar uma curva.

    No meio de uma curva, a divisa separaria a freada da saída, e um traçado que freia mais
    tarde pareceria ganhar num setor e perder no outro. Não são os setores oficiais.
    """
    n = len(s)
    margin = max(round(_SECTOR_MARGIN / spacing), 1)
    straight = np.abs(kappa) < _SECTOR_STRAIGHT
    clear = np.flatnonzero(np.all([np.roll(straight, k) for k in range(-margin, margin + 1)], axis=0))
    starts = [0]
    for third in (n / 3, 2 * n / 3):
        near = clear[np.abs(clear - third) <= _SECTOR_MAX_SHIFT * n]
        # Sem reta por perto, fica no próprio terço.
        starts.append(near[np.argmin(np.abs(near - third))] if len(near) else round(third))
    return s[starts]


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

    spacing = length / n_samples
    smooth = _smooth_curvature(np.arctan2(ty, tx), spacing)
    kerb_right, kerb_left = _kerbs(smooth, kappa, wr, wl, spacing)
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
        sector_starts=_sector_starts(smooth, s_uniform, spacing),
    )
