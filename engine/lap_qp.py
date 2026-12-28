"""QP da volta: a linha e a velocidade decididas juntas em todas as amostras de uma pista fechada."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.linalg import cho_solve_banded, cholesky_banded

from engine.qp import _folded_layout

# Cada amostra enxerga o offset de 2 vizinhas para cada lado e a velocidade de 1, nesta ordem.
OFFSET_PREV2, OFFSET_PREV, OFFSET, OFFSET_NEXT, OFFSET_NEXT2, SPEED_PREV, SPEED, SPEED_NEXT = range(8)
LOCAL_SIZE = 8
_LOCAL_SAMPLE = (-2, -1, 0, 1, 2, -1, 0, 1)
_LOCAL_VARIABLE = (0, 0, 0, 0, 0, 1, 1, 1)
_LOWER_ROWS, _LOWER_COLS = np.tril_indices(LOCAL_SIZE)

# As restrições ligam amostras a até 4 posições uma da outra. Com o laço dobrado ao meio
# elas ficam a até 8, com 2 variáveis em cada.
_REACH = 4
_BAND_HEIGHT = 4 * _REACH + 2


@dataclass
class LapQP:
    """Minimiza 1/2 x'Hx + linear'x com rows x <= limits e lower <= x <= upper.

    `x` tem uma linha por amostra: [offset, velocidade]. `blocks[i]` e `rows[i]` usam as
    8 variáveis em volta da amostra i; `offset_hessian[d][i]` soma H[i, (i + d) % n] só
    entre offsets, até d = 4. x = 0 precisa respeitar todos os limites.
    """

    linear: np.ndarray  # (n, 2)
    blocks: np.ndarray  # (n, 8, 8)
    offset_hessian: list[np.ndarray]
    rows: np.ndarray  # (n, r, 8)
    limits: np.ndarray  # (n, r)
    lower: np.ndarray  # (n, 2)
    upper: np.ndarray  # (n, 2)

    def curved(self, x: np.ndarray) -> np.ndarray:
        """H x."""
        out = _scatter((self.blocks @ _gather(x)[:, :, None])[:, :, 0])
        out[:, 0] += apply_cyclic(self.offset_hessian, x[:, 0])
        return out

    def value(self, x: np.ndarray) -> float:
        return float(np.sum(x * (self.linear + 0.5 * self.curved(x))))


def normal_diagonals(row: np.ndarray, first: int) -> list[np.ndarray]:
    """Diagonais cíclicas de R'R, onde a linha i de R tem `row[k][i]` na coluna i + first + k."""
    width = len(row)
    return [
        sum(np.roll(row[k] * row[k + d], first + k) for k in range(width - d))
        for d in range(width)
    ]


def apply_cyclic(diagonals: list[np.ndarray], x: np.ndarray) -> np.ndarray:
    """Matriz simétrica cíclica, dada pelas diagonais de `normal_diagonals`, vezes x."""
    out = diagonals[0] * x
    for d, diagonal in enumerate(diagonals[1:], start=1):
        out += diagonal * np.roll(x, -d) + np.roll(diagonal * x, d)
    return out


@lru_cache(maxsize=16)
def _local_index(n: int) -> np.ndarray:
    """Posição, em `x.ravel()`, das 8 variáveis em volta de cada amostra."""
    sample = (np.arange(n)[:, None] + np.array(_LOCAL_SAMPLE)) % n
    return 2 * sample + np.array(_LOCAL_VARIABLE)


def _gather(x: np.ndarray) -> np.ndarray:
    return x.ravel()[_local_index(len(x))]


def _scatter(local: np.ndarray) -> np.ndarray:
    """Transposta de `_gather`: soma de volta em cada variável."""
    n = len(local)
    return np.bincount(_local_index(n).ravel(), local.ravel(), minlength=2 * n).reshape(n, 2)


