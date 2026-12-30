import httpx
import numpy as np
import pytest

from engine import build_track, load_track_csv
from validation import osm_map, photo_map
from validation.osm_map import metres_per_degree

GRASS, ROAD, PAINT, WALL, TREE = (95, 110, 60), (125, 120, 114), (235, 235, 232), (225, 220, 214), (30, 45, 40)
OFFSETS = np.arange(-200, 201) * 0.1
COUNT = 1200  # posições da faixa, a cada meio metro


def strip(left, right):
    """Uma faixa de foto: asfalto entre duas linhas brancas e, de cada lado, 2,5 m de grama, uma via de serviço e um muro."""
    left, right = np.broadcast_to(left, COUNT)[:, None], np.broadcast_to(right, COUNT)[:, None]
    outside = np.maximum(left - OFFSETS, OFFSETS - right)
    colors = np.empty((COUNT, len(OFFSETS), 3), np.uint8)
    colors[:] = GRASS
    colors[(outside < 0.0) | ((outside > 2.5) & (outside < 5.5))] = ROAD
    colors[np.abs(outside) < 0.16] = PAINT
    colors[np.abs(outside - 5.8) < 0.3] = WALL
    return colors


def measured(photo):
    """As bordas como o mapa as usa: ligadas onde a linha não aparece."""
    return [photo_map.bridge(edge, seen) for edge, seen in photo_map.find_edges(photo, OFFSETS)]


