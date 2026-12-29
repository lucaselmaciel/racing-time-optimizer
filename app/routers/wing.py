from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import schemas, services
from app.db import get_db
from app.routers.common import find_track_and_vehicle

router = APIRouter(prefix="/api/wing", tags=["wing"])


@router.post("", response_model=list[schemas.WingLap])
def compute_wing_laps(payload: schemas.VehicleOnTrack, db: Session = Depends(get_db)):
    track_row, vehicle = find_track_and_vehicle(payload, db)
    try:
        return services.compute_wing_laps(track_row, vehicle, payload.surface)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
