import httpx
import numpy as np
import pytest

from validation import openf1, osm_map
from validation.osm_map import circuit_nodes, metres_per_degree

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


def test_the_circuit_is_read_without_the_pits():
    lat, lon = circuit_nodes(osm_circuit())
    assert lat.tolist() == [41.0, 41.0, 41.01, 41.02] and lon.tolist() == [2.0, 2.01, 2.01, 2.005]


def test_a_degree_in_metres():
    # Na latitude 41°, um centésimo de grau são 1.111 m para o norte e 841 m para o leste.
    assert metres_per_degree(41.0) == pytest.approx((111_050.0, 84_140.0), abs=60.0)


def test_the_pieces_of_the_circuit_can_come_in_any_order():
    assert np.array_equal(circuit_nodes(osm_circuit(order=(0, 2, 1))), circuit_nodes(osm_circuit()))


def test_a_circuit_without_a_relation_is_made_of_its_pieces():
    circuit = osm_circuit()
    circuit["elements"] = [element for element in circuit["elements"] if element["type"] != "relation" and element["id"] != 9]
    assert np.array_equal(circuit_nodes(circuit), circuit_nodes(osm_circuit()))


def test_an_empty_answer_is_not_kept(monkeypatch, tmp_path):
    asked = []
    answers = [dict(elements=[], remark="Query timed out"), osm_circuit(), osm_circuit()]

    def answer(method, url, data, **_):
        asked.append(data["data"])
        return httpx.Response(200, json=answers[len(asked) - 1], request=httpx.Request(method, url))

    monkeypatch.setattr(osm_map, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(osm_map.httpx, "request", answer)
    with pytest.raises(ValueError, match="Query timed out"):
        osm_map.download_circuit("somewhere", relation=7)
    assert osm_map.download_circuit("somewhere", relation=7) == osm_map.download_circuit("somewhere", relation=7) == osm_circuit()
    osm_map.download_circuit("elsewhere", ways=(4, 5))
    assert len(asked) == 3 and "rel(7);" in asked[0] and "way(id:4,5);" in asked[2]


def test_a_circuit_that_does_not_close_is_refused():
    with pytest.raises(ValueError, match="não fecham"):
        circuit_nodes(osm_circuit(order=(0, 1)))
    # Um trecho que sobra é de outra versão do circuito: quem chama precisa dizer qual não usar.
    circuit = osm_circuit(order=(0, 1, 2, 8))
    circuit["elements"].append(dict(type="way", id=8, nodes=[1, 3]))
    with pytest.raises(ValueError, match="não fecham"):
        circuit_nodes(circuit)
    lat, _ = circuit_nodes(circuit, skip=(8,))
    assert len(lat) == 4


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
