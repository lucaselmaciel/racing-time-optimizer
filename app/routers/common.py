from fastapi import HTTPException
from sqlalchemy.orm import Session

from engine import Vehicle

from app import models, schemas, services


def find_track_and_vehicle(
    payload: schemas.LapRequest | schemas.OptimizeRequest, db: Session
) -> tuple[models.Track, Vehicle]:
    """A pista e o veículo do pedido, que vem salvo (`vehicle_id`) ou inteiro (`vehicle`)."""
    track_row = db.get(models.Track, payload.track_id)
    if track_row is None:
        raise HTTPException(404, "pista não encontrada")
    if payload.vehicle is not None:
        return track_row, Vehicle(**payload.vehicle.model_dump())
    if payload.vehicle_id is None:
        raise HTTPException(422, "informe vehicle_id ou vehicle")
    vehicle_row = db.get(models.Vehicle, payload.vehicle_id)
    if vehicle_row is None:
        raise HTTPException(404, "veículo não encontrado")
    return track_row, services.vehicle_from_row(vehicle_row)
