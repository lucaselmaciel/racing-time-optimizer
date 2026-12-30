"""Refaz os trechos de uma pista que mudaram de traçado depois do mapa da TUM e gera o CSV dela.

O traçado novo vem do OpenStreetMap, que não traz a largura: nesses trechos ela é estimada pela das
pontas. Fora deles, as linhas do arquivo são as da TUM. O OpenStreetMap muda com o tempo: o CSV do
repositório é de 30/12/2026.

Uso: python -m validation.osm_map
"""
from __future__ import annotations

import io
import json
from types import SimpleNamespace

import httpx
import numpy as np
from scipy.interpolate import splev, splprep

from engine import Track, build_track, load_track_csv
from validation.alignment import fit_to_track
from validation.openf1 import CACHE_DIR, ROOT

# CSV da pista → arquivo na TUM e o circuito atual no OpenStreetMap (uma relação com os trechos em ordem).
# Melbourne e Yas Marina também mudaram, mas ali a linha do OpenStreetMap não serviu (docs/telemetria).
MAPS = {"catalunya": ("Catalunya", 284540)}

_TUM = "https://raw.githubusercontent.com/TUMFTM/racetrack-database/e59595d1f3573b30d1ded6a08984935b957688e0/tracks"
_OVERPASS = "https://overpass-api.de/api/interpreter"
_CHANGED = 8.0  # a pista mudou onde as duas linhas centrais se afastam mais que isto (m)
# O trecho novo vai até as duas voltarem a andar juntas: perto (m) e no mesmo sentido (graus). Só perto não
# basta: onde elas se cruzam, a emenda viraria uma quina.
_JOIN = 3.0
_JOIN_TURN = 5.0
_EASE = 60.0  # em quantos metros essa distância some depois da emenda
_SPACING = 5.0  # entre os pontos novos, como nos arquivos da TUM (m)
_NODE_ERROR = 0.3  # quanto a linha suave pode se afastar dos pontos do OpenStreetMap, em média (m)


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


def download_circuit(name: str, relation: int) -> dict:
    """O circuito no OpenStreetMap: uma relação com os trechos dele."""
    query = f"[out:json][timeout:50];rel({relation});out body;way(r);out body;node(w);out skel qt;"
    return json.loads(download(f"{name}_osm.json", _OVERPASS, data={"data": query}))


def circuit_nodes(osm: dict, skip: tuple[int, ...] = ()) -> tuple[np.ndarray, np.ndarray]:
    """Latitude e longitude dos pontos da volta, no sentido da corrida, sem os boxes nem os trechos em `skip`."""
    elements = {(element["type"], element["id"]): element for element in osm["elements"]}
    relation = next(element for element in osm["elements"] if element["type"] == "relation")
    members = [m["ref"] for m in relation["members"] if m["type"] == "way" and not m["role"] and m["ref"] not in skip]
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


def circuit_line(osm: dict) -> np.ndarray:
    """A volta do circuito em metros, como números complexos (x + iy)."""
    lat, lon = circuit_nodes(osm)
    north, east = metres_per_degree(lat.mean())
    return (lon - lon.mean()) * east + 1j * (lat - lat.mean()) * north


def fit_line(track: Track, line: np.ndarray) -> np.ndarray:
    """Gira e desloca a volta até ela cair sobre a pista e a devolve suave, com um ponto por metro."""
    closed = np.append(line, line[0])
    knots, _ = splprep([closed.real, closed.imag], s=len(line) * _NODE_ERROR**2, per=True)
    dense = np.array(splev(np.linspace(0.0, 1.0, 40_000), knots))
    travelled = np.concatenate(([0.0], np.cumsum(np.hypot(*np.diff(dense)))))
    at = np.linspace(0.0, travelled[-1], round(travelled[-1]))
    position = np.column_stack([np.interp(at, travelled, values) for values in dense])
    lap = SimpleNamespace(position_time=at / at[-1], position=position, lap_time=1.0)
    return fit_to_track(track, lap)[0][:-1]


def _heading(line: np.ndarray, reach: int) -> np.ndarray:
    ahead = np.roll(line, -reach) - np.roll(line, reach)
    return ahead / np.abs(ahead)


def replace_changed(points: np.ndarray, line: np.ndarray) -> tuple[np.ndarray, list[tuple[int, int]]]:
    """Troca por `line` os trechos em que a pista mudou.

    `points` tem uma linha por ponto, [x, y, largura à direita, largura à esquerda]. Devolve os pontos
    novos e, de cada trecho, os índices em `points` do último ponto mantido e do primeiro depois dele.
    """
    center = points[:, 0] + 1j * points[:, 1]
    line = np.roll(line, -np.abs(line - center[0]).argmin())  # as duas começam no mesmo lugar
    away = np.abs(center[:, None] - line[None, :])
    nearest, gap = away.argmin(axis=1), away.min(axis=1)
    turn = np.abs(np.angle(_heading(center, 1) * np.conj(_heading(line, round(_SPACING))[nearest]), deg=True))
    together = (gap <= _JOIN) & (turn <= _JOIN_TURN)
    pieces, stretches, kept = [], [], 0
    for index in np.flatnonzero(gap > _CHANGED):
        if index < kept:
            continue  # já está no trecho anterior
        first = index - np.argmax(together[index::-1])
        last = index + np.argmax(together[index:])
        if not (together[first] and together[last]) or nearest[first] >= nearest[last]:
            raise ValueError("o trecho que mudou passa pelo início do mapa")
        part = line[nearest[first]:nearest[last] + 1]
        along = np.arange(len(part)) / (len(part) - 1)
        ease = 0.5 + 0.5 * np.cos(np.pi * np.minimum(np.arange(len(part)) / _EASE, 1.0))
        part = part + (center[first] - part[0]) * ease + (center[last] - part[-1]) * ease[::-1]
        inside = np.linspace(0.0, 1.0, round(len(part) / _SPACING) + 1)[1:-1]
        widths = points[first, 2:] + inside[:, None] * (points[last, 2:] - points[first, 2:])
        pieces += [points[kept:first + 1], np.column_stack([
            np.interp(inside, along, part.real), np.interp(inside, along, part.imag), widths,
        ])]
        stretches.append((int(first), int(last)))
        kept = last
    return np.concatenate([*pieces, points[kept:]]), stretches


def main() -> None:
    for name in MAPS:
        tum, relation = MAPS[name]
        original = download(f"{name}.csv", f"{_TUM}/{tum}.csv").decode("utf-8")
        osm = download_circuit(name, relation)
        columns = load_track_csv(io.StringIO(original))
        track, points = build_track(*columns), np.column_stack(columns)
        updated, stretches = replace_changed(points, fit_line(track, circuit_line(osm)))
        # As linhas da TUM vão como estão no arquivo dela; só as novas são escritas aqui.
        header, *rows = original.replace("\r", "").strip().split("\n")
        known = {tuple(point): row for point, row in zip(points, rows)}
        lines = [known.get(tuple(point)) or "{:.6f},{:.6f},{:.3f},{:.3f}".format(*point) for point in updated]
        path = ROOT / "data" / "tracks" / f"{name}.csv"
        path.write_text("\n".join([header, *lines]) + "\n", encoding="utf-8", newline="\n")
        print(path)
        for first, last in stretches:
            before, after = points[first], points[last]
            print(f"  pontos {first} a {last}: largura de {before[2:].sum():.1f} m numa ponta e {after[2:].sum():.1f} m na outra")
        print(f"  comprimento: {track.length:.0f} m antes, {build_track(*updated.T).length:.0f} m agora")


if __name__ == "__main__":
    main()
