"""Faz o mapa de uma pista que a TUM não tem, com as bordas medidas em fotos aéreas, e gera o CSV dela.

O OpenStreetMap diz por onde a pista passa, com alguns metros de erro. As fotos dizem onde estão as duas
linhas brancas: o meio e a largura saem delas. Só valem fotos com licença aberta (data/README.md).

Uso: python -m validation.photo_map   (baixa as fotos na primeira vez, em menos de 1 minuto)
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy.ndimage import binary_opening, gaussian_filter1d, uniform_filter1d

from engine import build_track
from validation.openf1 import CACHE_DIR, ROOT
from validation.osm_map import circuit_nodes, download, download_circuit, metres_per_degree

# Ortofotos de 2022 da Regione Emilia-Romagna, de 20 cm por pixel, com licença CC BY 4.0.
_PHOTOS = "https://servizigis.regione.emilia-romagna.it/wms/RER2022_RGB"
_LAYER = "RER2022_RGB"
_CREDIT = "# (c) OpenStreetMap contributors, ODbL 1.0; bordas: Regione Emilia-Romagna, ortofoto RER 2022, CC BY 4.0"

# O circuito no OpenStreetMap e os trechos da relação que a F1 não usa.
IMOLA = 9291096
OLD_CHICANE = (176764793, 1025616646, 1025616647)
# Um ponto da linha de largada, lido na foto; em 2025, o primeiro do grid parou 5 m atrás dela. A de chegada, onde
# o mapa começa, não aparece na foto. Ela fica 218 m antes: é o que falta à prova para ter 63 voltas inteiras.
START_LINE = (44.344049, 11.716696)
FINISH_TO_START = 218.0

_TILE = 200.0  # lado de cada foto (m)
_PIXEL = 0.2  # (m)
_REACH = 20.0  # quanto a faixa vai para cada lado do OpenStreetMap (m)
_ALONG, _ACROSS = 0.5, 0.1  # passos da faixa (m)
_NARROWEST, _WIDEST = 3.0, 12.0  # do meio do asfalto até uma borda (m)
_SHORTEST = 15.0  # um pedaço de linha menor que isto não conta (m)
_SPACING = 5.0  # entre os pontos do CSV, como nos arquivos da TUM (m)


class Photos:
    """As fotos ao longo da pista, em metros a partir de `origin` (latitude e longitude)."""

    def __init__(self, name: str, origin: tuple[float, float]):
        self.name, self.origin = name, origin
        self.north, self.east = metres_per_degree(origin[0])
        self.tiles: dict[tuple[int, int], np.ndarray] = {}

    def to_metres(self, lat, lon):
        return (np.asarray(lon) - self.origin[1]) * self.east + 1j * (np.asarray(lat) - self.origin[0]) * self.north

    def _tile(self, key: tuple[int, int]) -> np.ndarray:
        west, south = key[0] * _TILE, key[1] * _TILE
        box = [
            self.origin[0] + south / self.north, self.origin[1] + west / self.east,
            self.origin[0] + (south + _TILE) / self.north, self.origin[1] + (west + _TILE) / self.east,
        ]
        size, file = round(_TILE / _PIXEL), f"{self.name}_photos/{key[0]}_{key[1]}.bmp"
        content = download(file, _PHOTOS, params=dict(
            service="WMS", version="1.3.0", request="GetMap", layers=_LAYER, styles="", crs="EPSG:4326",
            bbox=",".join(f"{value:.9f}" for value in box), width=size, height=size, format="image/bmp",
        ))
        try:
            return read_bitmap(content)
        except ValueError:
            (CACHE_DIR / "maps" / file).unlink()  # veio um aviso de erro: a próxima vez pede de novo
            raise

    def at(self, points: np.ndarray) -> np.ndarray:
        """A cor da foto em cada ponto (vermelho, verde e azul)."""
        column, row = np.floor(points.real / _TILE).astype(int), np.floor(points.imag / _TILE).astype(int)
        missing = {key for key in set(zip(column.ravel().tolist(), row.ravel().tolist())) if key not in self.tiles}
        with ThreadPoolExecutor(3) as pool:
            self.tiles.update(zip(missing, pool.map(self._tile, missing)))
        colors = np.zeros((*points.shape, 3), np.uint8)
        for key in set(zip(column.ravel().tolist(), row.ravel().tolist())):
            here = (column == key[0]) & (row == key[1])
            tile = self.tiles[key]
            x = ((points.real[here] - key[0] * _TILE) / _PIXEL).astype(int)
            y = ((points.imag[here] - key[1] * _TILE) / _PIXEL).astype(int)
            colors[here] = tile[np.minimum(y, len(tile) - 1), np.minimum(x, len(tile) - 1)]
        return colors


def read_bitmap(content: bytes) -> np.ndarray:
    """Um BMP de 24 bits sem compressão: a primeira linha é a de baixo, isto é, a do sul."""
    number = lambda at, size: int.from_bytes(content[at:at + size], "little", signed=True)
    width, height = number(18, 4), number(22, 4)
    if content[:2] != b"BM" or number(28, 2) != 24 or number(30, 4) != 0 or height < 0:
        raise ValueError("a foto não veio no formato esperado")
    line = (3 * width + 3) // 4 * 4
    pixels = np.frombuffer(content, np.uint8, line * height, number(10, 4)).reshape(height, line)
    return pixels[:, : 3 * width].reshape(height, width, 3)[:, :, ::-1]


def _follow(score: np.ndarray, step_cost: float) -> np.ndarray:
    """O caminho de maior nota ao longo da volta: uma coluna por linha, andando até duas de cada vez."""
    count = len(score)
    score = np.concatenate([score, score])  # duas voltas, para o começo emendar com o fim
    moves = np.arange(-2, 3)
    best, origin = score[0], np.zeros(score.shape, np.int8)
    for i in range(1, len(score)):
        options = np.full((len(moves), score.shape[1]), -np.inf)
        for option, move in zip(options, moves):
            inside = slice(max(0, -move), score.shape[1] - max(0, move))
            option[inside] = best[max(0, move):score.shape[1] + min(0, move)] - step_cost * abs(move)
        chosen = options.argmax(axis=0)
        origin[i] = moves[chosen]
        best = options.max(axis=0) + score[i]
    path = np.zeros(len(score), int)
    path[-1] = best.argmax()
    for i in range(len(score) - 1, 0, -1):
        path[i - 1] = path[i] + origin[i, path[i]]
    return np.concatenate([path[count:count + count // 2], path[count // 2:count]])


def find_edges(strip: np.ndarray, offsets: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    """Onde estão as linhas brancas da esquerda e da direita em cada posição da faixa, e onde se vê mesmo a linha.

    `strip` é a volta desenrolada: [posição, afastamento, cor]. Positivo é à direita.
    """
    across = offsets[1] - offsets[0]
    color = uniform_filter1d(strip.astype(float), 5, axis=0, mode="wrap")
    light, vivid = color.mean(axis=2), color.max(axis=2) - color.min(axis=2)
    tone = color / (color.sum(axis=2, keepdims=True) + 1.0)

    def around(values: np.ndarray, first: float, last: float) -> np.ndarray:
        """Média entre `first` e `last` metros à direita de cada afastamento."""
        total = np.cumsum(np.pad(values, ((0, 0), (1, 0))), axis=1)
        column, limit = np.arange(values.shape[1]), values.shape[1] - 1
        start, end = (np.clip(column + round(metres / across), 0, limit) for metres in (first, last))
        return (total[:, end + 1] - total[:, start]) / (end + 1 - start)

    # O meio do asfalto: a faixa de 8 m com a cor mais comum perto do OpenStreetMap, que erra alguns metros.
    near = np.abs(offsets) < 6.0
    common = np.median(tone[:, near].reshape(-1, 3), axis=0)
    # O brilho de 200 m de pista: num trecho curto em que o OpenStreetMap erra, quase tudo em volta é grama.
    level = uniform_filter1d(np.median(light[:, near], axis=1), 401, mode="wrap")[:, None]
    plain = (np.abs(tone - common).max(axis=2) < 0.04) & (light < 1.3 * level + 10.0)
    likely = 3.0 * around(plain.astype(float), -4.0, 4.0) - 0.02 * np.abs(offsets)
    likely[:, np.abs(offsets) > 9.0] = -50.0
    middle = gaussian_filter1d(offsets[_follow(likely, 0.3)], 10, mode="wrap")[:, None]

    from_middle = offsets - middle
    inner = np.abs(from_middle) < 2.5
    road_tone = np.stack([np.median(row[mask], axis=0) for row, mask in zip(tone, inner)])[:, None, :]
    road_light = np.array([np.median(row[mask]) for row, mask in zip(light, inner)])[:, None]
    not_road = (np.abs(tone - road_tone).max(axis=2) > 0.04) | (light > 1.35 * road_light + 10.0)

    line = around(light, -0.1, 0.1)
    rows = np.arange(len(strip))
    result = []
    for side in (-1, 1):
        inside = sorted((-side * 0.4, -side * 2.4))
        outside = sorted((side * 0.4, side * 1.6))
        light_inside, vivid_inside = around(light, *inside), around(vivid, *inside)
        contrast = np.clip((line - light_inside) / (light_inside + 15.0), 0.0, 0.8) / 0.8
        grey = np.clip(1.0 - vivid_inside / 45.0, 0.0, 1.0)
        change = np.abs(around(light, *outside) - light_inside) + np.abs(around(vivid, *outside) - vivid_inside)
        # Entre o meio e a borda só há asfalto: cada metro de grama, brita ou muro custa pontos.
        crossed = not_road & ~inner & (side * from_middle > 0.0)
        crossed = np.cumsum(crossed[:, ::side], axis=1)[:, ::side] * across
        score = (3.0 * contrast + 0.7 * np.clip(change / 60.0, 0.0, 1.0) + 0.5) * grey - 1.5 * np.clip(crossed - 0.7, 0.0, 6.0)
        away = side * from_middle
        path = _follow(np.where((away < _NARROWEST) | (away > _WIDEST), -50.0, score), 0.6)

        # A linha aparece onde é mais clara que o asfalto ao lado dela, na maior parte dos 10 m em volta.
        sharp = uniform_filter1d(strip.astype(float).mean(axis=2), 3, axis=0, mode="wrap")
        shift = lambda metres: sharp[rows, np.clip(path + round(metres / across), 0, len(offsets) - 1)]
        brightest = np.max([shift(metres) for metres in (-0.2, -0.1, 0.0, 0.1, 0.2)], axis=0)
        beside = np.mean([shift(-side * metres) for metres in np.arange(0.6, 2.4, 0.2)], axis=0)
        mostly = lambda seen: uniform_filter1d(seen.astype(float), 20, mode="wrap") >= 0.5
        seen = mostly(brightest > 1.15 * beside + 5.0) & mostly(crossed[rows, path] <= 0.7)
        # Um pedaço curto no meio da sombra costuma ser a borda da própria sombra.
        seen = binary_opening(np.tile(seen, 3), np.ones(round(_SHORTEST / _ALONG)))[len(seen):2 * len(seen)]
        result.append((offsets[path], seen))
    return result


def bridge(edge: np.ndarray, seen: np.ndarray) -> np.ndarray:
    """Liga em linha reta as pontas visíveis de cada trecho em que a linha não aparece."""
    count = len(edge)
    return np.interp(np.arange(count), np.concatenate([np.flatnonzero(seen) + lap * count for lap in (-1, 0, 1)]), np.tile(edge[seen], 3))


def unroll(line: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Um ponto a cada `_ALONG` metros da volta e o vetor de um metro para a direita em cada um.

    A linha vai reta de um ponto do mapa ao outro, só com as quinas arredondadas. Uma curva suave pelos pontos
    sairia até 10 m do lugar nas retas, onde eles ficam a centenas de metros uns dos outros.
    """
    closed = np.append(line, line[0])
    travelled = np.concatenate(([0.0], np.cumsum(np.abs(np.diff(closed)))))
    base = np.interp(np.linspace(0.0, travelled[-1], round(travelled[-1] / _ALONG), endpoint=False), travelled, closed)
    base = gaussian_filter1d(base.real, 5.0 / _ALONG, mode="wrap") + 1j * gaussian_filter1d(base.imag, 5.0 / _ALONG, mode="wrap")
    ahead = np.roll(base, -4) - np.roll(base, 4)
    return base, -1j * ahead / np.abs(ahead)


