"""
Equipamentos instalados na propriedade (ESP32, bomba, válvula, hidrômetro).

Por enquanto é só cadastro; a comunicação com o hardware (e com o
simulador) entra na próxima fase.
"""

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.sql import func

from app.database.base import Base


class Device(Base):
    __tablename__ = "devices"

    id = Column(Integer, primary_key=True, index=True)
    property_id = Column(
        Integer, ForeignKey("properties.id"), nullable=False, index=True
    )
    zone_id = Column(
        Integer, ForeignKey("irrigation_zones.id"), nullable=True, index=True
    )

    name = Column(String, nullable=False)

    # CONTROLLER / SENSOR_NODE / PUMP / VALVE / FLOW_METER
    device_type = Column(String, nullable=False)

    # Identificador físico (MAC, número de série). Único no sistema.
    serial = Column(String, nullable=True, unique=True)

    # ONLINE / OFFLINE / MAINTENANCE
    status = Column(String, nullable=False, default="OFFLINE")

    firmware_version = Column(String, nullable=True)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)

    # Equipamento virtual da fazenda simulada (nunca é hardware real)
    simulated = Column(Boolean, nullable=False, default=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
