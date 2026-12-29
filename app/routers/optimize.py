from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from engine import optimize_lap_time
from app import schemas, services
from app.db import get_db
from app.routers.common import find_track_and_vehicle

router = APIRouter(prefix="/api/optimize", tags=["optimize"])


@router.post("", response_model=schemas.OptimizeResponse)
def optimize_trajectory(payload: schemas.OptimizeRequest, db: Session = Depends(get_db)):
    track_row, vehicle = find_track_and_vehicle(payload, db)
    vehicle = services.on_track(vehicle, track_row, payload.surface)
    track = services.get_engine_track(track_row)
    s_ctrl, alphas = optimize_lap_time(track, vehicle, n_ctrl=payload.n_ctrl)
    control_points = [
        schemas.ControlPoint(s=float(s), alpha=float(a)) for s, a in zip(s_ctrl, alphas)
    ]
    raceline, result = services.compute_lap(track, vehicle, control_points)

    return schemas.OptimizeResponse(
        control_points=control_points,
        lap=services.lap_response(raceline, result),
    )
