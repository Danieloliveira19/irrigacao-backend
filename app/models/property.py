"""
Propriedade rural (sítio, chácara, fazenda) de um usuário.

Uma propriedade tem setores de irrigação, dispositivos e sensores.
Latitude e longitude são usadas na previsão do tempo (Open-Meteo).
"""

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.base import Base


class Property(Base):
    __tablename__ = "properties"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    name = Column(String, nullable=False)
    city = Column(String, nullable=True)
    state = Column(String(2), nullable=True)

    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)

    area_ha = Column(Float, nullable=True)
    timezone = Column(String, nullable=False, default="America/Sao_Paulo")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Fazenda virtual desta propriedade (se houver)
    simulation = relationship("FarmSimulation", uselist=False, viewonly=True)

    @property
    def simulation_status(self) -> str | None:
        return self.simulation.status if self.simulation is not None else None
