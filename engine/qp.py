"""QP convexo com limites simples e matriz pentadiagonal cíclica (pista fechada)."""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy.linalg import cho_solve_banded, cholesky_banded

_BANDWIDTH = 4


@lru_cache(maxsize=16)
def _folded_layout(n: int) -> tuple[np.ndarray, tuple[tuple[np.ndarray, np.ndarray], ...]]:
    """Ordem 0, n-1, 1, n-2, ...: dobra o laço ao meio e elimina os cantos da matriz.

    Vizinhos a até 2 posições no laço ficam a até 4 na ordem dobrada, então a
    matriz cíclica vira uma matriz em banda comum, com Cholesky em O(n).
    """
    order = np.empty(n, dtype=int)
    order[0::2] = np.arange((n + 1) // 2)
    order[1::2] = n - 1 - np.arange(n // 2)
    position = np.empty(n, dtype=int)
    position[order] = np.arange(n)

    slots = []
    for offset in range(3):
        p = position
        q = np.roll(position, -offset)
        slots.append((np.abs(p - q), np.minimum(p, q)))
    return order, tuple(slots)


def solve_cyclic_box_qp(
    diagonals: tuple[np.ndarray, np.ndarray, np.ndarray],
    linear: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
    start: np.ndarray,
    pinned: np.ndarray,
    tol: float = 1e-8,
    max_iter: int = 60,
) -> np.ndarray:
    """Minimiza 1/2 x'Hx + linear'x com lower <= x <= upper e x[pinned] = start[pinned].

    `diagonals[d][i]` é H[i, (i + d) % n], para d = 0, 1, 2. Usa pontos
    interiores (preditor-corretor): cada iteração custa O(n).
    """
    n = len(linear)
    if n < 5:
        raise ValueError("o QP cíclico exige ao menos 5 variáveis")

    free = ~pinned
    order, slots = _folded_layout(n)
    band = np.zeros((_BANDWIDTH + 1, n))
    for offset, (row, col) in enumerate(slots):
        coupled = free & np.roll(free, -offset)
        band[row, col] = np.where(coupled, diagonals[offset], 0.0)
    band[0, pinned[order]] = 1.0

    d0, d1, d2 = diagonals

    def gradient(x: np.ndarray) -> np.ndarray:
        hx = d0 * x + d1 * np.roll(x, -1) + d2 * np.roll(x, -2)
        hx += np.roll(d1 * x, 1) + np.roll(d2 * x, 2)
        return hx + linear

    room = upper - lower
    x = np.where(pinned, start, np.clip(start, lower + 0.1 * room, upper - 0.1 * room))
    n_bounds = max(2 * int(free.sum()), 1)
    # O piso evita pedir mais precisão do que o ponto flutuante entrega quando
    # o termo linear é quase nulo (ex.: pista circular).
    scale = max(float(np.abs(linear).max()), 1e-3 * float(d0.max()))
    z_low = np.where(free, scale, 0.0)
    z_up = z_low.copy()

    for _ in range(max_iter):
        # Folgas fictícias (1.0) nos pontos fixos, que não participam dos limites.
        s_low = np.where(free, x - lower, 1.0)
        s_up = np.where(free, upper - x, 1.0)
        residual = np.where(free, gradient(x) - z_low + z_up, 0.0)
        gap = float(z_low @ s_low + z_up @ s_up) / n_bounds
        if gap <= tol * scale and np.abs(residual).max() <= tol * scale:
            break

        system = band.copy()
        system[0] += (z_low / s_low + z_up / s_up)[order]
        factor = cholesky_banded(system, lower=True, overwrite_ab=True, check_finite=False)

        def direction(comp_low: np.ndarray, comp_up: np.ndarray):
            rhs = np.where(free, -residual + comp_low / s_low - comp_up / s_up, 0.0)
            dx = np.empty(n)
            dx[order] = cho_solve_banded((factor, True), rhs[order], check_finite=False)
            return dx, (comp_low - z_low * dx) / s_low, (comp_up + z_up * dx) / s_up

        def longest_step(dx: np.ndarray, dz_low: np.ndarray, dz_up: np.ndarray) -> float:
            values = np.concatenate([s_low, s_up, z_low, z_up])
            deltas = np.concatenate([dx, -dx, dz_low, dz_up])
            shrinking = deltas < 0.0
            if not shrinking.any():
                return 1.0
            return min(1.0, float((-values[shrinking] / deltas[shrinking]).min()))

        dx, dz_low, dz_up = direction(-z_low * s_low, -z_up * s_up)
        step = longest_step(dx, dz_low, dz_up)
        predicted = float(
            (z_low + step * dz_low) @ (s_low + step * dx) + (z_up + step * dz_up) @ (s_up - step * dx)
        ) / n_bounds
        target = gap * (predicted / gap) ** 3 if gap > 0.0 else 0.0

        dx, dz_low, dz_up = direction(
            np.where(free, target - z_low * s_low - dx * dz_low, 0.0),
            np.where(free, target - z_up * s_up + dx * dz_up, 0.0),
        )
        step = 0.995 * longest_step(dx, dz_low, dz_up)
        x = x + step * dx
        z_low = z_low + step * dz_low
        z_up = z_up + step * dz_up

    return x
