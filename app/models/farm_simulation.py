"""
Fazenda virtual: simulação que roda DENTRO do Irriva.

Os sensores virtuais mandam leituras pelo mesmo caminho do ESP32
(SensorReadingService.create_for_sensor), o motor de irrigação decide como
faria com o hardware real e a "válvula virtual" executa a irrigação no solo
simulado. Tudo que nasce daqui fica com simulated = true.

Nunca comanda equipamento físico: só roda numa propriedade sem nenhum
dispositivo com número de série.
"""

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.sql import func

from app.database.base import Base


class FarmSimulation(Base):
    __tablename__ = "farm_simulations"

    id = Column(Integer, primary_key=True, index=True)
    property_id = Column(
        Integer, ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    # RUNNING / STOPPED
    status = Column(String, nullable=False, default="RUNNING")
    started_at = Column(DateTime(timezone=True), nullable=False)
    # Até onde a simulação já calculou (avança junto com o relógio real)
    sim_time = Column(DateTime(timezone=True), nullable=False)
    # Umidade de cada setor, irrigações em andamento e o que estava ligado antes
    state = Column(JSON, nullable=False, default=dict)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