def test_the_edges_are_the_white_lines_and_not_the_walls():
    around = np.sin(2 * np.pi * np.arange(COUNT) / COUNT)
    left, right = -5.0 + 1.5 * around, 5.0 + 1.5 * around
    photo = strip(left, right)
    # Por 100 m a pintura está gasta, e o muro chama mais atenção que ela.
    worn = (np.arange(COUNT)[:, None] // 200 == 2) & (photo == PAINT).all(axis=2)
    photo[worn] = (170, 168, 162)
    for found, true in zip(measured(photo), (left, right)):
        assert np.abs(found - true).max() < 0.5


def test_the_road_is_found_when_the_map_is_beside_it():
    # O OpenStreetMap erra alguns metros: aqui, o zero da faixa fica na grama, do lado de fora da linha da esquerda.
    along = np.arange(COUNT)
    aside = 8.0 * np.exp(-(((along - 600) / 150.0) ** 2))
    left, right = -5.0 + aside, 5.0 + aside
    photo = strip(left, right)
    photo[(OFFSETS < left[:, None] - 0.3) | (OFFSETS > right[:, None] + 0.3)] = (55, 66, 35)  # só grama escura em volta
    for found, true in zip(measured(photo), (left, right)):
        assert np.abs(found - true).max() < 0.5


def test_a_line_under_the_trees_is_bridged():
    photo = strip(-5.0, 5.0)
    # Copas e sombras por 45 m, com 11 m de claridade no meio.
    for first, last in ((500, 534), (556, 590)):
        photo[first:last, OFFSETS < -2.5] = TREE
    (left, seen), (right, _) = photo_map.find_edges(photo, OFFSETS)
    assert not seen[510:580].any()  # a claridade é curta demais para valer
    assert seen[:480].all() and seen[610:].all()
    assert np.abs(photo_map.bridge(left, seen) + 5.0).max() < 0.5 and np.abs(right - 5.0).max() < 0.5


def test_the_lap_follows_the_mapped_points_on_long_straights():
    # Um retângulo de 600 m por 100 m, só com os cantos: uma curva suave por eles sairia muito das retas.
    base, right = photo_map.unroll(np.array([0.0, 600.0, 600.0 + 100.0j, 100.0j]))
    straight = (base.real > 30.0) & (base.real < 570.0)
    away = np.minimum(np.abs(base.imag), np.abs(base.imag - 100.0))
    assert away[straight].max() < 0.01 and np.abs(np.diff(base)).max() < 0.51
    first_straight = straight & (base.imag < 50.0)
    assert np.allclose(right[first_straight], -1j)  # indo para o leste, a direita é o sul


def bitmap(pixels, bits=24):
    """`pixels` do norte para o sul, em vermelho, verde e azul."""
    height, width, _ = pixels.shape
    rows = b"".join(row[:, ::-1].tobytes().ljust((3 * width + 3) // 4 * 4, b"\0") for row in pixels[::-1])
    number = lambda value, size: int(value).to_bytes(size, "little")
    header = b"BM" + number(54 + len(rows), 4) + number(0, 4) + number(54, 4) + number(40, 4) + number(width, 4) + number(height, 4)
    return header + number(1, 2) + number(bits, 2) + number(0, 24) + rows


def test_the_photo_is_read_from_south_to_north():
    pixels = np.arange(2 * 3 * 3, dtype=np.uint8).reshape(2, 3, 3)
    assert np.array_equal(photo_map.read_bitmap(bitmap(pixels)), pixels[::-1])
    with pytest.raises(ValueError, match="formato"):
        photo_map.read_bitmap(bitmap(pixels, bits=32))
    with pytest.raises(ValueError, match="formato"):
        photo_map.read_bitmap(b"<ServiceException>")


def test_a_photo_is_asked_for_once_and_an_error_message_is_not_kept(monkeypatch, tmp_path):
    asked = []
    answers = [b"<ServiceException>", bitmap(np.zeros((2, 2, 3), np.uint8))]

    def answer(method, url, params, **_):
        asked.append(params)
        return httpx.Response(200, content=answers[len(asked) - 1], request=httpx.Request(method, url))

    monkeypatch.setattr(osm_map, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(photo_map, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(osm_map.httpx, "request", answer)
    photos = photo_map.Photos("somewhere", (44.0, 11.0))
    with pytest.raises(ValueError, match="formato"):
        photos._tile((1, 2))
    assert photos._tile((1, 2)).shape == photos._tile((1, 2)).shape == (2, 2, 3)
    assert len(asked) == 2
    # Sul, oeste, norte e leste, nesta ordem: 400 m ao norte e 200 m a leste da origem.
    south, west, north, east = map(float, asked[0]["bbox"].split(","))
    assert [(south - 44.0) * photos.north, (west - 11.0) * photos.east] == pytest.approx([400.0, 200.0], abs=0.01)
    assert [(north - 44.0) * photos.north, (east - 11.0) * photos.east] == pytest.approx([600.0, 400.0], abs=0.01)


def test_the_map_comes_out_of_the_photos_from_the_finish_line(monkeypatch):
    """Uma pista redonda, pintada numa foto de mentira; o mapa que serve de guia passa 3 m fora do meio dela."""
    origin, radius = (44.0, 11.0), 250.0
    north, east = metres_per_degree(origin[0])
    angle = np.linspace(0.0, 2 * np.pi, 60, endpoint=False)
    guide = (radius + 3.0) * np.exp(1j * angle)
    nodes = [dict(type="node", id=k, lat=origin[0] + p.imag / north, lon=origin[1] + p.real / east) for k, p in enumerate(guide)]
    circuit = dict(elements=[
        dict(type="relation", id=1, members=[dict(type="way", ref=100, role="")]),
        dict(type="way", id=100, nodes=[*range(60), 0]), *nodes,
    ])

    def tile(self, key):
        size = round(photo_map._TILE / photo_map._PIXEL)
        at = (np.arange(size) + 0.5) * photo_map._PIXEL
        away = np.hypot(key[0] * photo_map._TILE + at[None, :], key[1] * photo_map._TILE + at[:, None]) - radius
        colors = np.empty((size, size, 3), np.uint8)
        colors[:] = GRASS
        colors[np.abs(away) < 5.0] = ROAD
        colors[np.abs(np.abs(away) - 5.0) < 0.16] = PAINT
        return colors

    monkeypatch.setattr(photo_map.Photos, "_tile", tile)
    start_line = (origin[0], origin[1] + radius / east)  # a leste, em (250, 0)
    points = photo_map.measure("round", circuit, (), start_line, 100.0)
    assert np.hypot(points[:, 0], points[:, 1]) == pytest.approx(np.full(len(points), radius), abs=0.3)
    assert points[:, 2:] == pytest.approx(np.full((len(points), 2), 5.0), abs=0.2)
    # A volta vai no sentido anti-horário, e a chegada fica 100 m antes da largada.
    assert np.angle(complex(*points[0, :2])) * radius == pytest.approx(-100.0, abs=1.0)
    assert np.hypot(*np.diff(points[:, :2], axis=0).T) == pytest.approx(np.full(len(points) - 1, 5.0), abs=0.05)


def test_imola_matches_the_official_circuit():
    track = build_track(*load_track_csv("data/tracks/imola.csv"))
    assert track.length == pytest.approx(4909.0, rel=0.005)
    width = track.w_left + track.w_right
    assert 8.0 < width.min() and width.max() < 17.0  # a parte mais larga é a reta dos boxes
    # Tosa, a curva 7, fica 115 m depois do fim do setor 1 (mapa da FIA de 2025).
    tosa = track.s[(track.s > 1800.0) & (np.abs(track.kappa) > 1.0 / 200.0)][0]
    assert tosa == pytest.approx(1760.0 + 115.0, abs=25.0)
