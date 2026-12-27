from __future__ import annotations

import numpy as np

from engine.geometry import EDGE_MARGIN, lateral_bounds, line_shape, minimize_bending
from engine.qp import solve_cyclic_box_qp
from engine.sensitivity import lap_time_sensitivities
from engine.solver import speed_profile
from engine.track import Track
from engine.vehicle import Vehicle

# Abaixo desta curvatura (raio de 500 m) a linha conta como reta.
_STRAIGHT_KAPPA = 2e-3
# Peso mínimo da curvatura no modelo, relativo à média da pista. Segura a linha
# onde o tempo hoje não depende da curvatura, mas passaria a depender.
_BENDING_FLOOR = 0.1


def _min_curvature_offset(track: Track, margin: float) -> np.ndarray:
    n = track.n_points
    return minimize_bending(track, np.zeros(n), np.zeros(n, dtype=bool), margin, rel_tol=1e-6)


def optimize_min_curvature(
    track: Track,
    n_ctrl: int = 96,
    margin: float = 1.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Linha de menor curvatura da pista inteira, amostrada em `n_ctrl` pontos de controle."""
    n = track.n_points
    offset = _min_curvature_offset(track, margin)
    nodes = np.linspace(0, n, min(n_ctrl, n), endpoint=False).astype(int)
    return track.s[nodes], offset[nodes]


def optimize_lap_time(
    track: Track,
    vehicle: Vehicle,
    n_ctrl: int = 96,
    margin: float = EDGE_MARGIN,
) -> tuple[np.ndarray, np.ndarray]:
    """Traçado de menor tempo de volta para este veículo, em até `n_ctrl` pontos de controle.

    Parte da linha de menor curvatura e só aceita passos que baixam o tempo
    simulado. É um ótimo local: pode haver uma linha um pouco mais rápida.
    """
    offset = _minimize_lap_time(track, vehicle, _min_curvature_offset(track, margin), margin)
    nodes = _pick_control_nodes(track, offset, n_ctrl, margin)
    return track.s[nodes], offset[nodes]


def _spread(values: np.ndarray, reach: int) -> np.ndarray:
    """Média móvel cíclica (janela de Hann) com `reach` amostras para cada lado."""
    if reach == 0:
        return values
    weights = np.hanning(2 * reach + 3)[1:-1]
    weights /= weights.sum()
    return sum(w * np.roll(values, shift - reach) for shift, w in enumerate(weights))


def _minimize_lap_time(
    track: Track,
    vehicle: Vehicle,
    offset: np.ndarray,
    margin: float,
    max_iter: int = 60,
    rel_tol: float = 2e-5,
) -> np.ndarray:
    """Programação quadrática sequencial sobre o tempo de volta simulado.

    O gradiente é o do tempo de volta. No modelo quadrático, cada trecho resiste
    a curvar na proporção do tempo que a curvatura custa ali. O custo se
    concentra no ápice exato; `reach` espalha essa resistência para os vizinhos,
    senão abrir o ápice só passaria o gargalo para a amostra ao lado.
    """
    lower, upper = lateral_bounds(track.w_right, track.w_left, margin)
    pinned = np.zeros(track.n_points, dtype=bool)
    shape = line_shape(track, offset)
    profile = speed_profile(vehicle, shape.kappa, shape.ds)
    iterations = 0

    for reach in (6, 3, 0):
        damping = 1.0
        small_gains = 0
        while iterations < max_iter and small_gains < 3 and damping < 130.0:
            iterations += 1
            by_kappa, by_length = lap_time_sensitivities(vehicle, shape.kappa, shape.ds, profile)
            by_kappa = np.maximum(by_kappa, 0.0)
            by_length = np.maximum(by_length, 0.0)
            k_prev, k_here, k_next = shape.kappa_gradient
            l_here, l_next = shape.ds_gradient
            side_here, side_next = shape.ds_rotation

            pull = by_kappa * np.sign(shape.kappa)
            gradient = (
                k_here * pull + np.roll(k_prev * pull, -1) + np.roll(k_next * pull, 1)
                + l_here * by_length + np.roll(l_next * by_length, 1)
            )
            stiffness = _spread(by_kappa, reach) / np.maximum(np.abs(shape.kappa), _STRAIGHT_KAPPA)
            stiffness = damping * (stiffness + _BENDING_FLOOR * stiffness.mean())
            tension = by_length / shape.ds
            h0 = (
                stiffness * k_here**2 + np.roll(stiffness * k_prev**2, -1) + np.roll(stiffness * k_next**2, 1)
                + tension * side_here**2 + np.roll(tension * side_next**2, 1)
            )
            h1 = (
                stiffness * k_here * k_next + np.roll(stiffness * k_prev * k_here, -1)
                + tension * side_here * side_next
            )
            h2 = np.roll(stiffness * k_prev * k_next, -1)

            scale = 6.0 / max(float(np.median(h0)), 1e-30)
            h0, h1, h2, gradient = h0 * scale, h1 * scale, h2 * scale, gradient * scale
            curved = h0 * offset + h1 * np.roll(offset, -1) + h2 * np.roll(offset, -2)
            curved += np.roll(h1 * offset, 1) + np.roll(h2 * offset, 2)
            step = solve_cyclic_box_qp(
                (h0, h1, h2), gradient - curved, lower, upper, offset, pinned, tol=1e-6
            ) - offset

            for fraction in (1.0, 0.4, 0.15, 0.05):
                new_offset = offset + fraction * step
                new_shape = line_shape(track, new_offset)
                new_profile = speed_profile(vehicle, new_shape.kappa, new_shape.ds)
                if new_profile.lap_time < profile.lap_time:
                    break
            else:
                damping *= 5.0
                continue

            damping = max(damping * (0.5 if fraction == 1.0 else 1.5), 0.1)
            gain = profile.lap_time - new_profile.lap_time
            small_gains = small_gains + 1 if gain < rel_tol * profile.lap_time else 0
            offset, shape, profile = new_offset, new_shape, new_profile

    return offset


def _pick_control_nodes(
    track: Track,
    offset: np.ndarray,
    n_ctrl: int,
    margin: float,
    tol: float = 0.03,
) -> np.ndarray:
    """Amostras que viram pontos de controle, concentradas onde a linha mais precisa delas.

    Entre os pontos vale a menor curvatura (`fill_alphas`). Pontos novos entram onde
    esse preenchimento mais se afasta de `offset`, até `n_ctrl` ou até o erro
    ficar abaixo de `tol` metros.
    """
    n = track.n_points
    n_ctrl = min(n_ctrl, n)
    nodes = np.linspace(0, n, min(24, max(3, n_ctrl // 4)), endpoint=False).astype(int)
    while True:
        pinned = np.zeros(n, dtype=bool)
        pinned[nodes] = True
        start = np.interp(np.arange(n), nodes, offset[nodes], period=n)
        error = np.abs(minimize_bending(track, start, pinned, margin) - offset)

        worst = []
        for first, last in zip(nodes, np.append(nodes[1:], nodes[0] + n)):
            between = np.arange(first + 1, last) % n
            if len(between):
                node = between[error[between].argmax()]
                if error[node] >= tol:
                    worst.append((error[node], node))
        room = n_ctrl - len(nodes)
        if room <= 0 or not worst:
            return nodes

        # Metade dos piores trechos por rodada: cada ponto novo já corrige os vizinhos.
        worst.sort(reverse=True)
        batch = min(room, max(4, (len(worst) + 1) // 2))
        nodes = np.sort(np.append(nodes, [node for _, node in worst[:batch]]))
