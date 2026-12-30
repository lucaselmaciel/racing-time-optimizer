"""Faz o mapa de uma pista com as bordas medidas em fotos aéreas e gera o CSV dela.

Serve para as que a TUM não tem e para as que mudaram depois do mapa dela. O OpenStreetMap diz por onde a pista passa, com alguns metros de erro. As fotos dizem onde estão as duas
linhas brancas: o meio e a largura saem delas. Só valem fotos com licença aberta (data/README.md).

Uso: python -m validation.photo_map [pista ...]   (sem nome, todas; baixa as fotos na primeira vez)
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image
from scipy.ndimage import binary_opening, gaussian_filter1d, uniform_filter1d

from engine import Track, build_track, load_track_csv
from validation.alignment import fit_to_track
from validation.openf1 import CACHE_DIR, ROOT
from validation.osm_map import circuit_nodes, download, download_circuit, metres_per_degree

Box = tuple[float, float, float, float]  # sul, oeste, norte e leste, em graus


@dataclass(frozen=True)
class Circuit:
    photo: Callable[[Box, int], tuple[str, dict]]  # de onde baixar um pedaço quadrado da foto, com tantos pixels de lado
    pixel: float  # (m)
    credit: str
    # O circuito no OpenStreetMap: uma relação, menos os trechos em `skip`, que a F1 não usa; ou os trechos em `ways`.
    relation: int = 0
    skip: tuple[int, ...] = ()
    ways: tuple[int, ...] = ()
    # O mapa começa na linha de chegada, a da cronometragem: um ponto dela, lido na foto (latitude e longitude). Onde ela
    # não aparece, um ponto da de largada e quantos metros antes fica a de chegada.
    line: tuple[float, float] = (0.0, 0.0)
    finish_before: float = 0.0
    # A pista na TUM: o mapa novo fica nas coordenadas do antigo, e os traçados salvos podem passar para ele.
    tum: str | None = None


def _map_service(url: str, layer: str) -> Callable[[Box, int], tuple[str, dict]]:
    """Um serviço de mapas no padrão WMS."""
    return lambda box, size: (url, dict(
        service="WMS", version="1.3.0", request="GetMap", layers=layer, styles="", crs="EPSG:4326",
        bbox=",".join(f"{value:.9f}" for value in box), width=size, height=size, format="image/png",
    ))


def _planetary_computer(item: str) -> Callable[[Box, int], tuple[str, dict]]:
    """Uma foto do programa NAIP, dos Estados Unidos, pelo Planetary Computer da Microsoft."""
    url = "https://planetarycomputer.microsoft.com/api/data/v1/item/bbox/{1:.9f},{0:.9f},{3:.9f},{2:.9f}/{4}x{4}.png"
    return lambda box, size: (url.format(*box, size), dict(
        collection="naip", item=item, assets="image", asset_bidx="image|1,2,3", nodata=0, resampling="bilinear",
    ))


# Só entram fotos com licença aberta: a de cada uma está em data/README.md.
CIRCUITS = {
    "catalunya": Circuit(
        photo=_map_service("https://geoserveis.icgc.cat/servei/catalunya/orto-territorial/wms", "ortofoto_25cm_color_2025"),
        pixel=0.2, credit="ICGC, ortofoto de Catalunya 2025, CC BY 4.0", relation=284540, line=(41.570983, 2.262023), tum="Catalunya",
    ),
    "imola": Circuit(
        photo=_map_service("https://servizigis.regione.emilia-romagna.it/wms/RER2022_RGB", "RER2022_RGB"),
        pixel=0.2, credit="Regione Emilia-Romagna, ortofoto RER 2022, CC BY 4.0",
        relation=9291096, skip=(176764793, 1025616646, 1025616647),  # a chicane antiga
        # É a linha de largada: em 2025, o primeiro do grid parou 5 m atrás dela. São 218 m até a de chegada porque é o
        # que falta à distância oficial da prova para ter 63 voltas inteiras.
        line=(44.344049, 11.716696), finish_before=218.0,
    ),
    "miami": Circuit(
        photo=_planetary_computer("fl_m_2508007_nw_17_030_20251117"),
        pixel=0.2, credit="USDA, NAIP 2025, dominio publico",
        ways=(1485453197, 1017340351, 1485453204, 1472684485, 1485453202, 1485453200, 1472686141),
        line=(25.959802, -80.238696),
    ),
}

# As bordas lidas a olho na foto ampliada, onde o programa se engana: ao lado de um muro, por exemplo, ele pega o topo
# branco dele. De cada trecho, o lado e os pontos (latitude e longitude), na ordem da volta.
READINGS: dict[str, list[dict]] = json.loads((Path(__file__).parent / "edge_readings.json").read_text(encoding="utf-8"))

_TUM = "https://raw.githubusercontent.com/TUMFTM/racetrack-database/e59595d1f3573b30d1ded6a08984935b957688e0/tracks"

_TILE = 200.0  # lado de cada foto (m)
_REACH = 20.0  # quanto a faixa vai para cada lado do OpenStreetMap (m)
_ALONG, _ACROSS = 0.5, 0.1  # passos da faixa (m)
_NARROWEST, _WIDEST = 3.0, 12.0  # do meio do asfalto até uma borda (m)
_SHORTEST = 15.0  # um pedaço de linha menor que isto não conta (m)
_SPACING = 5.0  # entre os pontos do CSV, como nos arquivos da TUM (m)


class Photos:
    """As fotos ao longo da pista, em metros a partir de `origin` (latitude e longitude)."""

    def __init__(self, name: str, circuit: Circuit, origin: tuple[float, float]):
        self.name, self.circuit, self.origin = name, circuit, origin
        self.north, self.east = metres_per_degree(origin[0])
        self.tiles: dict[tuple[int, int], np.ndarray] = {}

    def to_metres(self, lat, lon):
        return (np.asarray(lon) - self.origin[1]) * self.east + 1j * (np.asarray(lat) - self.origin[0]) * self.north

    def _tile(self, key: tuple[int, int]) -> np.ndarray:
        west, south = key[0] * _TILE, key[1] * _TILE
        box = (
            self.origin[0] + south / self.north, self.origin[1] + west / self.east,
            self.origin[0] + (south + _TILE) / self.north, self.origin[1] + (west + _TILE) / self.east,
        )
        url, params = self.circuit.photo(box, round(_TILE / self.circuit.pixel))
        # O endereço entra no nome: a foto guardada de um ano não passa por uma de outro.
        file = f"{self.name}_photos/{hashlib.sha256(repr((url, params)).encode()).hexdigest()[:16]}"
        content = download(file, url, params=params)
        try:
            return np.asarray(Image.open(io.BytesIO(content)).convert("RGB"))[::-1]  # a primeira linha é a do sul
        except OSError:
            (CACHE_DIR / "maps" / file).unlink()  # veio um aviso de erro ou meia foto: a próxima vez pede de novo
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
            x = ((points.real[here] - key[0] * _TILE) / self.circuit.pixel).astype(int)
            y = ((points.imag[here] - key[1] * _TILE) / self.circuit.pixel).astype(int)
            colors[here] = tile[np.minimum(y, len(tile) - 1), np.minimum(x, len(tile) - 1)]
        return colors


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
    asphalt = np.stack([np.median(row[mask], axis=0) for row, mask in zip(tone, inner)])[:, None, :]
    road_light = np.array([np.median(row[mask]) for row, mask in zip(light, inner)])[:, None]
    not_road = (np.abs(tone - asphalt).max(axis=2) > 0.04) | (light > 1.35 * road_light + 10.0)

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


def put_reading(edge: np.ndarray, seen: np.ndarray, base: np.ndarray, right: np.ndarray, points: np.ndarray) -> None:
    """Põe em `edge` a borda que passa por `points` (em metros, na ordem da volta)."""
    nearest = np.abs(base[:, None] - points).argmin(axis=0)
    aside = ((points - base[nearest]) * np.conj(right[nearest])).real
    nearest = np.unwrap(nearest, period=len(base)).round().astype(int)
    if (np.diff(nearest) <= 0).any() or np.abs(aside).max() > _REACH:
        raise ValueError("os pontos de uma borda lida a olho estão fora da pista ou fora da ordem da volta")
    where = np.arange(nearest[0], nearest[-1] + 1)
    edge[where % len(base)] = np.interp(where, nearest, aside)
    seen[where % len(base)] = True


def lay_over(line: np.ndarray, track: Track) -> np.ndarray:
    """Gira e desloca a volta `line` até ela cair sobre `track`, sem mudar a forma dela."""
    closed = np.append(line, line[0])
    travelled = np.concatenate(([0.0], np.cumsum(np.abs(np.diff(closed)))))
    lap = SimpleNamespace(position_time=travelled / travelled[-1], position=np.column_stack([closed.real, closed.imag]), lap_time=1.0)
    return fit_to_track(track, lap)[0][:-1]


def measure(name: str, circuit: Circuit, osm: dict) -> np.ndarray:
    """O mapa da pista, a partir da chegada: uma linha por ponto, [x, y, largura à direita, largura à esquerda]."""
    lat, lon = circuit_nodes(osm, circuit.skip)
    photos = Photos(name, circuit, (float(lat.mean()), float(lon.mean())))
    base, right = unroll(photos.to_metres(lat, lon))
    offsets = np.arange(-round(_REACH / _ACROSS), round(_REACH / _ACROSS) + 1) * _ACROSS
    found = find_edges(photos.at(base[:, None] + offsets * right[:, None]), offsets)
    left_seen, right_seen = (round(100 * seen.mean()) for _, seen in found)
    print(f"  linha branca visível em {left_seen}% da volta à esquerda e {right_seen}% à direita")
    for reading in READINGS.get(name, []):
        put_reading(*found[reading["side"] == "right"], base, right, photos.to_metres(*np.transpose(reading["points"])))
    first, last = (gaussian_filter1d(bridge(edge, seen), 4.0 / _ALONG, mode="wrap") for edge, seen in found)

    center, half = base + right * (first + last) / 2.0, (last - first) / 2.0
    travelled = np.concatenate(([0.0], np.cumsum(np.abs(np.diff(np.append(center, center[0]))))))
    length = travelled[-1]
    finish = travelled[np.abs(center - photos.to_metres(*circuit.line)).argmin()] - circuit.finish_before
    at = finish + np.linspace(0.0, length, round(length / _SPACING), endpoint=False)
    center, half = (np.interp(at, travelled[:-1], values, period=length) for values in (center, half))
    return np.column_stack([center.real, center.imag, half, half])


def main() -> None:
    for name in sys.argv[1:] or CIRCUITS:
        circuit = CIRCUITS[name]
        points = measure(name, circuit, download_circuit(name, circuit.relation, circuit.ways))
        if circuit.tum:
            original = download(f"{name}.csv", f"{_TUM}/{circuit.tum}.csv").decode("utf-8")
            center = lay_over(points[:, 0] + 1j * points[:, 1], build_track(*load_track_csv(io.StringIO(original))))
            points[:, :2] = np.column_stack([center.real, center.imag])
        path = ROOT / "data" / "tracks" / f"{name}.csv"
        lines = [
            f"# (c) OpenStreetMap contributors, ODbL 1.0; bordas: {circuit.credit}", "# x_m,y_m,w_tr_right_m,w_tr_left_m",
            *("{:.3f},{:.3f},{:.3f},{:.3f}".format(*point) for point in points),
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        width = 2.0 * points[:, 2]
        print(path)
        print(f"  {build_track(*points.T).length:.0f} m de comprimento, de {width.min():.1f} a {width.max():.1f} m de largura")


if __name__ == "__main__":
    main()
