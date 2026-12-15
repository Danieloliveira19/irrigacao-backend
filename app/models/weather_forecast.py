"""
Previsão do tempo diária por propriedade (cache da Open-Meteo).
"""

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from app.database.base import Base


class WeatherForecast(Base):
    __tablename__ = "weather_forecasts"
    __table_args__ = (
        UniqueConstraint("property_id", "forecast_date", name="uq_forecast_day"),
    )

    id = Column(Integer, primary_key=True, index=True)
    property_id = Column(
        Integer, ForeignKey("properties.id"), nullable=False, index=True
    )
    forecast_date = Column(Date, nullable=False)

    precipitation_mm = Column(Float, nullable=True)
    precipitation_probability = Column(Float, nullable=True)
    et0_mm = Column(Float, nullable=True)
    temp_max_c = Column(Float, nullable=True)
    temp_min_c = Column(Float, nullable=True)

    fetched_at = Column(DateTime(timezone=True), server_default=func.now())
