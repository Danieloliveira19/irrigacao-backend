from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    ForeignKey,
    DateTime,
)
from sqlalchemy.sql import func

from app.database.base import Base


class UserPlant(Base):
    __tablename__ = "user_plants"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    catalog_id = Column(
        Integer,
        ForeignKey("plant_catalog.id"),
        nullable=True,
    )

    plant_id = Column(
        Integer,
        ForeignKey("plants.id"),
        nullable=True,
    )

    # Setor de irrigação (opcional)
    zone_id = Column(
        Integer,
        ForeignKey("irrigation_zones.id"),
        nullable=True,
        index=True,
    )

    # Nome personalizado
    nickname = Column(String, nullable=True)

    # Observações
    notes = Column(String, nullable=True)

    # Quantidade de plantas
    quantity = Column(Integer, default=1)

    # Área cultivada
    area_m2 = Column(Float, nullable=True)

    # Fase atual
    stage = Column(String, nullable=False)

    # Datas
    planted_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )