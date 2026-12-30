"""O `python -m app.seed` num Postgres de verdade: banco novo e banco antigo com dados.

Só roda com `pytest --postgres`. Usa o servidor configurado para a aplicação, mas em bancos
próprios, criados aqui e apagados no fim: o banco da aplicação não é lido nem alterado.
"""
import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, make_url, text
from sqlalchemy.orm import sessionmaker

from app import map_update, seed, services
from app.config import settings
from app.db import get_db
from app.main import app
from app.seed import DATA_DIR, VEHICLES
from engine import load_track_csv
from engine.vehicle import DEFAULT_WIDTH
from test_map_update import BEFORE, LINE, NEW, OLD, TODAY

ROOT = Path(__file__).resolve().parent.parent
TABLES = ("tracks", "vehicles", "trajectories")

# As tabelas mais antigas que o seed atualiza. Não acompanhe os modelos aqui: uma coluna nova
# em models.py precisa de um ALTER TABLE em seed.migrate(), e é isso que estes testes conferem.
OLDEST_SCHEMA = """
CREATE TABLE tracks (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    points JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);
CREATE TABLE vehicles (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    mass FLOAT NOT NULL,
    power FLOAT NOT NULL,
    a_accel_max FLOAT NOT NULL,
    a_brake_max FLOAT NOT NULL,
    a_lat_max FLOAT NOT NULL,
    cd_a FLOAT NOT NULL,
    crr FLOAT NOT NULL,
    v_max FLOAT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);
CREATE TABLE trajectories (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    track_id INTEGER NOT NULL REFERENCES tracks (id) ON DELETE CASCADE,
    control_points JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);
"""
USER_CAR = dict(
    name="Meu carro", mass=1100.0, power=300_000.0, a_accel_max=8.0, a_brake_max=12.0,
    a_lat_max=12.0, cd_a=0.9, crr=0.012, v_max=80.0,
)
OLD_REFERENCE_CAR = {**USER_CAR, "name": "GT (grip moderado)"}
USER_LINE = [dict(s=s, alpha=alpha) for s, alpha in ((100.0, 0.5), (900.0, -1.25), (1700.0, 0.0))]


@pytest.fixture(scope="module")
def new_database(request):
    """Cria bancos vazios no servidor configurado e apaga todos no fim."""
    if not request.config.getoption("--postgres"):
        pytest.skip("precisa de um Postgres: rode com --postgres")
    server = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    created = []

    def create():
        name = f"racing_test_{uuid4().hex[:12]}"
        with server.connect() as connection:
            connection.execute(text(f"CREATE DATABASE {name}"))
        engine = create_engine(make_url(settings.database_url).set(database=name))
        created.append((name, engine))
        return engine

    yield create
    for name, engine in created:
        engine.dispose()
        with server.connect() as connection:
            connection.execute(text(f"DROP DATABASE {name}"))
    server.dispose()


def run_seed(engine):
    url = engine.url.render_as_string(hide_password=False)
    subprocess.run([sys.executable, "-m", "app.seed"], cwd=ROOT, env={**os.environ, "DATABASE_URL": url}, check=True)


def rows(engine, table):
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(text(f"SELECT * FROM {table} ORDER BY id")).mappings()]


def insert(connection, table, **values):
    columns = ", ".join(values)
    parameters = ", ".join(f":{column}" for column in values)
    connection.execute(text(f"INSERT INTO {table} ({columns}) VALUES ({parameters})"), values)


@pytest.fixture(scope="module")
def fresh(new_database):
    engine = new_database()
    run_seed(engine)
    return engine


@pytest.fixture(scope="module")
def upgraded(new_database):
    engine = new_database()
    points = [list(map(float, point)) for point in zip(*load_track_csv(DATA_DIR / "norisring.csv"))]
    with engine.begin() as connection:
        connection.execute(text(OLDEST_SCHEMA))
        insert(connection, "tracks", name="Norisring", points=json.dumps(points))
        insert(connection, "vehicles", **USER_CAR)
        insert(connection, "vehicles", **OLD_REFERENCE_CAR)
        insert(connection, "trajectories", name="minha linha", track_id=1, control_points=json.dumps(USER_LINE))
    before = {table: rows(engine, table) for table in TABLES}
    run_seed(engine)
    return engine, before


@pytest.fixture(params=["fresh", "upgraded"])
def client(request):
    database = request.getfixturevalue(request.param)
    engine = database if request.param == "fresh" else database[0]
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as db:
            yield db

    track_ids = [track["id"] for track in rows(engine, "tracks")]
    for track_id in track_ids:
        services.invalidate_track(track_id)
    app.dependency_overrides[get_db] = override
    yield TestClient(app)
    app.dependency_overrides.clear()
    for track_id in track_ids:
        services.invalidate_track(track_id)


def test_new_database_gets_every_track_and_vehicle(fresh):
    assert len(rows(fresh, "tracks")) == len(rows(fresh, "trajectories")) == len(list(DATA_DIR.glob("*.csv")))
    assert [vehicle["name"] for vehicle in rows(fresh, "vehicles")] == [vehicle["name"] for vehicle in VEHICLES]


