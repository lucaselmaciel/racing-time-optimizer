import numpy as np
import pytest

from engine.lap_qp import LOCAL_SIZE, LapQP, apply_cyclic, normal_diagonals, solve_lap_qp


def random_qp(n=24, rows_per_sample=5, seed=0):
    rng = np.random.default_rng(seed)
    factors = rng.normal(size=(n, 3, LOCAL_SIZE))
    return LapQP(
        linear=rng.normal(size=(n, 2)) * 5.0,
        blocks=factors.transpose(0, 2, 1) @ factors,
        offset_hessian=normal_diagonals(rng.normal(size=(5, n)), first=-2),
        rows=rng.normal(size=(n, rows_per_sample, LOCAL_SIZE)),
        limits=rng.uniform(0.0, 1.0, (n, rows_per_sample)),
        lower=-rng.uniform(0.01, 0.5, (n, 2)),
        upper=rng.uniform(0.01, 0.5, (n, 2)),
    )


def dense_rows(qp):
    """As restrições como matriz comum, montada direto da definição das 8 variáveis locais."""
    n, r, _ = qp.rows.shape
    dense = np.zeros((n * r, 2 * n))
    local = [(-2, 0), (-1, 0), (0, 0), (1, 0), (2, 0), (-1, 1), (0, 1), (1, 1)]
    for i in range(n):
        for column, (sample, variable) in enumerate(local):
            dense[i * r:(i + 1) * r, 2 * ((i + sample) % n) + variable] += qp.rows[i, :, column]
    return dense


@pytest.mark.parametrize("seed", range(4))
def test_solution_meets_the_optimality_conditions(seed):
    qp = random_qp(seed=seed)
    x, force = solve_lap_qp(qp)
    rows = dense_rows(qp)
    slack = qp.limits.ravel() - rows @ x.ravel()
    assert slack.min() > -1e-5
    assert np.all(x >= qp.lower - 1e-9) and np.all(x <= qp.upper + 1e-9)
    assert force.min() >= 0.0
    assert np.abs(force.ravel() * slack).max() < 1e-3
    assert (slack < 1e-4).any()  # senão o teste não exercita as restrições

    # O gradiente se equilibra com a força das restrições; o que sobra só pode empurrar a
    # variável contra o limite simples em que ela já está encostada.
    balance = qp.curved(x) + qp.linear + (rows.T @ force.ravel()).reshape(x.shape)
    room = np.where(balance > 0.0, x - qp.lower, qp.upper - x)
    assert np.abs(balance * room).max() < 1e-3


def test_normal_diagonals_match_the_dense_product():
    n = 13
    row = np.random.default_rng(1).normal(size=(4, n))
    dense = np.zeros((n, n))
    for i in range(n):
        for k in range(4):
            dense[i, (i - 2 + k) % n] = row[k, i]
    x = np.random.default_rng(2).normal(size=n)
    assert apply_cyclic(normal_diagonals(row, first=-2), x) == pytest.approx(dense.T @ (dense @ x))


def test_rejects_too_few_samples():
    with pytest.raises(ValueError):
        solve_lap_qp(random_qp(n=8))
