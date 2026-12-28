from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.interpolate import CubicSpline

from engine.qp import solve_cyclic_box_qp
from engine.track import Track
from engine.vehicle import Vehicle

# Distância mínima do centro do carro até a borda (m), quando não há um veículo definido.
EDGE_MARGIN = 0.5

# Menor e maior offset permitidos em cada amostra da pista.
Bounds = tuple[np.ndarray, np.ndarray]


@dataclass
class Raceline:
    x: np.ndarray
    y: np.ndarray
    s: np.ndarray
    ds: np.ndarray
    kappa: np.ndarray
    # Posição de cada ponto na linha central da pista (m).
    station: np.ndarray
    length: float

    @property
    def n_points(self) -> int:
        return len(self.x)


def lateral_bounds(track: Track, margin: float = EDGE_MARGIN, kerb_use: float = 0.0) -> Bounds:
    """Offsets que deixam `margin` até a borda, ou até `kerb_use` metros além dela onde há zebra."""
    return (
        -np.maximum(track.w_left + kerb_use * track.kerb_left - margin, 0.1),
        np.maximum(track.w_right + kerb_use * track.kerb_right - margin, 0.1),
    )


def car_bounds(track: Track, vehicle: Vehicle) -> Bounds:
    """Onde o centro do carro pode passar: inteiro na pista, mais o que ele usa de zebra."""
    # Um lado do carro fica sempre dentro da pista.
    return lateral_bounds(track, vehicle.edge_margin, min(vehicle.kerb_use, vehicle.width))


def clamp_alphas(track: Track, s_ctrl: np.ndarray, alphas: np.ndarray, bounds: Bounds) -> np.ndarray:
    lower, upper = (np.interp(s_ctrl, track.s, bound, period=track.length) for bound in bounds)
    return np.clip(alphas, lower, upper)


@dataclass
class LineShape:
    """Curvatura e comprimento da linha em cada amostra da pista, com as derivadas pelos offsets.

    `ds[i]` vai da amostra i até a i + 1.
    """

    kappa: np.ndarray
    ds: np.ndarray
    # Raiz do comprimento em torno da amostra: a soma de (kappa * root_length)² é a integral de k² ds.
    root_length: np.ndarray
    # Pelos offsets da amostra anterior, da atual e da seguinte.
    kappa_gradient: tuple[np.ndarray, np.ndarray, np.ndarray]
    bending_gradient: tuple[np.ndarray, np.ndarray, np.ndarray]
    # Pelos offsets das duas pontas do segmento: quanto ele estica e quanto anda de lado.
    ds_gradient: tuple[np.ndarray, np.ndarray]
    ds_rotation: tuple[np.ndarray, np.ndarray]


def line_shape(track: Track, offset: np.ndarray) -> LineShape:
    normal_x, normal_y = track.normal_x, track.normal_y
    next_x, next_y = np.roll(normal_x, -1), np.roll(normal_y, -1)
    x = track.x + offset * normal_x
    y = track.y + offset * normal_y
    out_x, out_y = np.roll(x, -1) - x, np.roll(y, -1) - y
    ds = np.hypot(out_x, out_y)
    out_x, out_y = out_x / ds, out_y / ds
    in_x, in_y, in_len = np.roll(out_x, 1), np.roll(out_y, 1), np.roll(ds, 1)

    angle = np.arctan2(in_x * out_y - in_y * out_x, in_x * out_x + in_y * out_y)
    length = 0.5 * (in_len + ds)
    root_length = np.sqrt(length)
    kappa = angle / length

    stretch = (-(out_x * normal_x + out_y * normal_y), out_x * next_x + out_y * next_y)
    rotation = (-(out_x * normal_y - out_y * normal_x), out_x * next_y - out_y * next_x)

    # O ângulo na amostra é a direção do segmento que sai menos a do que chega.
    turn_out = tuple(r / ds for r in rotation)
    turn_in = tuple(np.roll(r, 1) for r in turn_out)
    stretch_in = tuple(np.roll(s, 1) for s in stretch)
    d_angle = (-turn_in[0], turn_out[0] - turn_in[1], turn_out[1])
    d_length = (0.5 * stretch_in[0], 0.5 * (stretch[0] + stretch_in[1]), 0.5 * stretch[1])

    return LineShape(
        kappa=kappa,
        ds=ds,
        root_length=root_length,
        kappa_gradient=tuple((da - kappa * dl) / length for da, dl in zip(d_angle, d_length)),
        bending_gradient=tuple((da - 0.5 * kappa * dl) / root_length for da, dl in zip(d_angle, d_length)),
        ds_gradient=stretch,
        ds_rotation=rotation,
    )


