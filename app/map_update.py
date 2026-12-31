"""Troca, no banco, o mapa de uma pista que mudou no projeto e leva junto os traçados salvos nela."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

import numpy as np
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app import models, services
from engine import Track, build_track

BACKUP_DIR = Path(__file__).resolve().parent.parent / "data" / "backups"

# Pista → impressão digital de cada mapa antigo dela (`map_fingerprint`). Só eles são trocados: um mapa que
# a pessoa mudou por conta própria fica como está.
REPLACED_MAPS = {"Catalunya": ("eca017e3e8328141", "a66206b29314fd37")}

# Até esta distância (m) entre as duas linhas centrais, a pista é a mesma, e a diferença é do mapa antigo.
_SAME_ROAD = 4.0
# Com menos pontos que isto a API recusa o traçado, e a pista inteira deixaria de abrir.
_FEWEST_POINTS = 3


def map_fingerprint(points: list) -> str:
    values = np.asarray(points, dtype=float).round(3) + 0.0  # sem zeros negativos
    return hashlib.sha256(values.astype("<f8").tobytes()).hexdigest()[:16]


def is_outdated(row: models.Track) -> bool:
    return row.name in REPLACED_MAPS and map_fingerprint(row.points) in REPLACED_MAPS[row.name]


def move_points(old: Track, new: Track, control_points: list[dict]) -> list[dict]:
    """Os pontos de controle no mapa novo, no mesmo lugar do asfalto, ou na borda se ele ficou fora da pista.

    Os dos trechos que mudaram saem. Se sobrarem poucos, eles voltam para o meio da pista nova, no lugar
    mais próximo de onde estavam.
    """
    stations = np.arange(0.0, new.length, 0.25)
    center = np.column_stack(new.position_at(stations))
    aside = np.column_stack(new.position_at(stations, 1.0)) - center  # um metro para a direita
    moved, removed = [], []
    for point in control_points:
        away = np.hypot(*(center - old.position_at(point["s"])).T)
        middle = {"s": float(stations[away.argmin()]), "alpha": 0.0}
        if away.min() > _SAME_ROAD:
            removed.append(middle)
            continue
        if point["alpha"] == 0.0:  # quem estava bem no meio, como o traçado que vem com a pista, segue no meio
            moved.append(middle)
            continue
        place = np.array(old.position_at(point["s"], point["alpha"]))
        nearest = np.hypot(*(center - place).T).argmin()
        right, left = new.widths_at(stations[nearest])
        moved.append({"s": float(stations[nearest]), "alpha": float(np.clip((place - center[nearest]) @ aside[nearest], -left, right))})
    if len(moved) < _FEWEST_POINTS:
        moved += removed
    return sorted(moved, key=lambda point: point["s"])  # o mapa novo pode começar em outro lugar


def replace_map(db: Session, row: models.Track, points: list) -> Path:
    """Põe `points` no lugar do mapa de `row` e converte os traçados. Antes, grava uma cópia de tudo o que
    vai mudar e devolve onde ela ficou."""
    lines = db.query(models.Trajectory).filter(models.Trajectory.track_id == row.id).order_by(models.Trajectory.id).all()
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup = BACKUP_DIR / f"{row.name.lower().replace(' ', '_')}-{datetime.now():%Y%m%d-%H%M%S}.json"
    saved = [dict(id=line.id, name=line.name, control_points=line.control_points) for line in lines]
    backup.write_text(json.dumps(dict(track=row.name, points=row.points, trajectories=saved), ensure_ascii=False), encoding="utf-8")

    old, new = (build_track(*np.asarray(values, dtype=float).T) for values in (row.points, points))
    for line in lines:
        line.control_points = move_points(old, new, line.control_points)
        flag_modified(line, "updated_at")  # fica a data de antes: a página abre o último traçado usado
    row.points = points
    services.invalidate_track(row.id)
    return backup
