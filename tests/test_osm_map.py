import httpx
import numpy as np
import pytest

from engine import build_track, load_track_csv
from validation import openf1
from validation.osm_map import circuit_line, circuit_nodes, replace_changed

# Um círculo com um ponto a cada 5 m, que anda no sentido anti-horário a partir de (200, 0).
RADIUS = 200.0
COUNT = round(2 * np.pi * RADIUS / 5.0)


def circle(count, bulge=0.0, width=0.6):
    """O círculo, com um alargamento de `bulge` metros em volta do lado oposto ao começo."""
    angle = np.linspace(0.0, 2 * np.pi, count, endpoint=False)
    reach = np.clip(np.abs(angle - np.pi) / width, 0.0, 1.0)
    return (RADIUS + bulge * 0.5 * (1.0 + np.cos(np.pi * reach))) * np.exp(1j * angle)


def map_points():
    line = circle(COUNT)
    # A pista é mais larga antes do trecho que muda do que depois dele.
    return np.column_stack([line.real, line.imag, np.linspace(7.0, 5.0, COUNT), np.full(COUNT, 6.0)])


def test_only_the_changed_stretch_is_replaced():
    points = map_points()
    line = np.roll(circle(1300, bulge=30.0), 650)  # começa no meio do trecho que mudou
    updated, stretches = replace_changed(points, line)
    ((first, last),) = stretches
    assert np.array_equal(updated[: first + 1], points[: first + 1])
    assert np.array_equal(updated[last - len(points):], points[last:])
    new = updated[first + 1: last - len(points)]
    radius = np.hypot(new[:, 0], new[:, 1])
    assert radius.max() == pytest.approx(RADIUS + 30.0, abs=0.5)
    # A largura passa aos poucos da de uma ponta para a da outra.
    assert points[last, 2] < new[-1, 2] < new[0, 2] < points[first, 2] and np.all(np.diff(new[:, 2]) < 0.0)
    spacing = np.hypot(*np.diff(updated[:, :2], axis=0).T)
    assert 4.0 < spacing.min() and spacing.max() < 6.0


def test_the_joins_have_no_corner():
    # A pista nova sai da antiga em ângulo: quando as duas estão a 3 m, a direção já é outra.
    line = circle(1300, bulge=60.0, width=0.5)
    steps = lambda x, y: np.abs(np.diff(build_track(x, y, np.full(len(x), 6.0), np.full(len(x), 6.0)).kappa)).max()
    updated, _ = replace_changed(map_points(), line)
    assert steps(updated[:, 0], updated[:, 1]) < 1.5 * steps(line[::4].real, line[::4].imag)


def test_an_unchanged_track_stays_as_it_is():
    points = map_points()
    updated, stretches = replace_changed(points, circle(1300, bulge=5.0))
    assert np.array_equal(updated, points) and stretches == []


def osm_circuit(order=(0, 1, 2)):
    corners = [(41.0, 2.0), (41.0, 2.01), (41.01, 2.01), (41.02, 2.005)]
    ways = [[0, 1], [1, 2, 3], [3, 0]]
    return dict(elements=[
        dict(type="relation", id=1, members=[
            dict(type="node", ref=0, role="start"), *(dict(type="way", ref=way, role="") for way in order),
            dict(type="way", ref=9, role="pit_lane"),
        ]),
        *(dict(type="way", id=way, nodes=nodes) for way, nodes in enumerate(ways)),
        dict(type="way", id=9, nodes=[0, 2]),
        *(dict(type="node", id=node, lat=lat, lon=lon) for node, (lat, lon) in enumerate(corners)),
    ])


def test_the_circuit_is_read_in_metres_without_the_pits():
    line = circuit_line(osm_circuit())
    assert len(line) == 4
    sides = np.abs(np.diff(np.append(line, line[0])))
    # Na latitude 41°, um centésimo de grau são 841 m para o leste e 1.111 m para o norte.
    assert sides[0] == pytest.approx(841.0, abs=2.0) and sides[1] == pytest.approx(1110.5, abs=2.0)


def test_the_pieces_of_the_circuit_can_come_in_any_order():
    assert np.array_equal(circuit_line(osm_circuit(order=(0, 2, 1))), circuit_line(osm_circuit()))


def test_a_circuit_that_does_not_close_is_refused():
    with pytest.raises(ValueError, match="não fecham"):
        circuit_line(osm_circuit(order=(0, 1)))
    # Um trecho que sobra é de outra versão do circuito: quem chama precisa dizer qual não usar.
    circuit = osm_circuit(order=(0, 1, 2, 8))
    circuit["elements"].append(dict(type="way", id=8, nodes=[1, 3]))
    with pytest.raises(ValueError, match="não fecham"):
        circuit_line(circuit)
    lat, _ = circuit_nodes(circuit, skip=(8,))
    assert len(lat) == 4


def test_barcelona_has_the_layout_of_today():
    track = build_track(*load_track_csv("data/tracks/catalunya.csv"))
    assert track.length == pytest.approx(4657.0, rel=0.005)  # o comprimento oficial
    # Onde havia a chicane, a curva mais fechada tinha 10 m de raio.
    last_corners = (track.s > 3950.0) & (track.s < 4350.0)
    assert 1.0 / np.abs(track.kappa[last_corners]).max() > 50.0


def test_only_the_missing_pole_times_are_downloaded(monkeypatch, tmp_path):
    asked = []
    lap = lambda seconds: openf1.PoleTime(seconds, [1.0, 2.0, 3.0], "SOFT", 0)
    monkeypatch.setattr(openf1, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(openf1, "_get", lambda client, path: [
        dict(circuit_short_name=openf1.CIRCUITS[name], session_key=name) for name in ("spa", "monza", "catalunya")])
    monkeypatch.setattr(openf1, "_download_time", lambda client, key: asked.append(key) or lap(70.0 + len(asked)))
    assert set(openf1.pole_times(2024, ["spa", "monza"])) == {"spa", "monza"}
    times = openf1.pole_times(2024, ["spa", "catalunya"])
    assert asked == ["spa", "monza", "catalunya"]
    assert {name: time.lap_time for name, time in times.items()} == {"spa": 71.0, "catalunya": 73.0}
    openf1.pole_times(2024, ["spa", "monza", "catalunya"])
    assert len(asked) == 3


@pytest.mark.parametrize("status, cancelled", [(404, True), (500, False)])
def test_a_cancelled_qualifying_has_no_pole_time(monkeypatch, tmp_path, status, cancelled):
    asked = []

    def refuse(client, key):
        asked.append(key)
        request = httpx.Request("GET", "https://api.openf1.org")
        raise httpx.HTTPStatusError("sem dados", request=request, response=httpx.Response(status, request=request))

    monkeypatch.setattr(openf1, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(openf1, "_get", lambda client, path: [dict(circuit_short_name="Imola", session_key=1)])
    monkeypatch.setattr(openf1, "_download_time", refuse)
    if not cancelled:
        with pytest.raises(httpx.HTTPStatusError):
            openf1.pole_times(2023, ["imola"])
        return
    assert openf1.pole_times(2023, ["imola"]) == {} == openf1.pole_times(2023, ["imola"])
    assert len(asked) == 1  # a segunda vez já sabe
