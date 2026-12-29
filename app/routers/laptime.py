from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import schemas, services
from app.db import get_db
from app.routers.common import find_track_and_vehicle

router = APIRouter(prefix="/api/laptime", tags=["laptime"])


@router.post("", response_model=schemas.LapResponse)
def compute_laptime(payload: schemas.LapRequest, db: Session = Depends(get_db)):
    track_row, vehicle = find_track_and_vehicle(payload, db)
    vehicle = services.on_track(vehicle, track_row, payload.surface)
    track = services.get_engine_track(track_row)
    try:
        raceline, result = services.compute_lap(
            track, vehicle, payload.control_points, n_samples=payload.n_samples
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    return services.lap_response(raceline, result)
