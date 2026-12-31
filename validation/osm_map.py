"""Lê circuitos do OpenStreetMap, para os mapas de `validation/photo_map.py`."""
from __future__ import annotations

import json

import httpx
import numpy as np

from validation.openf1 import CACHE_DIR

_OVERPASS = "https://overpass-api.de/api/interpreter"


def download(file: str, url: str, **request) -> bytes:
    """O conteúdo de `url`, guardado fora do Git na primeira vez."""
    path = CACHE_DIR / "maps" / file
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        method = "POST" if "data" in request else "GET"
        response = httpx.request(method, url, timeout=60.0, headers={"User-Agent": "track-map-update/1.0"}, **request)
        response.raise_for_status()
        path.write_bytes(response.content)
    return path.read_bytes()


def download_circuit(name: str, relation: int = 0, ways: tuple[int, ...] = ()) -> dict:
    """O circuito no OpenStreetMap: uma relação ou, onde ela não existe, os trechos `ways`."""
    pieces = f"rel({relation});out body;way(r)" if relation else f"way(id:{','.join(map(str, ways))})"
    query = f"[out:json][timeout:50];{pieces};out body;node(w);out skel qt;"
    osm = json.loads(download(f"{name}_osm.json", _OVERPASS, data={"data": query}))
    if not osm["elements"]:
        (CACHE_DIR / "maps" / f"{name}_osm.json").unlink()  # a próxima vez pede de novo
        raise ValueError(f"o OpenStreetMap não devolveu o circuito: {osm.get('remark', 'resposta vazia')}")
    return osm


def circuit_nodes(osm: dict, skip: tuple[int, ...] = ()) -> tuple[np.ndarray, np.ndarray]:
    """Latitude e longitude dos pontos da volta, no sentido da corrida, sem os boxes nem os trechos em `skip`."""
    elements = {(element["type"], element["id"]): element for element in osm["elements"]}
    everything = [dict(type="way", ref=element["id"], role="") for element in osm["elements"] if element["type"] == "way"]
    members = next((element["members"] for element in osm["elements"] if element["type"] == "relation"), everything)
    members = [m["ref"] for m in members if m["type"] == "way" and not m["role"] and m["ref"] not in skip]
    # Cada trecho está no sentido da corrida, mas a lista deles pode estar em qualquer ordem.
    ways = [elements["way", member]["nodes"] for member in members]
    after = {way[0]: way for way in ways}
    lap = ways[:1]
    closed = lambda: lap[-1][-1] == lap[0][0]
    while not closed() and lap[-1][-1] in after and len(lap) < len(ways):
        lap.append(after[lap[-1][-1]])
    if not closed() or len(lap) < len(ways):
        raise ValueError("os trechos do circuito não fecham uma volta")
    nodes = [elements["node", node] for way in lap for node in way[:-1]]
    return tuple(np.array([(node["lat"], node["lon"]) for node in nodes]).T)


def metres_per_degree(lat: float) -> tuple[float, float]:
    """Para o norte e para o leste, no elipsoide WGS84."""
    phi = np.radians(lat)
    return (111132.954 - 559.822 * np.cos(2 * phi) + 1.175 * np.cos(4 * phi),
            111412.84 * np.cos(phi) - 93.5 * np.cos(3 * phi) + 0.118 * np.cos(5 * phi))
