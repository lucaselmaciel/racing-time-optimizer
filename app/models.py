from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from engine.vehicle import DEFAULT_WIDTH

from app.db import Base


class Track(Base):
    """Pista: center line crua (lista de [x, y, w_right, w_left]) em metros."""

    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    points: Mapped[list] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    trajectories: Mapped[list["Trajectory"]] = relationship(back_populates="track", cascade="all, delete-orphan")


class Vehicle(Base):
    """Setup de veículo com envelope GG constante (unidades SI)."""

    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    mass: Mapped[float] = mapped_column(Float)
    power: Mapped[float] = mapped_column(Float)
    a_accel_max: Mapped[float] = mapped_column(Float)
    a_brake_max: Mapped[float] = mapped_column(Float)
    a_lat_max: Mapped[float] = mapped_column(Float)
    cd_a: Mapped[float] = mapped_column(Float, default=0.0)
    cl_a: Mapped[float] = mapped_column(Float, default=0.0)
    crr: Mapped[float] = mapped_column(Float, default=0.0)
    v_max: Mapped[float] = mapped_column(Float, default=100.0)
    a_brake_cap: Mapped[float | None] = mapped_column(Float, default=None)
    width: Mapped[float] = mapped_column(Float, default=DEFAULT_WIDTH)
    kerb_use: Mapped[float] = mapped_column(Float, default=0.0)
    # A asa que o carro tinha antes de receber a ideal de uma pista. Nulas: a dele mesmo.
    base_cl_a: Mapped[float | None] = mapped_column(Float, default=None)
    base_cd_a: Mapped[float | None] = mapped_column(Float, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Trajectory(Base):
    """Traçado salvo pelo usuário: pontos de controle [{s, alpha}] sobre uma pista."""

    __tablename__ = "trajectories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"))
    control_points: Mapped[list] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    track: Mapped[Track] = relationship(back_populates="trajectories")
