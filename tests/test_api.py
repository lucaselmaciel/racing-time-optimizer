import json
import math

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models, schemas, services, track_data
from app.db import Base, get_db
from app.main import app
from app.track_data import OFFICIAL_SECTORS
from app.seed import DATA_DIR, VEHICLES
from engine import load_track_csv
from engine.vehicle import DEFAULT_WIDTH

VEHICLE = dict(
    name="GT", mass=1300.0, power=370_000.0, a_accel_max=9.0, a_brake_max=14.0,
    a_lat_max=13.0, cd_a=1.0, cl_a=1.2, crr=0.012, v_max=85.0,
)
CONTROL_POINTS = [dict(s=s, alpha=0.0) for s in (100.0, 900.0, 1700.0)]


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


def test_laps_use_the_air_of_the_track(client, session_factory):
    with session_factory() as db:
        points = db.get(models.Track, 1).points
        db.add_all([models.Track(id=2, name="Mexico City", points=points), models.Track(id=3, name="Outra", points=points)])
        db.commit()
    details, laps, best = {}, {}, {}
    for track_id in (2, 3):
        services.invalidate_track(track_id)
        details[track_id] = client.get(f"/api/tracks/{track_id}").json()
        laps[track_id] = client.post("/api/laptime", json={**lap_payload(), "track_id": track_id}).json()
        best[track_id] = client.post("/api/optimize", json=dict(track_id=track_id, vehicle=VEHICLE)).json()["lap"]
        services.invalidate_track(track_id)
    assert details[2]["altitude"] > 2000.0 and 0.7 < details[2]["air_ratio"] < 0.8
    assert (details[3]["altitude"], details[3]["air_ratio"], details[3]["grip"]) == (0.0, 1.0, None)  # pista desconhecida
    # Mesma pista no alto: menos arrasto, então a velocidade máxima sobe.
    assert max(laps[2]["v"]) > max(laps[3]["v"]) + 0.5
    assert max(best[2]["v"]) > max(best[3]["v"]) + 0.5


def test_browser_checks_for_new_ui_files():
    page = TestClient(app)
    for path in ("/", "/app.js"):
        first = page.get(path)
        assert (first.status_code, first.headers["cache-control"]) == (200, "no-cache")
        again = page.get(path, headers={"If-None-Match": first.headers["etag"]})
        assert (again.status_code, again.headers["cache-control"]) == (304, "no-cache")


def test_track_detail_brings_the_real_pole_when_downloaded(client, tmp_path, monkeypatch):
    monkeypatch.setattr(track_data, "POLE_LAPS_DIR", tmp_path)
    assert client.get("/api/tracks/1").json()["pole_lap"] is None
    lap = dict(season=2025, lap_time=40.0, length=2300.0, **{key: [0.0, 1.0] for key in ("x", "y", "s", "v", "station", "time")})
    (tmp_path / "norisring.json").write_text(json.dumps(lap), encoding="utf-8")
    assert client.get("/api/tracks/1").json()["pole_lap"] == lap


def test_gains_match_the_laps_of_the_changed_vehicle(client, monkeypatch):
    monkeypatch.setattr(track_data, "_GRIPS", {"Norisring": 1.05})
    gains = client.post("/api/gains", json=lap_payload())
    assert gains.status_code == 200 and len(gains.json()) == 9  # este veículo não tem teto de freada
    today = client.post("/api/laptime", json=lap_payload()).json()["lap_time"]
    for gain in gains.json()[:3]:
        changed = lap_payload(**{gain["field"]: VEHICLE[gain["field"]] + gain["step"]})
        lap = client.post("/api/laptime", json=changed).json()["lap_time"]
        assert lap - today == pytest.approx(gain["lap_delta"], abs=1e-6), gain["field"]


def test_wing_laps_use_the_track_and_come_true(client, monkeypatch):
    request = dict(track_id=1, vehicle=VEHICLE)
    average = client.post("/api/wing", json=request).json()
    monkeypatch.setattr(track_data, "_GRIPS", {"Norisring": 1.05})
    laps = client.post("/api/wing", json=request).json()
    assert [lap["cl_a"] for lap in laps] == sorted(lap["cl_a"] for lap in laps)
    assert all(lap["lap_time"] < other["lap_time"] - 0.2 for lap, other in zip(laps, average))
    # A asa que o carro já tem, otimizada por aqui, dá o tempo que a curva promete.
    own = next(lap for lap in laps if (lap["cl_a"], lap["cd_a"]) == (VEHICLE["cl_a"], VEHICLE["cd_a"]))
    optimized = client.post("/api/optimize", json=request).json()["lap"]["lap_time"]
    assert own["lap_time"] == pytest.approx(optimized, abs=0.1)
    without_wing = client.post("/api/wing", json=dict(track_id=1, vehicle={**VEHICLE, "cl_a": 0.0}))
    assert without_wing.status_code == 422 and "não tem asa" in without_wing.json()["detail"]


@pytest.mark.parametrize("path", ["/api/laptime", "/api/gains", "/api/wing", "/api/optimize"])
def test_unknown_track_or_vehicle_is_refused(client, path):
    ask = lambda **changes: client.post(path, json={**lap_payload(), "vehicle": None, **changes})
    assert ask(track_id=99, vehicle=VEHICLE).status_code == 404
    assert ask(vehicle_id=99).status_code == 404
    assert ask().status_code == 422


