"""Cria as tabelas e popula os dados iniciais (pista + veículos + traçado padrão).

Uso: python -m app.seed
"""
from pathlib import Path

import numpy as np
from sqlalchemy import select, text

from engine.vehicle import DEFAULT_WIDTH

from app import models, services
from app.db import Base, SessionLocal, engine
from app.map_update import is_outdated, replace_map

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "tracks"

# Limites a_*_max são o grip MECÂNICO (baixa velocidade); o downforce (cl_a)
# multiplica o grip com a velocidade via GGV.
VEHICLES = [
    dict(
        name="Fórmula (alto grip)",
        mass=750.0,
        power=520_000.0,
        a_accel_max=13.0,
        a_brake_max=20.0,
        a_lat_max=17.0,
        cd_a=1.2,
        cl_a=3.5,
        crr=0.012,
        v_max=95.0,
        width=2.0,
    ),
    # Calibrada com as voltas da pole de 2025: ver docs/telemetria/calibracao.md.
    dict(
        name="Fórmula 1 2025",
        mass=808.0,
        power=483_000.0,
        a_accel_max=11.5,
        a_brake_max=18.9,
        a_brake_cap=41.0,
        a_lat_max=18.7,
        cd_a=0.928,
        cl_a=4.10,
        crr=0.012,
        v_max=100.0,
        width=2.0,
        kerb_use=1.0,
    ),
    dict(
        name="GT (grip moderado)",
        mass=1300.0,
        power=370_000.0,
        a_accel_max=9.0,
        a_brake_max=14.0,
        a_lat_max=13.0,
        cd_a=1.0,
        cl_a=1.2,
        crr=0.012,
        v_max=85.0,
        width=2.0,
    ),
    dict(
        name="IndyCar",
        mass=760.0,
        power=520_000.0,
        a_accel_max=12.0,
        a_brake_max=18.0,
        a_lat_max=15.0,
        cd_a=1.1,
        cl_a=3.0,
        crr=0.012,
        v_max=93.0,
        width=2.0,
    ),
    dict(
        name="Protótipo LMP (Hypercar)",
        mass=1030.0,
        power=500_000.0,
        a_accel_max=11.0,
        a_brake_max=18.0,
        a_lat_max=14.0,
        cd_a=1.0,
        cl_a=3.0,
        crr=0.012,
        v_max=92.0,
        width=2.0,
    ),
    dict(
        name="Fórmula E",
        mass=900.0,
        power=350_000.0,
        a_accel_max=10.0,
        a_brake_max=16.0,
        a_lat_max=13.0,
        cd_a=1.1,
        cl_a=1.5,
        crr=0.012,
        v_max=78.0,
        width=1.7,
    ),
    dict(
        name="Fórmula 4",
        mass=570.0,
        power=118_000.0,
        a_accel_max=7.0,
        a_brake_max=14.0,
        a_lat_max=13.0,
        cd_a=0.9,
        cl_a=1.0,
        crr=0.012,
        v_max=58.0,
        width=1.75,
    ),
    dict(
        name="Stock Car Brasil",
        mass=1250.0,
        power=245_000.0,
        a_accel_max=7.0,
        a_brake_max=12.0,
        a_lat_max=11.0,
        cd_a=0.9,
        cl_a=0.5,
        crr=0.013,
        v_max=75.0,
        width=1.95,
    ),
    dict(
        name="Turismo (TCR)",
        mass=1285.0,
        power=260_000.0,
        a_accel_max=6.5,
        a_brake_max=12.0,
        a_lat_max=11.0,
        cd_a=0.85,
        cl_a=0.4,
        crr=0.013,
        v_max=72.0,
        width=1.95,
    ),
    dict(
        name="MotoGP",
        mass=230.0,
        power=220_000.0,
        a_accel_max=9.0,
        a_brake_max=15.0,
        a_lat_max=15.0,
        cd_a=0.35,
        cl_a=0.1,
        crr=0.015,
        v_max=100.0,
        width=0.7,
    ),
    dict(
        name="Kart (racing)",
        mass=165.0,
        power=22_000.0,
        a_accel_max=8.0,
        a_brake_max=13.0,
        a_lat_max=18.0,
        cd_a=0.6,
        cl_a=0.0,
        crr=0.015,
        v_max=40.0,
        width=1.4,
    ),
    dict(
        name="Esportivo de rua",
        mass=1500.0,
        power=400_000.0,
        a_accel_max=8.0,
        a_brake_max=11.0,
        a_lat_max=11.0,
        cd_a=0.85,
        cl_a=0.3,
        crr=0.012,
        v_max=92.0,
        width=1.9,
    ),
    dict(
        name="Hatch esportivo de rua",
        mass=1400.0,
        power=180_000.0,
        a_accel_max=5.0,
        a_brake_max=10.0,
        a_lat_max=9.5,
        cd_a=0.75,
        cl_a=0.0,
        crr=0.013,
        v_max=69.0,
        width=1.8,
    ),
]


def migrate() -> None:
    """Migrações idempotentes para bancos criados antes de colunas novas."""
    with engine.begin() as conn:
        conn.execute(text(
            "ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS cl_a DOUBLE PRECISION NOT NULL DEFAULT 0"
        ))
        conn.execute(text(
            "ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS a_brake_cap DOUBLE PRECISION"
        ))
        conn.execute(text(
            f"ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS width DOUBLE PRECISION NOT NULL DEFAULT {DEFAULT_WIDTH}"
        ))
        conn.execute(text(
            "ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS kerb_use DOUBLE PRECISION NOT NULL DEFAULT 0"
        ))
        for column in ("base_cl_a", "base_cd_a"):
            conn.execute(text(f"ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS {column} DOUBLE PRECISION"))


def seed() -> None:
    Base.metadata.create_all(engine)
    migrate()
    db = SessionLocal()
    try:
        for csv_path in sorted(DATA_DIR.glob("*.csv")):
            name = csv_path.stem.replace("_", " ").title()
            data = np.genfromtxt(csv_path, delimiter=",", comments="#")
            known = db.scalar(select(models.Track).where(models.Track.name == name))
            if known is not None and is_outdated(known):
                backup = replace_map(db, known, data[:, :4].tolist())
                print(f"pista atualizada para o traçado de hoje: {name} (cópia do mapa e dos traçados de antes em {backup})")
                continue
            if known is not None:
                print(f"pista já existe: {name}")
                continue
            track_row = models.Track(name=name, points=data[:, :4].tolist())
            db.add(track_row)
            db.flush()
            print(f"pista criada: {name} ({len(data)} pontos)")

            # Traçado padrão: 24 pontos de controle na center line (alpha = 0).
            engine_track = services.get_engine_track(track_row)
            s_ctrl = np.linspace(0.0, engine_track.length, 24, endpoint=False)
            db.add(
                models.Trajectory(
                    name=f"{name} — center line",
                    track_id=track_row.id,
                    control_points=[{"s": float(s), "alpha": 0.0} for s in s_ctrl],
                )
            )

        for vehicle in VEHICLES:
            row = db.scalar(select(models.Vehicle).where(models.Vehicle.name == vehicle["name"]))
            if row is not None:
                # Mantém os veículos de referência alinhados ao modelo atual.
                for key, value in vehicle.items():
                    setattr(row, key, value)
                print(f"veículo atualizado: {vehicle['name']}")
            else:
                db.add(models.Vehicle(**vehicle))
                print(f"veículo criado: {vehicle['name']}")

        db.commit()
        print("seed concluído.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
