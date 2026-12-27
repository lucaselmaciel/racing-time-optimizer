import numpy as np
import pytest
from scipy.optimize import lsq_linear

from engine.qp import solve_cyclic_box_qp


@pytest.mark.parametrize("n", [5, 6, 41, 60])
@pytest.mark.parametrize("seed", range(4))
def test_matches_reference_solver(n, seed):
    rng = np.random.default_rng(seed)
    diag = 2.0 - rng.uniform(0.0, 0.2, n)
    target = rng.normal(0.0, 1.0, n)
    index = np.arange(n)
    matrix = np.zeros((n, n))
    matrix[index, index] = diag
    matrix[index, index - 1] = -1.0
    matrix[index, (index + 1) % n] = -1.0
    hessian = matrix.T @ matrix
    diagonals = tuple(hessian[index, (index + d) % n] for d in range(2)) + (np.ones(n),)

    lower, upper = -rng.uniform(0.2, 2.0, n), rng.uniform(0.2, 2.0, n)
    pinned = np.zeros(n, dtype=bool)
    pinned[rng.choice(n, 2, replace=False)] = True
    start = np.where(pinned, 0.9 * upper, 0.0)

    x = solve_cyclic_box_qp(diagonals, -matrix.T @ target, lower, upper, start, pinned)

    free = ~pinned
    reference = lsq_linear(
        matrix[:, free], target - matrix @ start, bounds=(lower[free], upper[free]), method="bvls", tol=1e-14
    )
    assert np.allclose(x[pinned], start[pinned])
    assert np.allclose(x[free], reference.x, atol=1e-3)  # em metros: 1 mm


def test_everything_pinned_returns_start():
    n = 8
    start = np.linspace(-0.5, 0.5, n)
    diagonals = (np.full(n, 6.0), np.full(n, -4.0), np.ones(n))
    x = solve_cyclic_box_qp(diagonals, np.ones(n), -np.ones(n), np.ones(n), start, np.ones(n, dtype=bool))
    assert np.array_equal(x, start)
