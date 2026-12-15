from pydantic import BaseModel, Field


class SensorReadingIn(BaseModel):
    # Umidade do solo em % (0 a 100)
    current_moisture_percent: float = Field(ge=0, le=100)

    # Opcionais: chuva acumulada (mm) e temperatura (°C) no momento da leitura
    rain_mm: float | None = Field(default=None, ge=0)
    temperature_c: float | None = Field(default=None, ge=-30, le=70)
