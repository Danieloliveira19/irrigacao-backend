"""
Schemas de propriedades, setores, dispositivos e sensores.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DeviceType = Literal["CONTROLLER", "SENSOR_NODE", "PUMP", "VALVE", "FLOW_METER"]
DeviceStatus = Literal["ONLINE", "OFFLINE", "MAINTENANCE"]
SensorType = Literal["SOIL_MOISTURE", "RAIN", "SOIL_MULTI", "TEMPERATURE", "FLOW"]


# ---------------- Propriedade ----------------

class PropertyIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    city: str | None = None
    state: str | None = Field(default=None, min_length=2, max_length=2)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    area_ha: float | None = Field(default=None, gt=0)
    timezone: str = "America/Sao_Paulo"


class PropertyPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    city: str | None = None
    state: str | None = Field(default=None, min_length=2, max_length=2)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    area_ha: float | None = Field(default=None, gt=0)
    timezone: str | None = None


class PropertyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    city: str | None = None
    state: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    area_ha: float | None = None
    timezone: str
    # Fazenda virtual: RUNNING / STOPPED, ou None sem simulação
    simulation_status: str | None = None
    created_at: datetime | None = None


# ---------------- Setor ----------------

class ZoneIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    soil_type: str = "MEDIO"
    irrigation_system: str = "DRIP"
    flow_rate_lpm: float | None = Field(default=None, gt=0)
    area_m2: float | None = Field(default=None, gt=0)
    enabled: bool = True


class ZonePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    soil_type: str | None = None
    irrigation_system: str | None = None
    flow_rate_lpm: float | None = Field(default=None, gt=0)
    area_m2: float | None = Field(default=None, gt=0)
    enabled: bool | None = None


class ZoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    property_id: int
    name: str
    soil_type: str
    irrigation_system: str
    flow_rate_lpm: float | None = None
    area_m2: float | None = None
    enabled: bool
    plants_count: int = 0
    created_at: datetime | None = None


class AssignZoneIn(BaseModel):
    # None tira a planta do setor
    zone_id: int | None


# ---------------- Dispositivo ----------------

class DeviceIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    device_type: DeviceType
    zone_id: int | None = None
    serial: str | None = Field(default=None, max_length=64)
    firmware_version: str | None = None


class DevicePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    zone_id: int | None = None
    serial: str | None = Field(default=None, max_length=64)
    status: DeviceStatus | None = None
    firmware_version: str | None = None


class DeviceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    property_id: int
    zone_id: int | None = None
    name: str
    device_type: str
    serial: str | None = None
    status: str
    firmware_version: str | None = None
    last_seen_at: datetime | None = None
    simulated: bool = False
    created_at: datetime | None = None


# ---------------- Sensor ----------------

class SensorIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    sensor_type: SensorType
    zone_id: int | None = None
    user_plant_id: int | None = None
    device_id: int | None = None


class SensorPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    zone_id: int | None = None
    user_plant_id: int | None = None
    device_id: int | None = None
    enabled: bool | None = None


class SensorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    property_id: int
    zone_id: int | None = None
    user_plant_id: int | None = None
    device_id: int | None = None
    name: str
    sensor_type: str
    enabled: bool
    last_value: float | None = None
    last_reading_at: datetime | None = None
    simulated: bool = False
    created_at: datetime | None = None


class SensorValueIn(BaseModel):
    """
    Leitura enviada por um sensor cadastrado. Envie o campo do tipo do sensor:
    - SOIL_MOISTURE / SOIL_MULTI: moisture_percent (e opcionalmente temperature_c)
    - RAIN: rain_mm
    - TEMPERATURE: temperature_c
    - FLOW: flow_liters
    """

    moisture_percent: float | None = Field(default=None, ge=0, le=100)
    rain_mm: float | None = Field(default=None, ge=0)
    temperature_c: float | None = Field(default=None, ge=-30, le=70)
    flow_liters: float | None = Field(default=None, ge=0)


class SensorReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sensor_id: int | None = None
    user_plant_id: int | None = None
    humidity: float | None = None
    rain_mm: float | None = None
    temperature_c: float | None = None
    flow_liters: float | None = None
    simulated: bool = False
    created_at: datetime


# ---------------- Clima ----------------

class ForecastDayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    forecast_date: date
    precipitation_mm: float | None = None
    precipitation_probability: float | None = None
    et0_mm: float | None = None
    temp_max_c: float | None = None
    temp_min_c: float | None = None


class WeatherOut(BaseModel):
    property_id: int
    source: str = "open-meteo"
    fetched_at: datetime | None = None
    stale: bool = False
    error: str | None = None
    days: list[ForecastDayOut]