@pytest.mark.parametrize("table", TABLES)
def test_upgraded_tables_match_a_new_database(fresh, upgraded, table):
    def columns(engine):
        return {c["name"]: (str(c["type"]), c["nullable"]) for c in inspect(engine).get_columns(table)}

    assert columns(upgraded[0]) == columns(fresh)


def test_upgrade_keeps_what_the_user_saved(upgraded):
    engine, before = upgraded
    after = {table: {row["id"]: row for row in rows(engine, table)} for table in TABLES}
    assert after["tracks"][1] == before["tracks"][0]
    assert after["trajectories"][1] == before["trajectories"][0]
    # O carro da pessoa ganha as colunas novas com o valor que não muda o comportamento.
    defaults = dict(cl_a=0.0, a_brake_cap=None, width=DEFAULT_WIDTH, kerb_use=0.0, base_cl_a=None, base_cd_a=None)
    assert after["vehicles"][1] == {**before["vehicles"][0], **defaults}


def test_upgrade_refreshes_the_reference_cars(upgraded):
    stored = {vehicle["name"]: vehicle for vehicle in rows(upgraded[0], "vehicles")}
    assert set(stored) == {USER_CAR["name"]} | {vehicle["name"] for vehicle in VEHICLES}
    for vehicle in VEHICLES:
        assert vehicle.items() <= stored[vehicle["name"]].items()


def test_seeding_again_changes_nothing(upgraded):
    engine, _ = upgraded
    before = {table: rows(engine, table) for table in TABLES}
    run_seed(engine)
    assert {table: rows(engine, table) for table in TABLES} == before


def test_an_outdated_map_is_replaced_with_its_lines(new_database, monkeypatch, tmp_path):
    engine = new_database()
    run_seed(engine)
    with engine.begin() as connection:
        connection.execute(text("UPDATE tracks SET points = CAST(:points AS JSONB) WHERE name = 'Norisring'"),
                           dict(points=json.dumps(BEFORE.tolist())))
        track_id = connection.execute(text("SELECT id FROM tracks WHERE name = 'Norisring'")).scalar_one()
        insert(connection, "trajectories", name="minha linha", track_id=track_id, control_points=json.dumps(LINE))

    def stored():
        everything = {row["name"]: row for table in TABLES for row in rows(engine, table)}
        changed = {name: everything.pop(name) for name in ("Norisring", "Norisring — center line", "minha linha")}
        return changed, everything

    _, others = stored()
    # No mesmo processo, para o seed reconhecer o mapa antigo de mentira. Ele o acha pelos números que voltam do JSONB.
    for name, value in dict(engine=engine, SessionLocal=sessionmaker(bind=engine, expire_on_commit=False)).items():
        monkeypatch.setattr(seed, name, value)
    monkeypatch.setattr(map_update, "REPLACED_MAPS", {"Norisring": map_update.map_fingerprint(BEFORE.tolist())})
    monkeypatch.setattr(map_update, "BACKUP_DIR", tmp_path)
    services._track_cache.clear()
    seed.seed()
    services._track_cache.clear()

    changed, after = stored()
    assert after == others
    assert np.allclose(changed["Norisring"]["points"], TODAY)
    assert changed["minha linha"]["control_points"] == map_update.move_points(OLD, NEW, LINE)
    (backup,) = tmp_path.iterdir()
    saved = json.loads(backup.read_text(encoding="utf-8"))
    assert saved["points"] == BEFORE.tolist() and LINE in [line["control_points"] for line in saved["trajectories"]]


def test_api_works_on_the_database(client):
    track = next(t for t in client.get("/api/tracks").json() if t["name"] == "Norisring")
    vehicles = client.get("/api/vehicles")
    assert vehicles.status_code == 200
    line = client.get("/api/trajectories", params=dict(track_id=track["id"])).json()[0]
    for vehicle in vehicles.json():
        lap = client.post("/api/laptime", json=dict(
            track_id=track["id"], vehicle_id=vehicle["id"], control_points=line["control_points"],
        ))
        assert lap.status_code == 200, vehicle["name"]
    optimized = client.post("/api/optimize", json=dict(track_id=track["id"], vehicle_id=vehicles.json()[0]["id"]))
    assert optimized.status_code == 200
    saved = client.post("/api/trajectories", json=dict(
        name="outra linha", track_id=track["id"], control_points=line["control_points"],
    ))
    assert saved.status_code == 201
    assert client.delete(f"/api/trajectories/{saved.json()['id']}").status_code == 204
    car = {**vehicles.json()[0], "name": "outro carro", "base_cl_a": 1.5, "base_cd_a": 0.8}
    created = client.post("/api/vehicles", json=car)
    assert created.status_code == 201 and (created.json()["base_cl_a"], created.json()["base_cd_a"]) == (1.5, 0.8)
    assert client.delete(f"/api/vehicles/{created.json()['id']}").status_code == 204
