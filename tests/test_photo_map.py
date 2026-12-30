import io
from pathlib import Path

import httpx
import numpy as np
import pytest
from PIL import Image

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


SERVICE = photo_map._map_service("https://photos.example/wms", "layer")


def picture(pixels):
    """`pixels` do norte para o sul, numa imagem PNG."""
    file = io.BytesIO()
    Image.fromarray(pixels).save(file, "PNG")
    return file.getvalue()


def test_a_photo_is_asked_for_once_and_an_error_message_is_not_kept(monkeypatch, tmp_path):
    asked = []
    pixels = np.arange(2 * 2 * 3, dtype=np.uint8).reshape(2, 2, 3)
    answers = [b"<ServiceException>", picture(pixels)[:40], picture(pixels), picture(pixels)]

    def answer(method, url, params, **_):
        asked.append(params)
        return httpx.Response(200, content=answers[len(asked) - 1], request=httpx.Request(method, url))

    monkeypatch.setattr(osm_map, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(photo_map, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(osm_map.httpx, "request", answer)
    photos = photo_map.Photos("somewhere", photo_map.Circuit(photo=SERVICE, pixel=0.2, credit=""), (44.0, 11.0))
    for _ in range(2):  # um aviso no lugar da foto e uma foto pela metade
        with pytest.raises(OSError):
            photos._tile((1, 2))
    # A primeira linha da imagem é a do norte; a da foto, a do sul.
    assert np.array_equal(photos._tile((1, 2)), pixels[::-1]) and np.array_equal(photos._tile((1, 2)), pixels[::-1])
    assert len(asked) == 3
    # Outra foto da mesma pista não usa a que está guardada.
    newer = photo_map.Circuit(photo=photo_map._map_service("https://photos.example/wms", "newer"), pixel=0.2, credit="")
    photo_map.Photos("somewhere", newer, (44.0, 11.0))._tile((1, 2))
    assert len(asked) == 4 and asked[-1]["layers"] == "newer"
    # Sul, oeste, norte e leste, nesta ordem: 400 m ao norte e 200 m a leste da origem.
    south, west, north, east = map(float, asked[0]["bbox"].split(","))
    assert [(south - 44.0) * photos.north, (west - 11.0) * photos.east] == pytest.approx([400.0, 200.0], abs=0.01)
    assert [(north - 44.0) * photos.north, (east - 11.0) * photos.east] == pytest.approx([600.0, 400.0], abs=0.01)


def test_the_american_photos_are_asked_for_by_longitude_first():
    url, params = photo_map._planetary_computer("item")((25.95, -80.24, 25.96, -80.23), 1000)
    assert url.endswith("/bbox/-80.240000000,25.950000000,-80.230000000,25.960000000/1000x1000.png") and params["item"] == "item"


def test_the_map_comes_out_of_the_photos_from_the_finish_line(monkeypatch):
    """Uma pista redonda, pintada numa foto de mentira; o mapa que serve de guia passa 3 m fora do meio dela."""
    origin, radius = (44.0, 11.0), 250.0
    north, east = metres_per_degree(origin[0])
    angle = np.linspace(0.0, 2 * np.pi, 60, endpoint=False)
    guide = (radius + 3.0) * np.exp(1j * angle)
    nodes = [dict(type="node", id=k, lat=origin[0] + p.imag / north, lon=origin[1] + p.real / east) for k, p in enumerate(guide)]
    osm = dict(elements=[
        dict(type="relation", id=1, members=[dict(type="way", ref=100, role="")]),
        dict(type="way", id=100, nodes=[*range(60), 0]), *nodes,
    ])

    def tile(self, key):
        size = round(photo_map._TILE / self.circuit.pixel)
        at = (np.arange(size) + 0.5) * self.circuit.pixel
        away = np.hypot(key[0] * photo_map._TILE + at[None, :], key[1] * photo_map._TILE + at[:, None]) - radius
        colors = np.empty((size, size, 3), np.uint8)
        colors[:] = GRASS
        colors[np.abs(away) < 5.0] = ROAD
        colors[np.abs(np.abs(away) - 5.0) < 0.16] = PAINT
        return colors

    monkeypatch.setattr(photo_map.Photos, "_tile", tile)
    start_line = (origin[0], origin[1] + radius / east)  # a leste, em (250, 0)
    circuit = photo_map.Circuit(photo=SERVICE, pixel=0.2, credit="", line=start_line, finish_before=100.0)
    monkeypatch.setattr(photo_map, "READINGS", {})
    points = photo_map.measure("round", circuit, osm)
    assert np.hypot(points[:, 0], points[:, 1]) == pytest.approx(np.full(len(points), radius), abs=0.3)
    assert points[:, 2:] == pytest.approx(np.full((len(points), 2), 5.0), abs=0.2)
    # A volta vai no sentido anti-horário, e a chegada fica 100 m antes da largada.
    assert np.angle(complex(*points[0, :2])) * radius == pytest.approx(-100.0, abs=1.0)
    assert np.hypot(*np.diff(points[:, :2], axis=0).T) == pytest.approx(np.full(len(points) - 1, 5.0), abs=0.05)

    # Uma leitura a olho da borda da direita, que é a de fora, 2 m além da linha: só ela muda, e só ali.
    outside = [(radius + 7.0) * np.exp(1j * a) for a in np.arange(1.0, 1.5, 0.02)]
    reading = dict(side="right", points=[(origin[0] + p.imag / north, origin[1] + p.real / east) for p in outside])
    monkeypatch.setattr(photo_map, "READINGS", {"round": [reading]})
    read = photo_map.measure("round", circuit, osm)
    middle, width = np.hypot(read[:, 0], read[:, 1]), read[:, 2] + read[:, 3]
    around = np.angle(read[:, 0] + 1j * read[:, 1])
    there, elsewhere = (around > 1.1) & (around < 1.4), (around < 0.9) | (around > 1.6)
    assert width[there] == pytest.approx(np.full(there.sum(), 12.0), abs=0.2) and middle[there] == pytest.approx(np.full(there.sum(), radius + 1.0), abs=0.2)
    assert width[elsewhere] == pytest.approx(np.full(elsewhere.sum(), 10.0), abs=0.2)


def test_an_edge_read_by_eye_replaces_the_one_found():
    # Um quadrado de 100 m de lado; o trecho lido passa pelo começo da volta.
    base, right = photo_map.unroll(np.array([0.0, 100.0, 100.0 + 100.0j, 100.0j]))
    edge, seen = np.full(len(base), 9.0), np.zeros(len(base), bool)
    points = np.array([base[-20] + 5.0 * right[-20], base[20] + 6.0 * right[20]])
    photo_map.put_reading(edge, seen, base, right, points)
    assert np.flatnonzero(seen).tolist() == [*range(21), *range(len(base) - 20, len(base))]
    assert edge[[-20, 0, 20]] == pytest.approx([5.0, 5.5, 6.0], abs=0.02) and (edge[21:-20] == 9.0).all()
    for wrong in (points[::-1], np.array([points[0], 50.0 + 200.0j, points[1]])):  # ao contrário, e com um ponto longe da pista
        with pytest.raises(ValueError, match="ordem da volta"):
            photo_map.put_reading(edge, seen, base, right, wrong)


def test_the_new_map_lies_over_the_old_one():
    columns = load_track_csv("data/tracks/norisring.csv")
    old = build_track(*columns)
    turned = (columns[0] + 1j * columns[1]) * np.exp(0.4j) + 300.0 - 80.0j
    placed = photo_map.lay_over(turned, old)
    assert np.abs(placed - (columns[0] + 1j * columns[1])).max() < 0.3
    assert np.abs(np.diff(placed)) == pytest.approx(np.abs(np.diff(turned)))  # a forma não muda


def test_every_circuit_can_be_generated_and_is_credited():
    credits = Path("data/README.md").read_text(encoding="utf-8")
    for name, circuit in photo_map.CIRCUITS.items():
        header = Path(f"data/tracks/{name}.csv").read_text(encoding="utf-8").splitlines()[0]
        assert circuit.credit in header and "OpenStreetMap contributors" in header
        assert f"`{name}.csv`" in credits, f"diga em data/README.md de onde vem {name}.csv"
        assert bool(circuit.relation) != bool(circuit.ways) and circuit.line != (0.0, 0.0)
    assert set(photo_map.READINGS) <= set(photo_map.CIRCUITS)
    assert {reading["side"] for readings in photo_map.READINGS.values() for reading in readings} <= {"left", "right"}


@pytest.mark.parametrize("name, length", [("catalunya", 4657.0), ("imola", 4909.0), ("miami", 5412.0)])
def test_the_measured_maps_have_the_official_length(name, length):
    track = build_track(*load_track_csv(f"data/tracks/{name}.csv"))
    assert track.length == pytest.approx(length, rel=0.002)
    width = track.w_left + track.w_right
    assert 8.0 < width.min() and width.max() < 17.5


def test_barcelona_has_no_chicane_before_the_last_corner():
    track = build_track(*load_track_csv("data/tracks/catalunya.csv"))
    assert track.length == pytest.approx(4657.0, rel=0.005)  # o comprimento oficial
    # Onde havia a chicane, a curva mais fechada tinha 10 m de raio.
    last_corners = (track.s > 3950.0) & (track.s < 4350.0)
    assert 1.0 / np.abs(track.kappa[last_corners]).max() > 50.0


def test_imola_matches_the_official_circuit():
    track = build_track(*load_track_csv("data/tracks/imola.csv"))
    assert track.length == pytest.approx(4909.0, rel=0.005)
    width = track.w_left + track.w_right
    assert 8.0 < width.min() and width.max() < 17.0  # a parte mais larga é a reta dos boxes
    # Tosa, a curva 7, fica 115 m depois do fim do setor 1 (mapa da FIA de 2025).
    tosa = track.s[(track.s > 1800.0) & (np.abs(track.kappa) > 1.0 / 200.0)][0]
    assert tosa == pytest.approx(1760.0 + 115.0, abs=25.0)
