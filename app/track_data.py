"""O que se sabe de cada pista além do mapa, pelo nome dela."""
import json
import math
from pathlib import Path

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
OFFICIAL_SECTORS_FILE = _DATA_DIR / "official_sectors.json"
TRACK_GRIP_FILE = _DATA_DIR / "track_grip.json"
RACE_FILE = _DATA_DIR / "race.json"
POLE_LAPS_DIR = _DATA_DIR / "telemetry" / "poles"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# Setores oficiais da F1, onde a posição deles é conhecida: `season`, `starts` (onde começa cada
# setor, em metros na linha central) e `pole` (tempo de cada setor na pole, em segundos). A linha
# de chegada pode ficar um pouco antes do início do mapa: nesse caso o setor 1 começa no fim da
# volta e passa por ele. O arquivo é gerado por `python -m validation.sectors`.
OFFICIAL_SECTORS: dict[str, dict] = _load(OFFICIAL_SECTORS_FILE)

# Altitude em metros, do modelo de relevo Copernicus (GLO-90), pela API da Open-Meteo.
_ALTITUDES: dict[str, float] = _load(_DATA_DIR / "track_altitudes.json")


def track_altitude(name: str) -> float:
    """Altitude da pista (m); nível do mar quando não é conhecida."""
    return _ALTITUDES.get(name, 0.0)


# Aderência de cada pista em relação à média, medida com a volta da pole. O arquivo é gerado por
# `python -m validation.grip`.
_GRIPS: dict[str, float] = _load(TRACK_GRIP_FILE)


def track_grip(name: str) -> float | None:
    """Quanto o asfalto da pista multiplica o grip dos carros; None quando não foi medido."""
    return _GRIPS.get(name)


# Quanto do grip da pista seca sobra em cada condição. "damp" é a pista de pneu intermediário e
# "wet", a de pneu de chuva. Medido nas voltas de F1 com esses pneus: `python -m validation.rain`.
SURFACE_GRIP = {"dry": 1.0, "damp": 0.74, "wet": 0.59}


# Corridas secas de F1 em cada pista: voltas, tempo perdido na parada (s) e desgaste do pneu em cada
# temporada (s por volta). O arquivo é gerado por `python -m validation.race`.
_RACES: dict[str, dict] = _load(RACE_FILE)
_RACE_DISTANCE = 305_000.0  # a F1 corre o menor número de voltas que passa desta distância (m)


def race_facts(name: str, length: float) -> dict:
    """De onde a estratégia de corrida parte nesta pista, de `length` metros. Sem corridas medidas, o tempo
    da parada e o desgaste são os da média das outras."""
    known = _RACES.get(name)
    if known is not None:
        return dict(known, typical_wear=round(_mean(known["wear"].values()), 3))
    return dict(
        laps=math.ceil(_RACE_DISTANCE / length),
        pit_loss=round(_mean(race["pit_loss"] for race in _RACES.values()), 1),
        wear={},
        typical_wear=round(_mean(wear for race in _RACES.values() for wear in race["wear"].values()), 3),
    )


def _mean(values) -> float:
    values = list(values)
    return sum(values) / len(values)


def pole_lap(name: str) -> dict | None:
    """Volta real da pole, se foi baixada nesta máquina com `python -m validation.poles`."""
    file = POLE_LAPS_DIR / f"{name.lower().replace(' ', '_')}.json"
    return _load(file) if file.exists() else None
