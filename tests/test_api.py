import math

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models, schemas, services
from app.db import Base, get_db
from app.main import app
from app.sectors import OFFICIAL_SECTORS
from app.seed import VEHICLES
from engine import load_track_csv
from engine.vehicle import DEFAULT_WIDTH

VEHICLE = dict(
    name="GT", mass=1300.0, power=370_000.0, a_accel_max=9.0, a_brake_max=14.0,
    a_lat_max=13.0, cd_a=1.0, cl_a=1.2, crr=0.012, v_max=85.0,
)
CONTROL_POINTS = [dict(s=s, alpha=0.0) for s in (100.0, 900.0, 1700.0)]


@compiles(JSONB, "sqlite")
def _jsonb_as_json(element, compiler, **kwargs):
    # Os testes usam SQLite em memória, para não depender do Docker.
    return "JSON"


@pytest.fixture
def session_factory():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def client(session_factory):
    def override():
        with session_factory() as db:
            yield db

    with session_factory() as db:
        columns = load_track_csv("data/tracks/norisring.csv")
        db.add(models.Track(id=1, name="Norisring", points=[list(map(float, p)) for p in zip(*columns)]))
        db.commit()
    services.invalidate_track(1)
    app.dependency_overrides[get_db] = override
    yield TestClient(app)
    app.dependency_overrides.clear()
    services.invalidate_track(1)


def lap_payload(**vehicle):
    return dict(track_id=1, vehicle={**VEHICLE, **vehicle}, control_points=CONTROL_POINTS)


def test_laptime_and_optimize(client):
    lap = client.post("/api/laptime", json=lap_payload())
    assert lap.status_code == 200
    assert len(lap.json()["station"]) == len(lap.json()["time"]) == len(lap.json()["x"]) == 600
    optimized = client.post("/api/optimize", json=dict(track_id=1, vehicle=VEHICLE))
    assert optimized.status_code == 200
    assert optimized.json()["lap"]["lap_time"] < lap.json()["lap_time"]


def test_lap_time_barely_depends_on_returned_samples(client):
    coarse = client.post("/api/laptime", json=lap_payload()).json()
    fine = client.post("/api/laptime", json={**lap_payload(), "n_samples": 3000}).json()
    assert coarse["lap_time"] == pytest.approx(fine["lap_time"], rel=0.003)


@pytest.mark.parametrize("field, value", [("v_max", 0), ("mass", 0), ("a_brake_cap", 0), ("cd_a", -0.1), ("crr", -0.01), ("width", 0), ("width", 4.1), ("kerb_use", -0.1), ("kerb_use", 1.6)])
def test_rejects_impossible_vehicle(client, field, value):
    for path in ("/api/laptime", "/api/optimize"):
        response = client.post(path, json=lap_payload(**{field: value}))
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"][-1] == field


def test_whole_car_stays_on_track(client):
    # Os pontos pedem a borda da pista; quanto mais largo o carro, mais para dentro ele fica.
    track = client.get("/api/tracks/1").json()
    index = 300
    points = [dict(s=track["s"][i], alpha=100.0 if i == index else 0.0) for i in (100, index, 500, 800)]

    def reach(width):
        lap = client.post("/api/laptime", json={**lap_payload(width=width), "control_points": points, "n_samples": 3000}).json()
        distance = [math.hypot(x - track["x"][index], y - track["y"][index]) for x, y in zip(lap["x"], lap["y"])]
        return min(distance)

    for width in (0.7, 2.0):
        assert reach(width) == pytest.approx(track["w_right"][index] - 0.5 * width, abs=0.05)


def test_width_and_kerb_use_are_saved_and_have_defaults(client):
    created = client.post("/api/vehicles", json=VEHICLE).json()
    assert (created["width"], created["kerb_use"]) == (DEFAULT_WIDTH, 0.0)
    saved = client.post("/api/vehicles", json={**VEHICLE, "name": "Moto", "width": 0.7, "kerb_use": 0.4}).json()
    loaded = client.get(f"/api/vehicles/{saved['id']}").json()
    assert (loaded["width"], loaded["kerb_use"]) == (0.7, 0.4)


def test_track_detail_brings_three_sectors(client):
    track = client.get("/api/tracks/1").json()
    first, second, third = track["sector_starts"]
    assert first == 0.0 < second < third < track["length"]
    assert track["official_sectors"] is None


