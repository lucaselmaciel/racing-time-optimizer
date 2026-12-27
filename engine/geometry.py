from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.interpolate import CubicSpline

from engine.qp import solve_cyclic_box_qp
from engine.track import Track

EDGE_MARGIN = 0.5  # distância mínima do centro do carro até a borda (m)


@dataclass
class Raceline:
    x: np.ndarray
    y: np.ndarray
    s: np.ndarray
    ds: np.ndarray
    kappa: np.ndarray
    length: float

    @property
    def n_points(self) -> int:
        return len(self.x)


def _lateral_bounds(w_right: np.ndarray, w_left: np.ndarray, margin: float) -> tuple[np.ndarray, np.ndarray]:
    return -np.maximum(w_left - margin, 0.1), np.maximum(w_right - margin, 0.1)


def clamp_alphas(track: Track, s_ctrl: np.ndarray, alphas: np.ndarray, margin: float = EDGE_MARGIN) -> np.ndarray:
    w_right, w_left = track.widths_at(s_ctrl)
    return np.clip(alphas, *_lateral_bounds(w_right, w_left, margin))


def _bending(track: Track, offset: np.ndarray) -> tuple[np.ndarray, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Curvatura da linha em cada amostra e a derivada dela pelos offsets vizinhos.

    O resíduo é ângulo / sqrt(comprimento), medido na própria linha: a soma dos
    quadrados é a integral de k² ds. As derivadas são em relação ao offset da
    amostra anterior, da atual e da seguinte.
    """
    x = track.x + offset * track.normal_x
    y = track.y + offset * track.normal_y
    out_x, out_y = np.roll(x, -1) - x, np.roll(y, -1) - y
    in_x, in_y = np.roll(out_x, 1), np.roll(out_y, 1)
    out_len, in_len = np.hypot(out_x, out_y), np.hypot(in_x, in_y)

    angle = np.arctan2(in_x * out_y - in_y * out_x, in_x * out_x + in_y * out_y)
    length = 0.5 * (in_len + out_len)
    weight = 1.0 / np.sqrt(length)
    residual = angle * weight

    def derivative(shift: int, sign_in: float, sign_out: float) -> np.ndarray:
        nx, ny = np.roll(track.normal_x, shift), np.roll(track.normal_y, shift)
        d_angle = (
            sign_out * (out_x * ny - out_y * nx) / out_len**2
            - sign_in * (in_x * ny - in_y * nx) / in_len**2
        )
        d_length = 0.5 * (
            sign_out * (out_x * nx + out_y * ny) / out_len
            + sign_in * (in_x * nx + in_y * ny) / in_len
        )
        return weight * d_angle - 0.5 * residual / length * d_length

    return residual, (derivative(1, -1.0, 0.0), derivative(0, 1.0, -1.0), derivative(-1, 0.0, 1.0))


def minimize_bending(
    track: Track,
    start: np.ndarray,
    pinned: np.ndarray,
    margin: float = EDGE_MARGIN,
    max_iter: int = 30,
    rel_tol: float = 1e-4,
) -> np.ndarray:
    """Offsets da linha de menor curvatura que cabe na pista, com `pinned` fixos em `start`.

    Gauss-Newton: cada passo é um QP que já respeita os limites da pista.
    """
    lower, upper = _lateral_bounds(track.w_right, track.w_left, margin)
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
    margin: float = EDGE_MARGIN,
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
    return minimize_bending(track, start, pinned, margin)


def raceline_from_alphas(
    track: Track,
    s_ctrl: np.ndarray,
    alphas: np.ndarray,
    n_samples: int = 600,
    margin: float = EDGE_MARGIN,
) -> Raceline:
    s_ctrl = np.asarray(s_ctrl, dtype=float)
    alphas = np.asarray(alphas, dtype=float)
    if len(s_ctrl) != len(alphas):
        raise ValueError("s_ctrl e alphas devem ter o mesmo tamanho")
    if len(s_ctrl) < 3:
        raise ValueError("são necessários ao menos 3 pontos de controle")
    if np.any(np.diff(s_ctrl) <= 0):
        raise ValueError("s_ctrl deve ser estritamente crescente")

    offset = fill_alphas(track, s_ctrl, alphas, margin)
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

    return Raceline(x=x, y=y, s=s, ds=seg, kappa=kappa, length=length)
