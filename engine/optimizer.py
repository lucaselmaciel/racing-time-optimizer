from __future__ import annotations

import numpy as np

from engine.geometry import EDGE_MARGIN, LineShape, lateral_bounds, line_shape, minimize_bending
from engine.lap_model import driven_curvature, linearize_lap
from engine.lap_qp import LapQP, normal_diagonals, solve_lap_qp
from engine.solver import SpeedProfile, speed_profile
from engine.track import Track
from engine.vehicle import Vehicle

# Custo de mudar a curvatura de uma amostra para a outra. Com 1.0, ir de zero ao limite
# de grip em uma só amostra custa o tempo que o carro leva para passar por ela. Sem isso
# a linha treme entre as amostras: ganha tempo no cálculo grosseiro e perde no fino.
_ROUGHNESS_COST = 1.0
# Custo (s/m²) de sair da linha que os pontos de controle conseguem desenhar.
_CONTROL_COST = 1e6
_MAX_STEP = 4.0  # maior passo lateral por iteração (m)
_MIN_ROOM = 1e-7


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

    Primeiro acha a melhor linha com todas as amostras livres; depois escolhe os pontos
    de controle e refaz a busca só entre as linhas que eles conseguem desenhar.
    """
    # Mais perto da borda que isto a linha não é desenhada, então não adianta procurar.
    margin = max(margin, EDGE_MARGIN)
    offset = _minimize_lap_time(track, vehicle, _min_curvature_offset(track, margin), margin)
    nodes = _pick_control_nodes(track, offset, n_ctrl)
    offset = _minimize_lap_time(track, vehicle, offset, margin, nodes)
    return track.s[nodes], offset[nodes]


def _through_nodes(track: Track, offset: np.ndarray, nodes: np.ndarray) -> np.ndarray:
    """A linha que a UI desenha a partir destes pontos de controle (ver `fill_alphas`).

    A margem é sempre a dela, mesmo que a pedida ao otimizador seja maior.
    """
    n = track.n_points
    pinned = np.zeros(n, dtype=bool)
    pinned[nodes] = True
    start = np.interp(np.arange(n), nodes, offset[nodes], period=n)
    return minimize_bending(track, start, pinned, EDGE_MARGIN)


def _control_hessian(shape: LineShape, free: np.ndarray) -> list[np.ndarray]:
    """Penalidade que mantém as amostras `free` na linha de menor curvatura entre os pontos."""
    bending = normal_diagonals(np.array(shape.bending_gradient), first=-1)
    row = np.array([np.roll(bending[2], 2), np.roll(bending[1], 1), *bending]) / bending[0]
    return normal_diagonals(row * np.sqrt(_CONTROL_COST * free), first=-2)


class _Roughness:
    """Custo, em segundos, dos saltos de curvatura entre amostras vizinhas."""

    def __init__(self, vehicle: Vehicle, v: np.ndarray, ds: np.ndarray):
        v = np.maximum(v, 1.0)
        grip = np.maximum(vehicle.a_lat_at(v), 0.1 * vehicle.a_lat_max)
        self._weight = np.sqrt(2.0 * _ROUGHNESS_COST * ds / v) * v**2 / grip

    def _jumps(self, shape: LineShape) -> np.ndarray:
        return self._weight * (shape.kappa - np.roll(shape.kappa, 1))

    def cost(self, shape: LineShape) -> float:
        return 0.5 * float(np.sum(self._jumps(shape) ** 2))

    def derivatives(self, shape: LineShape) -> tuple[np.ndarray, list[np.ndarray]]:
        """Gradiente e hessiana (em diagonais) pelos offsets."""
        k_prev, k_here, k_next = shape.kappa_gradient
        row = self._weight * np.array([
            -np.roll(k_prev, 1), k_prev - np.roll(k_here, 1), k_here - np.roll(k_next, 1), k_next,
        ])
        pull = row * self._jumps(shape)
        return sum(np.roll(part, k - 2) for k, part in enumerate(pull)), normal_diagonals(row, first=-2)


def _minimize_lap_time(
    track: Track,
    vehicle: Vehicle,
    offset: np.ndarray,
    margin: float,
    nodes: np.ndarray | None = None,
    max_iter: int = 25,
    rel_tol: float = 1e-5,
) -> np.ndarray:
    """Programação quadrática sequencial sobre o tempo de volta simulado.

    Cada passo resolve linha e velocidade juntas, com os limites do carro em todas as
    amostras. Seguir só o gradiente do tempo trava: ele enxerga o ápice exato de cada
    curva, e abrir esse ponto só passa o gargalo para o vizinho. Um passo só vale se
    baixar o tempo simulado. Com `nodes`, a linha é sempre a que esses pontos desenham.
    """
    lower, upper = lateral_bounds(track.w_right, track.w_left, margin)
    if nodes is not None:
        offset = _through_nodes(track, offset, nodes)
    shape = line_shape(track, offset)
    profile = speed_profile(vehicle, driven_curvature(shape), shape.ds)
    roughness = _Roughness(vehicle, profile.v, shape.ds)
    cost = profile.lap_time + roughness.cost(shape)
    friction_force = None
    qp = None
    reach = 1.0  # maior passo lateral em que o modelo local merece confiança (m)

    for _ in range(max_iter):
        if qp is None:
            qp = _local_qp(track, vehicle, offset, shape, profile, roughness, friction_force, nodes)
        # A folga mínima deixa o QP com interior mesmo onde a linha está na borda.
        qp.lower[:, 0] = np.minimum(np.maximum(lower - offset, -reach), -_MIN_ROOM)
        qp.upper[:, 0] = np.maximum(np.minimum(upper - offset, reach), _MIN_ROOM)
        x, force = solve_lap_qp(qp)
        expected = -qp.value(x)

        new_offset = np.clip(offset + x[:, 0], lower, upper)
        if nodes is not None:
            new_offset = _through_nodes(track, new_offset, nodes)
        new_shape = line_shape(track, new_offset)
        new_profile = speed_profile(vehicle, driven_curvature(new_shape), new_shape.ds)
        new_cost = new_profile.lap_time + roughness.cost(new_shape)

        # O alcance cresce enquanto o modelo acerta o ganho e encolhe quando erra.
        gain = cost - new_cost
        moved = float(np.abs(x[:, 0]).max())
        small = rel_tol * profile.lap_time
        if gain > 0.0:
            offset, shape, profile, cost = new_offset, new_shape, new_profile, new_cost
            friction_force, qp = force, None
            if gain > 0.7 * expected:
                reach = min(max(reach, 2.0 * moved), _MAX_STEP)
            elif gain < 0.3 * expected:
                reach = 0.5 * moved
        else:
            reach = 0.3 * min(moved, reach)
        if expected < small or 0.0 < gain < small or reach < 0.01:
            break

    return offset


def _local_qp(
    track: Track,
    vehicle: Vehicle,
    offset: np.ndarray,
    shape: LineShape,
    profile: SpeedProfile,
    roughness: _Roughness,
    friction_force: np.ndarray | None,
    nodes: np.ndarray | None,
) -> LapQP:
    """QP em volta da linha atual. Os limites do offset ficam para quem chama."""
    v = np.maximum(profile.v, 1.0)
    model = linearize_lap(vehicle, shape, v, friction_force)
    pull, offset_hessian = roughness.derivatives(shape)
    model.linear[:, 0] += pull
    # Um peso mínimo segura a linha onde nada mais depende dela.
    offset_hessian[0] = offset_hessian[0] + 1e-6 * profile.lap_time / track.n_points
    if nodes is not None:
        # Onde a linha encosta na borda, quem manda é a borda, e não a menor curvatura.
        drawn_lower, drawn_upper = lateral_bounds(track.w_right, track.w_left, EDGE_MARGIN)
        free = (offset > drawn_lower + 1e-4) & (offset < drawn_upper - 1e-4)
        free[nodes] = False
        control = _control_hessian(shape, free)
        for d, diagonal in enumerate(offset_hessian):
            control[d] = control[d] + diagonal
        offset_hessian = control

    lower, upper = np.zeros_like(model.linear), np.zeros_like(model.linear)
    slowest = np.maximum(0.25 * v**2, 1.0)
    fastest = np.minimum(4.0 * v**2, vehicle.top_speed**2)
    lower[:, 1] = np.minimum((slowest - v**2) / model.speed_scale, -_MIN_ROOM)
    upper[:, 1] = np.maximum((fastest - v**2) / model.speed_scale, _MIN_ROOM)
    return LapQP(
        linear=model.linear, blocks=model.blocks, offset_hessian=offset_hessian,
        rows=model.rows, limits=model.limits, lower=lower, upper=upper,
    )


def _pick_control_nodes(
    track: Track,
    offset: np.ndarray,
    n_ctrl: int,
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
        error = np.abs(_through_nodes(track, offset, nodes) - offset)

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