def measure(name: str, osm: dict, skip: tuple[int, ...], start_line: tuple[float, float], finish_to_start: float) -> np.ndarray:
    """O mapa da pista, a partir da chegada: uma linha por ponto, [x, y, largura à direita, largura à esquerda]."""
    lat, lon = circuit_nodes(osm, skip)
    photos = Photos(name, (float(lat.mean()), float(lon.mean())))
    base, right = unroll(photos.to_metres(lat, lon))
    offsets = np.arange(-round(_REACH / _ACROSS), round(_REACH / _ACROSS) + 1) * _ACROSS
    found = find_edges(photos.at(base[:, None] + offsets * right[:, None]), offsets)
    left_seen, right_seen = (round(100 * seen.mean()) for _, seen in found)
    print(f"  linha branca visível em {left_seen}% da volta à esquerda e {right_seen}% à direita")
    first, last = (gaussian_filter1d(bridge(edge, seen), 4.0 / _ALONG, mode="wrap") for edge, seen in found)

    center, half = base + right * (first + last) / 2.0, (last - first) / 2.0
    travelled = np.concatenate(([0.0], np.cumsum(np.abs(np.diff(np.append(center, center[0]))))))
    length = travelled[-1]
    finish = travelled[np.abs(center - photos.to_metres(*start_line)).argmin()] - finish_to_start
    at = finish + np.linspace(0.0, length, round(length / _SPACING), endpoint=False)
    center, half = (np.interp(at, travelled[:-1], values, period=length) for values in (center, half))
    return np.column_stack([center.real, center.imag, half, half])


def main() -> None:
    points = measure("imola", download_circuit("imola", IMOLA), OLD_CHICANE, START_LINE, FINISH_TO_START)
    path = ROOT / "data" / "tracks" / "imola.csv"
    lines = [_CREDIT, "# x_m,y_m,w_tr_right_m,w_tr_left_m", *("{:.3f},{:.3f},{:.3f},{:.3f}".format(*point) for point in points)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    width = 2.0 * points[:, 2]
    print(path)
    print(f"  {build_track(*points.T).length:.0f} m de comprimento, de {width.min():.1f} a {width.max():.1f} m de largura")


if __name__ == "__main__":
    main()
