"""Setores oficiais da F1, nas pistas em que a posição deles é conhecida.

O arquivo é gerado por `python -m validation.sectors`, a partir da volta da pole.
"""
import json
from pathlib import Path

OFFICIAL_SECTORS_FILE = Path(__file__).resolve().parent.parent / "data" / "official_sectors.json"

# Nome da pista → `season`, `starts` (onde começa cada setor, em metros na linha central) e
# `pole` (tempo de cada setor na pole, em segundos). A linha de chegada pode ficar um pouco
# antes do início do mapa: nesse caso o setor 1 começa no fim da volta e passa por ele.
OFFICIAL_SECTORS: dict[str, dict] = json.loads(OFFICIAL_SECTORS_FILE.read_text(encoding="utf-8"))
