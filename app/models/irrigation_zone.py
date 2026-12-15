"""
Setor de irrigação: uma área da propriedade irrigada por uma mesma
válvula/linha. Guarda o tipo de solo, o sistema de irrigação e a vazão,
que entram no cálculo das regras e do consumo de água.
"""

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.sql import func

from app.database.base import Base


class IrrigationZone(Base):
    __tablename__ = "irrigation_zones"

    id = Column(Integer, primary_key=True, index=True)
    property_id = Column(
        Integer, ForeignKey("properties.id"), nullable=False, index=True
    )

    name = Column(String, nullable=False)

    # ARENOSO / MEDIO / ARGILOSO (app/data/soil_types.json)
    soil_type = Column(String, nullable=False, default="MEDIO")

    # DRIP / MICRO_SPRINKLER / SPRINKLER / FURROW / MANUAL
    # (app/data/irrigation_systems.json)
    irrigation_system = Column(String, nullable=False, default="DRIP")

    # Vazão do setor em litros por minuto (bomba/válvula aberta).
    # Usada para estimar o consumo enquanto não há sensor de fluxo.
    flow_rate_lpm = Column(Float, nullable=True)

    area_m2 = Column(Float, nullable=True)

    enabled = Column(Boolean, nullable=False, default=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