def test_laps_use_the_grip_of_the_track(client, monkeypatch):
    laps = {}
    for grip in (None, 1.0, 1.1):
        monkeypatch.setattr(track_data, "_GRIPS", {} if grip is None else {"Norisring": grip})
        assert client.get("/api/tracks/1").json()["grip"] == grip
        lap = client.post("/api/laptime", json=lap_payload()).json()["lap_time"]
        best = client.post("/api/optimize", json=dict(track_id=1, vehicle=VEHICLE)).json()["lap"]["lap_time"]
        laps[grip] = (lap, best)
    assert laps[None] == laps[1.0]
    assert laps[1.1][0] < 0.99 * laps[1.0][0] and laps[1.1][1] < 0.99 * laps[1.0][1]


def test_rain_takes_grip_from_every_calculation(client, monkeypatch):
    monkeypatch.setattr(track_data, "_GRIPS", {"Norisring": 1.1})
    left = client.get("/api/tracks/1").json()["surface_grip"]
    assert left["dry"] == 1.0 > left["damp"] > left["wet"] > 0.4

    # Com chuva, tudo sai como numa pista seca com menos aderência.
    paths = ("/api/laptime", "/api/optimize", "/api/gains", "/api/wing")
    ask = lambda **extra: [client.post(path, json={**lap_payload(), **extra}).json() for path in paths]
    dry, rain = ask(), {surface: ask(surface=surface) for surface in ("dry", "damp", "wet")}
    assert rain["dry"] == dry
    for surface in ("damp", "wet"):
        monkeypatch.setattr(track_data, "_GRIPS", {"Norisring": 1.1 * left[surface]})
        assert rain[surface] == ask()
    times = [rain[surface][0]["lap_time"] for surface in ("dry", "damp", "wet")]
    assert times == sorted(times) and times[2] > 1.1 * times[0]


def test_track_detail_brings_where_the_race_strategy_starts(client, monkeypatch):
    facts = client.get("/api/tracks/1").json()["race"]
    assert facts["wear"] == {} and facts["laps"] > 100  # Norisring é curta e não recebe a F1
    monkeypatch.setattr(track_data, "_RACES", {"Norisring": dict(laps=80, pit_loss=21.5, wear={"2024": 0.04, "2025": 0.08})})
    facts = client.get("/api/tracks/1").json()["race"]
    assert facts == dict(laps=80, pit_loss=21.5, wear={"2024": 0.04, "2025": 0.08}, typical_wear=0.06)


def test_unknown_surface_is_refused(client):
    response = client.post("/api/laptime", json={**lap_payload(), "surface": "snow"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "surface"


def test_measured_grips_belong_to_known_tracks():
    grips = json.loads(track_data.TRACK_GRIP_FILE.read_text(encoding="utf-8"))
    # As pistas com telemetria são as mesmas dos setores oficiais.
    assert set(grips) == set(OFFICIAL_SECTORS)
    assert all(0.85 < grip < 1.2 for grip in grips.values())


def test_every_track_has_an_altitude():
    names = {path.stem.replace("_", " ").title() for path in DATA_DIR.glob("*.csv")}
    altitudes = json.loads((DATA_DIR.parent / "track_altitudes.json").read_text(encoding="utf-8"))
    assert set(altitudes) == names
    assert all(-10.0 < altitude < 2500.0 for altitude in altitudes.values())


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


def test_saved_vehicle_keeps_the_wing_it_came_from(client):
    saved = client.post("/api/vehicles", json={**VEHICLE, "name": "GT — Monza", "base_cl_a": 1.3, "base_cd_a": 1.1}).json()
    assert (saved["cl_a"], saved["cd_a"], saved["base_cl_a"], saved["base_cd_a"]) == (1.2, 1.0, 1.3, 1.1)
    assert saved["original"] is False
    # Quem calcula não precisa saber disso: os campos a mais são ignorados.
    lap = lambda vehicle: client.post("/api/laptime", json={**lap_payload(), "vehicle": vehicle}).json()["lap_time"]
    assert lap(saved) == lap(VEHICLE)
    plain = client.put(f"/api/vehicles/{saved['id']}", json=VEHICLE).json()
    assert (plain["id"], plain["name"], plain["base_cl_a"], plain["base_cd_a"]) == (saved["id"], "GT", None, None)


def test_deleting_removes_only_that_vehicle(client):
    first, second = (client.post("/api/vehicles", json={**VEHICLE, "name": name}).json() for name in "ab")
    assert client.delete(f"/api/vehicles/{first['id']}").status_code == 204
    assert client.get("/api/vehicles").json() == [second]
    assert client.delete(f"/api/vehicles/{first['id']}").status_code == 404


def test_original_vehicles_cannot_be_changed(client, session_factory):
    with session_factory() as db:
        db.add(models.Vehicle(**VEHICLES[1]))
        db.commit()
    original = client.get("/api/vehicles").json()[0]
    assert original["original"] is True
    path = f"/api/vehicles/{original['id']}"
    for refused in (client.put(path, json={**original, "mass": 900.0}), client.put(path, json=VEHICLE), client.delete(path)):
        assert refused.status_code == 403 and "outro nome" in refused.json()["detail"]
    assert client.get(path).json() == original
    copy = client.post("/api/vehicles", json={**original, "name": "meu F1"})
    assert copy.status_code == 201 and copy.json()["original"] is False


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