@lru_cache(maxsize=16)
def _band_layout(n: int) -> tuple[np.ndarray, np.ndarray, list[np.ndarray]]:
    """Onde cada termo cai na matriz em banda, com o laço dobrado ao meio como em `engine.qp`."""
    order, _ = _folded_layout(n)
    position = np.empty(n, dtype=int)
    position[order] = np.arange(n)

    def slot(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return np.abs(a - b) * (2 * n) + np.minimum(a, b)

    own = np.stack([2 * position, 2 * position + 1], axis=1)
    columns = _gather(own)
    offsets = own[:, 0]
    return (
        own,
        slot(columns[:, _LOWER_ROWS], columns[:, _LOWER_COLS]).ravel(),
        [slot(offsets, np.roll(offsets, -d)) for d in range(_REACH + 1)],
    )


def solve_lap_qp(qp: LapQP, tol: float = 1e-6, max_iter: int = 40) -> tuple[np.ndarray, np.ndarray]:
    """Solução do QP e o multiplicador de cada restrição (n, r), por pontos interiores.

    Preditor-corretor com Cholesky em banda: cada iteração custa O(n).
    """
    n = len(qp.linear)
    if n <= 2 * _REACH:
        raise ValueError("o QP da volta exige ao menos 9 amostras")
    own, block_slots, offset_slots = _band_layout(n)
    size = _BAND_HEIGHT * 2 * n
    base = np.bincount(block_slots, qp.blocks[:, _LOWER_ROWS, _LOWER_COLS].ravel(), minlength=size)
    for slots, diagonal in zip(offset_slots, qp.offset_hessian):
        base += np.bincount(slots, diagonal, minlength=size)
    transposed = qp.rows.transpose(0, 2, 1)

    def times_rows(x: np.ndarray) -> np.ndarray:
        return (qp.rows @ _gather(x)[:, :, None])[:, :, 0]

    def rows_times(y: np.ndarray) -> np.ndarray:
        return _scatter((transposed @ y[:, :, None])[:, :, 0])

    room = qp.upper - qp.lower
    x = np.clip(0.0, qp.lower + 0.05 * room, qp.upper - 0.05 * room)
    scale = max(float(np.abs(qp.linear).max()), 1e-12)
    slack = np.maximum(qp.limits - times_rows(x), 0.05)
    force = np.full_like(slack, 0.1 * scale)
    z_low = np.full_like(x, 0.1 * scale)
    z_up = z_low.copy()
    count = slack.size + 2 * x.size

    for _ in range(max_iter):
        s_low, s_up = x - qp.lower, qp.upper - x
        residual = qp.curved(x) + qp.linear + rows_times(force) - z_low + z_up
        excess = times_rows(x) + slack - qp.limits
        gap = float(np.sum(force * slack) + np.sum(z_low * s_low) + np.sum(z_up * s_up)) / count
        if (
            gap <= tol * scale
            and np.abs(residual).max() <= 100 * tol * scale
            and np.abs(excess).max() <= 1e-6
        ):
            break

        products = (transposed * (force / slack)[:, None, :]) @ qp.rows
        system = base + np.bincount(
            block_slots, products[:, _LOWER_ROWS, _LOWER_COLS].ravel(), minlength=size
        )
        system = system.reshape(_BAND_HEIGHT, 2 * n)
        system[0, own] += z_low / s_low + z_up / s_up
        factor = cholesky_banded(system, lower=True, overwrite_ab=True, check_finite=False)

        def direction(comp: np.ndarray, comp_low: np.ndarray, comp_up: np.ndarray):
            rhs = np.empty(2 * n)
            rhs[own] = (
                comp_low / s_low - comp_up / s_up - residual - rows_times((comp + force * excess) / slack)
            )
            dx = cho_solve_banded((factor, True), rhs, check_finite=False)[own]
            d_slack = -excess - times_rows(dx)
            return (
                dx, d_slack, (comp - force * d_slack) / slack,
                (comp_low - z_low * dx) / s_low, (comp_up + z_up * dx) / s_up,
            )

        def longest_step(dx, d_slack, d_force, dz_low, dz_up) -> float:
            pairs = ((slack, d_slack), (force, d_force), (s_low, dx), (s_up, -dx), (z_low, dz_low), (z_up, dz_up))
            return 1.0 / max(1.0, *(float((-delta / value).max()) for value, delta in pairs))

        predictor = direction(-force * slack, -z_low * s_low, -z_up * s_up)
        step = longest_step(*predictor)
        dx, d_slack, d_force, dz_low, dz_up = predictor
        predicted = float(
            np.sum((force + step * d_force) * (slack + step * d_slack))
            + np.sum((z_low + step * dz_low) * (s_low + step * dx))
            + np.sum((z_up + step * dz_up) * (s_up - step * dx))
        ) / count
        target = gap * (predicted / gap) ** 3

        corrector = direction(
            target - force * slack - d_force * d_slack,
            target - z_low * s_low - dz_low * dx,
            target - z_up * s_up + dz_up * dx,
        )
        step = 0.995 * longest_step(*corrector)
        dx, d_slack, d_force, dz_low, dz_up = corrector
        x = x + step * dx
        slack = slack + step * d_slack
        force = force + step * d_force
        z_low = z_low + step * dz_low
        z_up = z_up + step * dz_up

    return x, force
