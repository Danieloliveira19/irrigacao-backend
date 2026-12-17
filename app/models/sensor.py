from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.sql import func

from app.database.base import Base


class Sensor(Base):
    """
    Sensor cadastrado na propriedade.

    - SOIL_MOISTURE: umidade do solo, ligado a uma planta (user_plant_id)
    - RAIN: pluviômetro / sensor de chuva da propriedade ou do setor
    - SOIL_MULTI: sensor 7 em 1 (umidade, temperatura, EC, pH, NPK)
    - TEMPERATURE: temperatura do ar
    - FLOW: sensor de fluxo / hidrômetro
    """

    __tablename__ = "sensors"

    id = Column(Integer, primary_key=True, index=True)
    property_id = Column(
        Integer, ForeignKey("properties.id"), nullable=False, index=True
    )
    zone_id = Column(
        Integer, ForeignKey("irrigation_zones.id"), nullable=True, index=True
    )
    user_plant_id = Column(
        Integer, ForeignKey("user_plants.id"), nullable=True, index=True
    )
    device_id = Column(Integer, ForeignKey("devices.id"), nullable=True, index=True)

    name = Column(String, nullable=False)
    sensor_type = Column(String, nullable=False)

    enabled = Column(Boolean, nullable=False, default=True)

    last_value = Column(Float, nullable=True)
    last_reading_at = Column(DateTime(timezone=True), nullable=True)

    # Sensor virtual da fazenda simulada
    simulated = Column(Boolean, nullable=False, default=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())


class SensorReading(Base):
    """
    Uma leitura. Leituras de umidade são ligadas à planta (user_plant_id);
    leituras de chuva ficam só com o sensor (sensor_id).
    """

    __tablename__ = "sensor_readings"

    id = Column(Integer, primary_key=True, index=True)

    user_plant_id = Column(
        Integer, ForeignKey("user_plants.id"), nullable=True, index=True
    )
    sensor_id = Column(Integer, ForeignKey("sensors.id"), nullable=True, index=True)

    # Umidade do solo (%)
    humidity = Column(Float, nullable=True)

    # Chuva acumulada desde a leitura anterior (mm)
    rain_mm = Column(Float, nullable=True)

    # Temperatura (°C)
    temperature_c = Column(Float, nullable=True)

    # Vazão/volume (sensor de fluxo), litros
    flow_liters = Column(Float, nullable=True)

    # Leitura gerada pela fazenda virtual (não é medição real)
    simulated = Column(Boolean, nullable=False, default=False)

    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
