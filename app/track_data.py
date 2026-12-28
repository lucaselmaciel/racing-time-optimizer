"""O que se sabe de cada pista além do mapa, pelo nome dela."""
import json
from pathlib import Path

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
OFFICIAL_SECTORS_FILE = _DATA_DIR / "official_sectors.json"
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


def pole_lap(name: str) -> dict | None:
    """Volta real da pole, se foi baixada nesta máquina com `python -m validation.poles`."""
    file = POLE_LAPS_DIR / f"{name.lower().replace(' ', '_')}.json"
    return _load(file) if file.exists() else None
