"""Leva a telemetria de uma volta real para as coordenadas das pistas do projeto."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.interpolate import PchipInterpolator

from engine import Track
from validation.openf1 import PoleLap

# Até onde procurar o carro, para cada lado de onde a distância percorrida o põe (m).
_SEARCH_REACH = 200.0


@dataclass
class RealSpeed:
    station: np.ndarray  # posição na linha central (m)
    speed: np.ndarray  # m/s
    time: np.ndarray  # segundos desde a linha de chegada
    offset: np.ndarray  # distância até a linha central (m); positivo: à direita
    beyond_edge: float  # o máximo que a volta passa da borda do mapa (m); negativo: não passa


def smooth(values: np.ndarray, reach: int) -> np.ndarray:
    """Média móvel (janela de Hann) com `reach` amostras para cada lado."""
    window = np.hanning(2 * reach + 3)[1:-1]
    return np.convolve(np.pad(values, reach, mode="edge"), window / window.sum(), "valid")


def fit_to_track(track: Track, lap: PoleLap) -> tuple[np.ndarray, float]:
    """Gira e desloca a volta até ela cair sobre a pista.

    Devolve as posições como números complexos (x + iy) e o máximo que a volta passa da
    borda. Muitos metros indicam que o traçado mudou desde o mapa.
    """
    n = 2000
    center = track.x + 1j * track.y
    reference = np.interp(np.linspace(0.0, track.length, n, endpoint=False), track.s, center, period=track.length)
    path = PchipInterpolator(lap.position_time, lap.position[:, :2])(np.linspace(0.0, lap.lap_time, 6000))
    path = path[:, 0] + 1j * path[:, 1]
    travelled = np.concatenate(([0.0], np.cumsum(np.abs(np.diff(path)))))
    driven = np.interp(np.linspace(0.0, travelled[-1], n, endpoint=False), travelled, path)

    # A correlação circular acha de uma vez o ponto de largada e o giro que melhor encaixam.
    origin = driven.mean()
    correlation = np.fft.ifft(
        np.fft.fft(reference - reference.mean()) * np.conj(np.fft.fft(driven - origin))
    )
    rotation = np.exp(1j * np.angle(correlation[np.abs(correlation).argmax()]))
    shift = reference.mean()

    # Ajuste fino pela distância perpendicular à pista, que deixa a volta deslizar ao longo
    # dela até o lugar certo. O peso cai com a distância: trechos que mudaram de traçado
    # não podem puxar o resto.
    normal = track.normal_x + 1j * track.normal_y
    fitted = (driven - origin) * rotation + shift
    for _ in range(40):
        node = np.abs(fitted[:, None] - center[None, :]).argmin(axis=1)
        side = normal[node]
        error = ((fitted - center[node]) * np.conj(side)).real
        arm = fitted - fitted.mean()
        terms = np.column_stack([(1j * arm * np.conj(side)).real, side.real, side.imag])
        weight = 1.0 / np.sqrt(1.0 + (error / 5.0) ** 2)
        angle, dx, dy = np.linalg.lstsq(terms * weight[:, None], -error * weight, rcond=None)[0]
        turn = np.exp(1j * angle)
        shift = (shift - fitted.mean()) * turn + fitted.mean() + dx + 1j * dy
        rotation *= turn
        fitted = (driven - origin) * rotation + shift

    distance = np.abs(fitted[:, None] - center[None, :])
    node = distance.argmin(axis=1)
    beyond_edge = distance[np.arange(n), node] - np.maximum(track.w_left, track.w_right)[node]
    positions = (lap.position[:, 0] + 1j * lap.position[:, 1] - origin) * rotation + shift
    return positions, float(beyond_edge.max())


def real_speed_on_track(track: Track, lap: PoleLap, step: float = 5.0) -> RealSpeed:
    """Velocidade real a cada `step` metros da linha central."""
    positions, beyond_edge = fit_to_track(track, lap)

    # A distância integrada da velocidade é suave, mas deriva; a posição não deriva, mas
    # tem ruído. A distância dá a forma, e a posição corrige a deriva.
    clock = np.linspace(-2.0, lap.lap_time + 2.0, 4000)
    speed = PchipInterpolator(lap.car_time, lap.speed)(clock)
    distance = np.concatenate(([0.0], np.cumsum(0.5 * (speed[1:] + speed[:-1]) * np.diff(clock))))

    # A distância também diz em que trecho procurar: onde a pista cruza a si mesma, o ponto
    # mais próximo pode ser do outro trecho.
    center = track.x + 1j * track.y
    away = np.abs(positions[:, None] - center[None, :])
    start, end = np.interp([0.0, lap.lap_time], clock, distance)
    expected = np.interp(lap.position_time, clock, distance) * track.length / (end - start)
    turn = 2j * np.pi / track.length
    expected += np.angle(np.exp(turn * (track.s[away.argmin(axis=1)] - expected)).mean()) / turn.imag
    gap = np.angle(np.exp(turn * (track.s[None, :] - expected[:, None]))) / turn.imag
    node = np.where(np.abs(gap) < _SEARCH_REACH, away, np.inf).argmin(axis=1)
    tangent = -track.normal_y[node] + 1j * track.normal_x[node]
    station = track.s[node] + ((positions - center[node]) * np.conj(tangent)).real
    station = np.unwrap(station, period=track.length)

    def drift(lag: float):
        """Quanto a posição se afasta da distância integrada, com a posição atrasada em `lag`."""
        when = lap.position_time + lag
        inside = (when > clock[0]) & (when < clock[-1])
        at = np.interp(when[inside], clock, distance)
        line = np.polyfit(at, station[inside], 1)
        return line, at, station[inside] - np.polyval(line, at)

    # Os dois canais têm atraso entre si: vale o que deixa a diferença mais suave.
    def roughness(lag: float) -> float:
        residual = drift(lag)[2]
        return float(np.std(residual - smooth(residual, 6)))

    lag = min(np.arange(-0.6, 0.61, 0.05), key=roughness)
    line, at, residual = drift(lag)
    station_at = np.polyval(line, distance) + np.interp(distance, at, smooth(residual, 4))
    station_at = np.maximum.accumulate(station_at + 1e-9 * np.arange(len(station_at)))

    grid = np.arange(0.0, track.length, step)
    start = np.interp(0.0, clock, station_at)
    when = np.interp(start + (grid - start) % track.length, station_at, clock)
    aside = ((positions - center[node]) * np.conj(tangent)).imag
    return RealSpeed(
        station=grid,
        speed=np.interp(when, clock, speed),
        time=when,
        offset=-np.interp(when, lap.position_time + lag, aside),
        beyond_edge=beyond_edge,
    )


def slowest_points(speed: np.ndarray, min_drop: float = 8.0) -> np.ndarray:
    """Índices do ponto mais lento de cada curva, numa volta fechada.

    Conta como curva a queda de pelo menos `min_drop` m/s seguida de retomada igual.
    """
    n = len(speed)
    first = int(speed.argmax())
    lap = np.roll(speed, -first)
    corners = []
    high, low = lap[0], None
    for i in range(1, n):
        if low is None:
            high = max(high, lap[i])
            if lap[i] < high - min_drop:
                low = i
        elif lap[i] < lap[low]:
            low = i
        elif lap[i] > lap[low] + min_drop:
            corners.append((low + first) % n)
            high, low = lap[i], None
    return np.array(sorted(corners), dtype=int)
