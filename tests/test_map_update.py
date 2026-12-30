import json

import numpy as np
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import map_update, models, schemas, seed, services
from app.db import Base
from engine import build_track, load_track_csv

TODAY = np.column_stack(load_track_csv("data/tracks/norisring.csv"))
# O mapa antigo de mentira: num trecho, a pista passava 20 m ao lado de onde passa hoje.
CHANGED = slice(150, 200)
BEFORE = TODAY.copy()
BEFORE[CHANGED, 0] += 20.0 * np.hanning(50)
OLD, NEW = build_track(*BEFORE.T), build_track(*TODAY.T)
LINE = [dict(s=float(s), alpha=float(a)) for s, a in zip(np.linspace(10.0, OLD.length - 10.0, 40), np.tile([-2.0, 0.0, 3.0, 1.0], 10))]


@pytest.fixture
def database(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'app.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    (tmp_path / "tracks").mkdir()
    (tmp_path / "tracks" / "norisring.csv").write_bytes(open("data/tracks/norisring.csv", "rb").read())
    for name, value in dict(engine=engine, SessionLocal=factory, DATA_DIR=tmp_path / "tracks", migrate=lambda: None).items():
        monkeypatch.setattr(seed, name, value)
    monkeypatch.setattr(map_update, "BACKUP_DIR", tmp_path / "backups")
    monkeypatch.setattr(map_update, "REPLACED_MAPS", {"Norisring": map_update.map_fingerprint(BEFORE.tolist())})
    services._track_cache.clear()
    yield factory
    services._track_cache.clear()
    engine.dispose()


def add_track(factory, points):
    with factory() as db:
        track = models.Track(name="Norisring", points=points)
        track.trajectories = [models.Trajectory(name="minha linha", control_points=LINE)]
        db.add(track)
        db.commit()


def stored(factory):
    with factory() as db:
        track = db.scalar(select(models.Track))
        return track.points, {line.name: line.control_points for line in track.trajectories}


def test_points_stay_on_the_same_asphalt():
    moved = map_update.move_points(OLD, NEW, LINE)
    places = np.array([OLD.position_at(p["s"], p["alpha"]) for p in LINE])
    after = np.array([NEW.position_at(p["s"], p["alpha"]) for p in moved])
    away = np.hypot(*(after[:, None] - places[None, :]).transpose(2, 0, 1))
    assert away.min(axis=1).max() < 0.25
    # Só saem os do trecho que mudou, e os outros seguem na ordem.
    removed = set(range(len(LINE))) - set(away.argmin(axis=1).tolist())
    first, last = (np.interp(k, np.arange(len(BEFORE)), np.linspace(0.0, OLD.length, len(BEFORE))) for k in (150, 200))
    assert removed and all(first - 30.0 < LINE[i]["s"] < last + 30.0 for i in removed)
    assert [p["s"] for p in moved] == sorted(p["s"] for p in moved)


def test_a_line_made_of_old_asphalt_still_opens():
    changed = [OLD.length * k / len(BEFORE) for k in (165, 175, 185)]
    line = [dict(s=100.0, alpha=1.0), *(dict(s=s, alpha=2.0) for s in changed)]
    moved = map_update.move_points(OLD, NEW, line)
    schemas.TrajectoryOut(id=1, name="linha", track_id=1, control_points=moved)
    assert len(moved) == 4 and moved[0]["alpha"] == pytest.approx(1.0, abs=0.05)
    assert [point["alpha"] for point in moved[1:]] == [0.0, 0.0, 0.0]
    assert np.all(np.diff([point["s"] for point in moved]) > 5.0)


def test_an_outdated_map_is_replaced_once_with_its_lines(database, tmp_path, capsys):
    add_track(database, BEFORE.tolist())
    seed.seed()
    points, lines = stored(database)
    assert np.allclose(points, TODAY) and set(lines) == {"minha linha"}
    assert lines["minha linha"] == map_update.move_points(OLD, NEW, LINE)
    # A cópia tem tudo o que havia antes.
    (backup,) = (tmp_path / "backups").glob("*.json")
    saved = json.loads(backup.read_text(encoding="utf-8"))
    assert saved["points"] == BEFORE.tolist() and saved["trajectories"][0]["control_points"] == LINE
    assert str(backup) in capsys.readouterr().out

    seed.seed()
    assert stored(database) == (points, lines)
    assert len(list((tmp_path / "backups").iterdir())) == 1


def test_a_map_changed_by_the_user_is_left_alone(database, tmp_path):
    mine = BEFORE.copy()
    mine[10, 2] += 0.5
    add_track(database, mine.tolist())
    seed.seed()
    assert stored(database) == (mine.tolist(), {"minha linha": LINE})
    assert not (tmp_path / "backups").exists()


def test_nothing_changes_when_the_copy_cannot_be_written(database, monkeypatch, tmp_path):
    add_track(database, BEFORE.tolist())
    (tmp_path / "file").write_text("")
    monkeypatch.setattr(map_update, "BACKUP_DIR", tmp_path / "file")
    with pytest.raises(OSError):
        seed.seed()
    assert stored(database) == (BEFORE.tolist(), {"minha linha": LINE})
