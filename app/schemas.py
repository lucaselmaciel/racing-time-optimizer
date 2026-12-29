from typing import Literal

from pydantic import BaseModel, Field

from engine.vehicle import DEFAULT_WIDTH, KERB_WIDTH

# Condição do asfalto: seco, úmido (pneu intermediário) ou molhado (pneu de chuva).
Surface = Literal["dry", "damp", "wet"]


class ControlPoint(BaseModel):
    s: float = Field(description="posição na center line em metros")
    alpha: float = Field(description="offset lateral em metros (positivo = direita)")


class TrackSummary(BaseModel):
    id: int
    name: str
    length: float


class LapTrace(BaseModel):
    """Uma volta amostrada, para desenhar e comparar."""

    lap_time: float
    length: float
    x: list[float]
    y: list[float]
    s: list[float]
    v: list[float]
    # Posição na linha central (m) e tempo desde a largada (s): permitem comparar duas
    # voltas no mesmo ponto da pista.
    station: list[float]
    time: list[float]


class PoleLap(LapTrace):
    season: int


class OfficialSectors(BaseModel):
    season: int
    pole: list[float] = Field(description="tempo de cada setor na volta da pole, em segundos")


class RaceFacts(BaseModel):
    """De onde a estratégia de corrida parte: medido na F1, ou a média das pistas quando não foi."""

    laps: int
    pit_loss: float = Field(description="quanto uma parada custa a mais que seguir na pista (s)")
    wear: dict[str, float] = Field(description="quanto o pneu piora a cada volta (s), por temporada; vazio se não foi medido")
    typical_wear: float


class TrackDetail(BaseModel):
    id: int
    name: str
    length: float
    altitude: float = Field(description="metros acima do nível do mar")
    air_ratio: float = Field(description="densidade do ar dividida pela do nível do mar")
    grip: float | None = Field(description="quanto o asfalto multiplica o grip dos carros; nulo se não foi medido")
    surface_grip: dict[Surface, float] = Field(description="quanto do grip da pista seca sobra em cada condição")
    # Center line reamostrada para render: listas paralelas.
    x: list[float]
    y: list[float]
    s: list[float]
    w_right: list[float]
    w_left: list[float]
    normal_x: list[float]
    normal_y: list[float]
    # Zebra em cada borda: de 0 (sem) a 1 (com).
    kerb_right: list[float]
    kerb_left: list[float]
    # Onde começa cada um dos três setores (m). O primeiro pode começar no fim da volta e
    # passar pelo início do mapa.
    sector_starts: list[float]
    official_sectors: OfficialSectors | None = Field(description="nulo quando as divisas são estimadas")
    pole_lap: PoleLap | None = Field(description="volta real da pole; nula se não foi baixada")
    race: RaceFacts


class VehicleIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    mass: float = Field(gt=0)
    power: float = Field(gt=0, description="W")
    a_accel_max: float = Field(gt=0)
    a_brake_max: float = Field(gt=0)
    a_lat_max: float = Field(gt=0)
    cd_a: float = Field(default=0.0, ge=0)
    cl_a: float = Field(default=0.0, description="m²; negativo = sustentação")
    crr: float = Field(default=0.0, ge=0)
    v_max: float = Field(default=100.0, gt=0, description="m/s")
    a_brake_cap: float | None = Field(default=None, gt=0, description="teto da freada, sem o arrasto (m/s²)")
    width: float = Field(default=DEFAULT_WIDTH, gt=0, le=4, description="largura do carro (m); ele fica inteiro na pista")
    kerb_use: float = Field(default=0.0, ge=0, le=KERB_WIDTH, description="quanto pode passar da borda onde há zebra (m)")

    model_config = {"allow_inf_nan": False}


class SavedVehicleIn(VehicleIn):
    # De onde a asa ideal é contada: sem isso, ela mudaria cada vez que o carro fosse salvo com ela.
    base_cl_a: float | None = Field(default=None, description="Cl·A antes da asa ideal; nulo: o do próprio veículo")
    base_cd_a: float | None = Field(default=None, ge=0, description="Cd·A antes da asa ideal; nulo: o do próprio veículo")


class VehicleOut(BaseModel):
    # Sem os limites de VehicleIn: um veículo antigo fora deles ainda precisa ser listado.
    id: int
    name: str
    mass: float
    power: float
    a_accel_max: float
    a_brake_max: float
    a_lat_max: float
    cd_a: float
    cl_a: float
    crr: float
    v_max: float
    a_brake_cap: float | None
    width: float
    kerb_use: float
    base_cl_a: float | None
    base_cd_a: float | None
    original: bool = Field(default=False, description="veio com o projeto: não pode ser alterado nem excluído")

    model_config = {"from_attributes": True}


class VehicleOnTrack(BaseModel):
    track_id: int
    # Ou referencia um veículo salvo, ou envia os parâmetros inline (para o
    # painel reativo da UI, que recalcula sem persistir).
    vehicle_id: int | None = None
    vehicle: VehicleIn | None = None
    surface: Surface = "dry"


class LapRequest(VehicleOnTrack):
    control_points: list[ControlPoint] = Field(min_length=3)
    n_samples: int = Field(default=600, ge=100, le=3000)


class LapResponse(LapTrace):
    v_grip: list[float]


class Gain(BaseModel):
    """Efeito de melhorar só um parâmetro do veículo."""

    field: str
    step: float = Field(description="quanto o parâmetro muda, na unidade dele em VehicleIn")
    lap_delta: float = Field(description="quanto a volta muda (s); negativo: mais rápida")

    model_config = {"from_attributes": True}


class WingLap(BaseModel):
    """A volta com uma das asas testadas, no melhor traçado para ela."""

    cl_a: float
    cd_a: float
    lap_time: float

    model_config = {"from_attributes": True}


class OptimizeRequest(VehicleOnTrack):
    n_ctrl: int = Field(default=96, ge=12, le=300, description="máximo de pontos de controle")


class OptimizeResponse(BaseModel):
    control_points: list[ControlPoint]
    lap: LapResponse


class TrajectoryIn(BaseModel):
    name: str = Field(max_length=100)
    track_id: int
    control_points: list[ControlPoint] = Field(min_length=3)


class TrajectoryOut(TrajectoryIn):
    id: int

    model_config = {"from_attributes": True}