def test_track_detail_brings_the_official_sectors(client, session_factory):
    with session_factory() as db:
        points = db.get(models.Track, 1).points
        db.add(models.Track(id=2, name="Spa", points=points))
        db.commit()
    services.invalidate_track(2)
    track = client.get("/api/tracks/2").json()
    services.invalidate_track(2)
    official = OFFICIAL_SECTORS["Spa"]
    assert track["sector_starts"] == official["starts"]
    assert track["official_sectors"] == dict(season=official["season"], pole=official["pole"])


def test_track_detail_brings_the_kerbs(client):
    track = client.get("/api/tracks/1").json()
    for kerb in (track["kerb_right"], track["kerb_left"]):
        assert len(kerb) == len(track["s"])
        assert min(kerb) == 0.0 and max(kerb) == 1.0


def test_brake_cap_is_optional_and_slows_the_lap(client):
    free = client.post("/api/laptime", json=lap_payload(a_brake_cap=None)).json()["lap_time"]
    capped = client.post("/api/laptime", json=lap_payload(a_brake_cap=8.0)).json()["lap_time"]
    assert client.post("/api/laptime", json=lap_payload()).json()["lap_time"] == free
    assert capped > free + 0.1

    saved = client.post("/api/vehicles", json={**VEHICLE, "a_brake_cap": 8.0}).json()
    by_id = client.post(
        "/api/laptime", json=dict(track_id=1, vehicle_id=saved["id"], control_points=CONTROL_POINTS)
    )
    assert by_id.json()["lap_time"] == capped


@pytest.mark.parametrize("vehicle", VEHICLES, ids=lambda v: v["name"])
def test_seeded_vehicles_are_valid(vehicle):
    assert schemas.VehicleIn(**vehicle).model_dump(exclude_unset=True) == vehicle


def test_accepts_lift(client):
    assert client.post("/api/laptime", json=lap_payload(cl_a=-0.2)).status_code == 200


def test_duplicate_vehicle_name_is_a_conflict(client):
    assert client.post("/api/vehicles", json=VEHICLE).status_code == 201
    assert client.post("/api/vehicles", json=VEHICLE).status_code == 409

    other = client.post("/api/vehicles", json={**VEHICLE, "name": "Kart"}).json()
    assert client.put(f"/api/vehicles/{other['id']}", json=VEHICLE).status_code == 409
    assert [v["name"] for v in client.get("/api/vehicles").json()] == ["GT", "Kart"]


def test_lists_old_vehicle_outside_the_limits(client, session_factory):
    with session_factory() as db:
        db.add(models.Vehicle(**{**VEHICLE, "v_max": 0.0}))
        db.commit()
    response = client.get("/api/vehicles")
    assert response.status_code == 200
    assert response.json()[0]["v_max"] == 0.0


def test_saving_creates_and_replaces_trajectories(client):
    payload = dict(name="Norisring — GT", track_id=1, control_points=CONTROL_POINTS)
    first = client.post("/api/trajectories", json=payload).json()
    second = client.post("/api/trajectories", json={**payload, "name": "Norisring — Kart"}).json()
    assert first["id"] != second["id"]

    moved = [{**point, "alpha": 1.0} for point in CONTROL_POINTS]
    client.put(f"/api/trajectories/{first['id']}", json={**payload, "control_points": moved})
    saved = {t["name"]: t for t in client.get("/api/trajectories", params={"track_id": 1}).json()}
    assert saved["Norisring — GT"]["control_points"] == moved
    assert saved["Norisring — Kart"]["control_points"] == CONTROL_POINTS


def test_renaming_keeps_points_and_id(client):
    payload = dict(name="antes", track_id=1, control_points=CONTROL_POINTS)
    created = client.post("/api/trajectories", json=payload).json()
    renamed = client.put(f"/api/trajectories/{created['id']}", json={**payload, "name": "depois"})
    assert renamed.status_code == 200
    assert client.get("/api/trajectories").json() == [{**created, "name": "depois"}]


def test_deleting_removes_only_that_trajectory(client):
    payload = dict(track_id=1, control_points=CONTROL_POINTS)
    first = client.post("/api/trajectories", json={**payload, "name": "a"}).json()
    second = client.post("/api/trajectories", json={**payload, "name": "b"}).json()
    assert client.delete(f"/api/trajectories/{first['id']}").status_code == 204
    assert [t["id"] for t in client.get("/api/trajectories").json()] == [second["id"]]
    assert client.delete(f"/api/trajectories/{first['id']}").status_code == 404


def test_rejects_too_long_names(client):
    payload = dict(name="x" * 101, track_id=1, control_points=CONTROL_POINTS)
    assert client.post("/api/trajectories", json=payload).status_code == 422
    assert client.post("/api/vehicles", json={**VEHICLE, "name": "x" * 101}).status_code == 422
