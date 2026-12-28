from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.db import get_db
from app.seed import VEHICLES

router = APIRouter(prefix="/api/vehicles", tags=["vehicles"])

# O seed regrava estes veículos, e as comparações com a pole usam um deles.
_ORIGINALS = {vehicle["name"] for vehicle in VEHICLES}


def _to_out(row: models.Vehicle) -> schemas.VehicleOut:
    vehicle = schemas.VehicleOut.model_validate(row)
    vehicle.original = row.name in _ORIGINALS
    return vehicle


def _find(vehicle_id: int, db: Session) -> models.Vehicle:
    row = db.get(models.Vehicle, vehicle_id)
    if row is None:
        raise HTTPException(404, "veículo não encontrado")
    return row


def _find_editable(vehicle_id: int, db: Session) -> models.Vehicle:
    row = _find(vehicle_id, db)
    if row.name in _ORIGINALS:
        raise HTTPException(403, "este veículo veio com o projeto e não pode ser alterado: salve com outro nome")
    return row


def _commit_unique_name(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "já existe um veículo com esse nome")


@router.get("", response_model=list[schemas.VehicleOut])
def list_vehicles(db: Session = Depends(get_db)):
    return [_to_out(row) for row in db.scalars(select(models.Vehicle).order_by(models.Vehicle.name)).all()]


@router.get("/{vehicle_id}", response_model=schemas.VehicleOut)
def get_vehicle(vehicle_id: int, db: Session = Depends(get_db)):
    return _to_out(_find(vehicle_id, db))


@router.post("", response_model=schemas.VehicleOut, status_code=201)
def create_vehicle(payload: schemas.SavedVehicleIn, db: Session = Depends(get_db)):
    row = models.Vehicle(**payload.model_dump())
    db.add(row)
    _commit_unique_name(db)
    return _to_out(row)


@router.put("/{vehicle_id}", response_model=schemas.VehicleOut)
def update_vehicle(vehicle_id: int, payload: schemas.SavedVehicleIn, db: Session = Depends(get_db)):
    row = _find_editable(vehicle_id, db)
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    _commit_unique_name(db)
    return _to_out(row)


@router.delete("/{vehicle_id}", status_code=204)
def delete_vehicle(vehicle_id: int, db: Session = Depends(get_db)):
    db.delete(_find_editable(vehicle_id, db))
    db.commit()
