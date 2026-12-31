"""Baixa a volta da pole de cada pista pela OpenF1 (https://openf1.org) e guarda em cache.

A OpenF1 é uma API pública e não oficial, com histórico a partir de 2023 e sem login. Os
dados ficam em data/telemetry/, fora do Git.

Uso: python -m validation.openf1
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import numpy as np

SEASON = 2025
ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "data" / "telemetry"

# CSV da pista → nome do circuito na OpenF1.
CIRCUITS = {
    "austin": "Austin",
    "budapest": "Hungaroring",
    "catalunya": "Catalunya",
    "imola": "Imola",
    "melbourne": "Melbourne",
    "mexico_city": "Mexico City",
    "miami": "Miami",
    "montreal": "Montreal",
    "monza": "Monza",
    "sakhir": "Sakhir",
    "sao_paulo": "Interlagos",
    "shanghai": "Shanghai",
    "silverstone": "Silverstone",
    "spa": "Spa-Francorchamps",
    "spielberg": "Spielberg",
    "suzuka": "Suzuka",
    "yas_marina": "Yas Marina Circuit",
    "zandvoort": "Zandvoort",
}

_BASE_URL = "https://api.openf1.org/v1"
_SECONDS_BETWEEN_REQUESTS = 2.1  # o limite do serviço é de 30 pedidos por minuto
_MARGIN = 3.0  # segundos de telemetria antes e depois da volta


@dataclass
class PoleLap:
    """Volta da pole. Os tempos são em segundos desde a linha de chegada."""

    lap_time: float
    rain: bool
    car_time: np.ndarray
    speed: np.ndarray  # m/s
    throttle: np.ndarray  # %
    brake: np.ndarray  # 0 ou 100
    drs_open: np.ndarray
    position_time: np.ndarray
    position: np.ndarray  # x, y, z em metros
    sectors: np.ndarray  # tempo oficial de cada setor
    sector_speeds: np.ndarray  # velocidade oficial no fim dos setores 1 e 2 (m/s)


# O que fica guardado da volta, além da telemetria.
_LAP_FIELDS = (
    "date_start", "lap_duration", "duration_sector_1", "duration_sector_2", "duration_sector_3", "i1_speed", "i2_speed",
)


@dataclass
class PoleTime:
    """O tempo de uma pole, sem a telemetria."""

    lap_time: float
    sectors: list[float]
    compound: str
    rain_minutes: int  # na meia hora antes da volta

    @property
    def dry(self) -> bool:
        return self.compound in ("SOFT", "MEDIUM", "HARD") and self.rain_minutes == 0


@dataclass
class TeamLap:
    """A melhor volta de uma equipe na classificação, só com os canais do carro."""

    team: str
    lap_time: float
    time: np.ndarray  # desde a linha de chegada
    speed: np.ndarray  # m/s
    throttle: np.ndarray  # %
    brake: np.ndarray  # 0 ou 100
    drs_open: np.ndarray


@dataclass
class RainLap:
    """A volta mais rápida de uma sessão com um dos pneus de chuva."""

    track: str
    season: int
    session: str
    compound: str  # INTERMEDIATE ou WET
    lap_time: float
    sectors: list[float]
    windows: int  # em quantos períodos de 5 minutos alguém completou uma volta com esse pneu


def _cache_file(track_name: str) -> Path:
    return CACHE_DIR / f"{track_name}_{SEASON}.json"


def _is_cached(track_name: str) -> bool:
    """Falso também para os arquivos antigos, sem os setores."""
    file = _cache_file(track_name)
    return file.exists() and set(_LAP_FIELDS) <= set(json.loads(file.read_text(encoding="utf-8"))["lap"])


def _get(client: httpx.Client, path: str) -> list:
    for _ in range(4):
        response = client.get(path)
        time.sleep(_SECONDS_BETWEEN_REQUESTS)
        if response.status_code != 429:
            break
        time.sleep(20.0)
    response.raise_for_status()
    return response.json()


def _find_pole(client: httpx.Client, session_key: int) -> dict:
    result = _get(client, f"/session_result?session_key={session_key}&position=1")[0]
    pole_time = [t for t in result["duration"] if t][-1]
    driver = result["driver_number"]
    laps = _get(client, f"/laps?session_key={session_key}&driver_number={driver}")
    timed = [lap for lap in laps if lap["lap_duration"] and lap["date_start"]]
    # O tempo oficial identifica a volta e descarta as que foram anuladas.
    lap = min(timed, key=lambda candidate: abs(candidate["lap_duration"] - pole_time))
    if abs(lap["lap_duration"] - pole_time) > 0.001:
        raise ValueError(f"volta da pole ({pole_time} s) não encontrada na sessão {session_key}")
    return lap


def _window(session_key: int, lap: dict) -> str:
    """Filtro da OpenF1 para o piloto e o trecho de tempo de uma volta."""
    start = datetime.fromisoformat(lap["date_start"])
    return "session_key={}&driver_number={}&date>={}&date<={}".format(
        session_key,
        lap["driver_number"],
        (start - timedelta(seconds=_MARGIN)).isoformat(),
        (start + timedelta(seconds=lap["lap_duration"] + _MARGIN)).isoformat(),
    ).replace("+", "%2B")


def _download(client: httpx.Client, session_key: int) -> dict:
    lap = _find_pole(client, session_key)
    window = _window(session_key, lap)
    return dict(
        lap={field: lap[field] for field in _LAP_FIELDS},
        rain_minutes=sum(1 for w in _get(client, f"/weather?session_key={session_key}") if w["rainfall"]),
        car=_get(client, f"/car_data?{window}"),
        location=_get(client, f"/location?{window}"),
    )


def download_missing() -> None:
    missing = {circuit: name for name, circuit in CIRCUITS.items() if not _is_cached(name)}
    if not missing:
        return
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with httpx.Client(base_url=_BASE_URL, timeout=30.0) as client:
        for session in _get(client, f"/sessions?year={SEASON}&session_name=Qualifying"):
            name = missing.get(session["circuit_short_name"])
            if name is None:
                continue
            data = _download(client, session["session_key"])
            _cache_file(name).write_text(json.dumps(data), encoding="utf-8")
            print(f"{name}: {data['lap']['lap_duration']:.3f} s")


def _download_time(client: httpx.Client, session_key: int) -> PoleTime:
    lap = _find_pole(client, session_key)
    start = datetime.fromisoformat(lap["date_start"])
    stints = _get(client, f"/stints?session_key={session_key}&driver_number={lap['driver_number']}")
    stint = next(s for s in stints if s["lap_start"] <= lap["lap_number"] <= s["lap_end"])
    before = [
        (start - datetime.fromisoformat(w["date"])).total_seconds() / 60.0
        for w in _get(client, f"/weather?session_key={session_key}") if w["rainfall"]
    ]
    return PoleTime(
        lap_time=lap["lap_duration"],
        sectors=[lap[f"duration_sector_{k}"] for k in (1, 2, 3)],
        compound=stint["compound"],
        rain_minutes=sum(-1.5 <= minutes < 30.0 for minutes in before),
    )


def pole_times(season: int, track_names: list[str]) -> dict[str, PoleTime]:
    """Tempo da pole de outra temporada em cada pista; baixa as que ainda não tem."""
    file = CACHE_DIR / f"pole_times_{season}.json"
    found = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    wanted = {CIRCUITS[name]: name for name in track_names if name not in found}
    if wanted:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with httpx.Client(base_url=_BASE_URL, timeout=30.0) as client:
            for session in _get(client, f"/sessions?year={season}&session_name=Qualifying"):
                name = wanted.get(session["circuit_short_name"])
                if name is None:
                    continue
                try:
                    found[name] = asdict(_download_time(client, session["session_key"]))
                    print(f"{season} {name}: {found[name]['lap_time']:.3f} s")
                except httpx.HTTPStatusError as error:
                    if error.response.status_code != 404:
                        raise
                    found[name] = None  # classificação cancelada, como a de Ímola em 2023
        file.write_text(json.dumps(found), encoding="utf-8")
    return {name: PoleTime(**values) for name, values in found.items() if values and name in track_names}


def _download_teams(client: httpx.Client, session_key: int) -> dict:
    teams = {d["driver_number"]: d["team_name"] for d in _get(client, f"/drivers?session_key={session_key}")}
    best: dict[str, dict] = {}
    for lap in _get(client, f"/laps?session_key={session_key}"):
        team = teams.get(lap["driver_number"])
        if team is None or not lap["lap_duration"] or not lap["date_start"] or lap["is_pit_out_lap"]:
            continue
        if team not in best or lap["lap_duration"] < best[team]["lap_duration"]:
            best[team] = lap
    return {
        team: dict(
            lap=lap["lap_duration"],
            start=lap["date_start"],
            car=[
                [row["date"], row["speed"], row["throttle"], row["brake"], row["drs"]]
                for row in _get(client, f"/car_data?{_window(session_key, lap)}")
            ],
        )
        for team, lap in best.items()
    }


def team_laps(track_names: list[str]) -> dict[str, list[TeamLap]]:
    """A melhor volta de cada equipe na classificação de cada pista; baixa na primeira vez."""
    folder = CACHE_DIR / "teams"
    missing = {CIRCUITS[name]: name for name in track_names if not (folder / f"{name}.json").exists()}
    if missing:
        folder.mkdir(parents=True, exist_ok=True)
        with httpx.Client(base_url=_BASE_URL, timeout=60.0) as client:
            for session in _get(client, f"/sessions?year={SEASON}&session_name=Qualifying"):
                name = missing.get(session["circuit_short_name"])
                if name is not None:
                    laps = _download_teams(client, session["session_key"])
                    (folder / f"{name}.json").write_text(json.dumps(laps), encoding="utf-8")
                    print(f"{name}: voltas de {len(laps)} equipes")
    return {name: _load_teams(folder / f"{name}.json") for name in track_names}


def _load_teams(file: Path) -> list[TeamLap]:
    laps = []
    for team, lap in json.loads(file.read_text(encoding="utf-8")).items():
        start = datetime.fromisoformat(lap["start"])
        rows = {(datetime.fromisoformat(date) - start).total_seconds(): values for date, *values in lap["car"]}
        times = sorted(rows)
        speed, throttle, brake, drs = zip(*(rows[t] for t in times))
        laps.append(TeamLap(
            team=team,
            lap_time=lap["lap"],
            time=np.array(times),
            speed=np.array(speed) / 3.6,
            throttle=np.array(throttle, dtype=float),
            brake=np.array(brake, dtype=float),
            drs_open=np.array([(value or 0) >= 10 for value in drs]),
        ))
    return laps


def best_rain_laps(laps: list[dict], stints: list[dict], **session) -> list[RainLap]:
    """A volta mais rápida com cada pneu de chuva numa sessão; `session` completa a identificação."""
    found: dict[str, list[dict]] = {}
    for lap in laps:
        sectors = [lap[f"duration_sector_{k}"] for k in (1, 2, 3)]
        if None in (lap["lap_duration"], lap["date_start"], *sectors) or lap["is_pit_out_lap"]:
            continue
        for stint in stints:
            if stint["driver_number"] == lap["driver_number"] and stint["lap_start"] <= lap["lap_number"] <= stint["lap_end"]:
                found.setdefault(stint["compound"], []).append(lap)
                break
    result = []
    for compound, rows in sorted(found.items()):
        best = min(rows, key=lambda lap: lap["lap_duration"])
        periods = {datetime.fromisoformat(lap["date_start"]).timestamp() // 300 for lap in rows}
        result.append(RainLap(
            compound=compound,
            lap_time=best["lap_duration"],
            sectors=[best[f"duration_sector_{k}"] for k in (1, 2, 3)],
            windows=len(periods),
            **session,
        ))
    return result


def rain_laps(track_names: list[str], seasons: tuple[int, ...]) -> list[RainLap]:
    """As voltas com pneu de chuva de cada treino, classificação e corrida; baixa na primeira vez."""
    file = CACHE_DIR / "rain_laps.json"
    if not file.exists():
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        names = {CIRCUITS[name]: name for name in track_names}
        found: list[RainLap] = []
        with httpx.Client(base_url=_BASE_URL, timeout=60.0) as client:
            sessions = {
                row["session_key"]: (season, row)
                for season in seasons for row in _get(client, f"/sessions?year={season}")
                if row["circuit_short_name"] in names and not row["session_name"].startswith("Day")  # testes
            }
            stints: dict[int, list[dict]] = {}
            for compound in ("INTERMEDIATE", "WET"):
                for stint in _get(client, f"/stints?compound={compound}"):
                    if stint["session_key"] in sessions and stint["lap_start"] and stint["lap_end"]:
                        stints.setdefault(stint["session_key"], []).append(stint)
            for key, rows in sorted(stints.items()):
                season, session = sessions[key]
                name = names[session["circuit_short_name"]]
                laps = _get(client, f"/laps?session_key={key}")
                found += best_rain_laps(laps, rows, track=name, season=season, session=session["session_name"])
                print(f"{season} {name}, {session['session_name']}")
        file.write_text(json.dumps([asdict(lap) for lap in found]), encoding="utf-8")
    return [RainLap(**values) for values in json.loads(file.read_text(encoding="utf-8"))]


def race_laps(track_names: list[str], seasons: tuple[int, ...]) -> list[dict]:
    """As voltas e os pneus de cada corrida: `track`, `season`, `laps` e `stints`; baixa o que faltar."""
    folder = CACHE_DIR / "races"
    done = folder / "complete.json"  # as temporadas e pistas já baixadas por inteiro
    wanted = [[season, name] for season in seasons for name in sorted(track_names)]
    if not done.exists() or any(item not in json.loads(done.read_text(encoding="utf-8")) for item in wanted):
        folder.mkdir(parents=True, exist_ok=True)
        names = {CIRCUITS[name]: name for name in track_names}
        with httpx.Client(base_url=_BASE_URL, timeout=90.0) as client:
            files = {
                row["session_key"]: folder / f"{names[row['circuit_short_name']]}_{season}.json"
                for season in seasons for row in _get(client, f"/sessions?year={season}&session_name=Race")
                if row["session_name"] == "Race" and row["circuit_short_name"] in names
            }
            missing = {key: file for key, file in files.items() if not file.exists()}
            for key, file in missing.items():
                try:
                    laps = _get(client, f"/laps?session_key={key}")
                except httpx.HTTPStatusError as error:
                    if error.response.status_code != 404:
                        raise
                    continue  # corrida cancelada
                stints = _get(client, f"/stints?session_key={key}")
                file.write_text(json.dumps(dict(
                    laps=[[r["driver_number"], r["lap_number"], r["date_start"], r["lap_duration"], bool(r["is_pit_out_lap"])]
                          for r in laps],
                    stints=[[r["driver_number"], r["stint_number"], r["lap_start"], r["lap_end"], r["compound"], r["tyre_age_at_start"]]
                            for r in stints],
                )), encoding="utf-8")
                print(file.stem)
        done.write_text(json.dumps(wanted), encoding="utf-8")
    return [
        dict(track=name, season=season, **json.loads((folder / f"{name}_{season}.json").read_text(encoding="utf-8")))
        for season, name in wanted if (folder / f"{name}_{season}.json").exists()
    ]


def load_pole_lap(track_name: str) -> PoleLap:
    data = json.loads(_cache_file(track_name).read_text(encoding="utf-8"))
    start = datetime.fromisoformat(data["lap"]["date_start"])

    def by_time(rows: list) -> tuple[np.ndarray, list]:
        unique = {(datetime.fromisoformat(row["date"]) - start).total_seconds(): row for row in rows}
        times = sorted(unique)
        return np.array(times), [unique[t] for t in times]

    car_time, car = by_time(data["car"])
    position_time, location = by_time(data["location"])
    official = data["lap"]
    return PoleLap(
        lap_time=data["lap"]["lap_duration"],
        rain=data["rain_minutes"] > 0,
        car_time=car_time,
        speed=np.array([row["speed"] for row in car]) / 3.6,
        throttle=np.array([row["throttle"] for row in car], dtype=float),
        brake=np.array([row["brake"] for row in car], dtype=float),
        drs_open=np.array([(row["drs"] or 0) >= 10 for row in car]),
        position_time=position_time,
        # A OpenF1 informa a posição em décimos de metro.
        position=np.array([[row["x"], row["y"], row["z"]] for row in location]) / 10.0,
        sectors=np.array([official[f"duration_sector_{k}"] for k in (1, 2, 3)]),
        sector_speeds=np.array([official["i1_speed"], official["i2_speed"]]) / 3.6,
    )


if __name__ == "__main__":
    download_missing()