def _bending(track: Track, offset: np.ndarray) -> tuple[np.ndarray, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Resíduo cuja soma dos quadrados é a integral de k² ds, e as derivadas dele."""
    shape = line_shape(track, offset)
    return shape.kappa * shape.root_length, shape.bending_gradient


def minimize_bending(
    track: Track,
    start: np.ndarray,
    pinned: np.ndarray,
    bounds: Bounds,
    max_iter: int = 30,
    rel_tol: float = 1e-4,
) -> np.ndarray:
    """Offsets da linha de menor curvatura que cabe na pista, com `pinned` fixos em `start`.

    Gauss-Newton: cada passo é um QP que já respeita os limites da pista.
    """
    lower, upper = bounds
    offset = np.clip(start, lower, upper)
    residual, (d_prev, d_here, d_next) = _bending(track, offset)
    cost = float(residual @ residual)
    # Deixa o sistema em metros², independente do espaçamento das amostras.
    scale = (track.length / track.n_points) ** 3

    for _ in range(max_iter):
        h0 = scale * (d_here**2 + np.roll(d_prev, -1) ** 2 + np.roll(d_next, 1) ** 2)
        h1 = scale * (d_here * d_next + np.roll(d_prev * d_here, -1))
        h2 = scale * np.roll(d_prev * d_next, -1)
        gradient = scale * (
            d_here * residual + np.roll(d_prev * residual, -1) + np.roll(d_next * residual, 1)
        )
        curved = h0 * offset + h1 * np.roll(offset, -1) + h2 * np.roll(offset, -2)
        curved += np.roll(h1 * offset, 1) + np.roll(h2 * offset, 2)
        step = solve_cyclic_box_qp((h0, h1, h2), gradient - curved, lower, upper, offset, pinned) - offset

        # Encurta o passo enquanto ele não melhorar a linha de verdade.
        for fraction in 0.5 ** np.arange(8):
            candidate = offset + fraction * step
            residual, (d_prev, d_here, d_next) = _bending(track, candidate)
            new_cost = float(residual @ residual)
            if new_cost < cost:
                break
        else:
            return offset

        offset = candidate
        if cost - new_cost <= rel_tol * cost:
            break
        cost = new_cost

    return offset


def fill_alphas(
    track: Track,
    s_ctrl: np.ndarray,
    alphas: np.ndarray,
    bounds: Bounds | None = None,
) -> np.ndarray:
    """Offset lateral em cada amostra da pista, passando pelos pontos de controle.

    Entre os pontos vale a linha de menor curvatura que cabe na pista. Os
    limites entram no cálculo, em vez de cortar a linha pronta: um corte cria
    quinas, e o tempo de volta passa a depender do número de amostras.
    """
    n = track.n_points
    # Cada ponto vai para a amostra mais próxima, a mesma em que a UI o desenha.
    nodes = np.rint(np.asarray(s_ctrl) / (track.length / n)).astype(int) % n
    pinned = np.zeros(n, dtype=bool)
    pinned[nodes] = True
    start = np.interp(track.s, s_ctrl, alphas, period=track.length)
    start[nodes] = alphas
    return minimize_bending(track, start, pinned, bounds or lateral_bounds(track))


def raceline_from_alphas(
    track: Track,
    s_ctrl: np.ndarray,
    alphas: np.ndarray,
    n_samples: int = 600,
    bounds: Bounds | None = None,
) -> Raceline:
    """Traçado que passa pelos pontos de controle. Com um veículo, `bounds` vem de `car_bounds`."""
    s_ctrl = np.asarray(s_ctrl, dtype=float)
    alphas = np.asarray(alphas, dtype=float)
    if len(s_ctrl) != len(alphas):
        raise ValueError("s_ctrl e alphas devem ter o mesmo tamanho")
    if len(s_ctrl) < 3:
        raise ValueError("são necessários ao menos 3 pontos de controle")
    if np.any(np.diff(s_ctrl) <= 0):
        raise ValueError("s_ctrl deve ser estritamente crescente")

    offset = fill_alphas(track, s_ctrl, alphas, bounds)
    points = np.column_stack([
        track.x + offset * track.normal_x,
        track.y + offset * track.normal_y,
    ])
    closed = np.vstack([points, points[:1]])
    chord = np.concatenate(([0.0], np.cumsum(np.hypot(*np.diff(closed, axis=0).T))))
    spline = CubicSpline(chord, closed, bc_type="periodic")
    t = np.linspace(0.0, chord[-1], n_samples, endpoint=False)

    x, y = spline(t).T
    dx, dy = spline(t, 1).T
    ddx, ddy = spline(t, 2).T

    denom = (dx**2 + dy**2) ** 1.5
    kappa = (dx * ddy - dy * ddx) / np.maximum(denom, 1e-12)

    seg = np.hypot(np.diff(np.append(x, x[0])), np.diff(np.append(y, y[0])))
    s = np.concatenate(([0.0], np.cumsum(seg[:-1])))
    length = float(seg.sum())

    station = np.interp(t, chord, np.append(track.s, track.length))

    return Raceline(x=x, y=y, s=s, ds=seg, kappa=kappa, station=station, length=length)
