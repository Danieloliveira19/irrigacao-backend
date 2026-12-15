"""
Rotas de propriedades, setores, dispositivos, sensores e previsão do tempo.
Todas exigem login e só enxergam os dados do usuário logado.
"""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.deps import get_db
from app.models.user import User
from app.schemas.farm import (
    DeviceIn,
    DeviceOut,
    DevicePatch,
    PropertyIn,
    PropertyOut,
    PropertyPatch,
    SensorIn,
    SensorOut,
    SensorPatch,
    SensorReadingOut,
    SensorValueIn,
    WeatherOut,
    ZoneIn,
    ZoneOut,
    ZonePatch,
)
from app.services.farm_service import FarmService
from app.services.sensor_reading_service import SensorReadingService
from app.services.weather_service import WeatherService

router = APIRouter(tags=["Propriedades e setores"])


def farm(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FarmService:
    return FarmService(db, current_user.id)


# ---------------- Propriedades ----------------

@router.get("/properties", response_model=list[PropertyOut])
def list_properties(svc: FarmService = Depends(farm)):
    return svc.list_properties()


@router.post("/properties", response_model=PropertyOut, status_code=201)
def create_property(payload: PropertyIn, svc: FarmService = Depends(farm)):
    return svc.create_property(payload.model_dump())


@router.get("/properties/{property_id}", response_model=PropertyOut)
def get_property(property_id: int, svc: FarmService = Depends(farm)):
    return svc.get_property(property_id)


@router.patch("/properties/{property_id}", response_model=PropertyOut)
def update_property(
    property_id: int, payload: PropertyPatch, svc: FarmService = Depends(farm)
):
    return svc.update_property(property_id, payload.model_dump(exclude_unset=True))


@router.delete("/properties/{property_id}", status_code=204)
def delete_property(property_id: int, svc: FarmService = Depends(farm)):
    svc.delete_property(property_id)
    return Response(status_code=204)


# ---------------- Previsão do tempo ----------------

@router.get("/properties/{property_id}/weather", response_model=WeatherOut)
def get_weather(
    property_id: int,
    refresh: bool = False,
    svc: FarmService = Depends(farm),
):
    """
    Previsão de 7 dias (Open-Meteo). Usa o cache e só busca de novo quando
    ele está velho, ou quando refresh=true.
    """
    prop = svc.get_property(property_id)
    return WeatherService(svc.db).get_forecast(prop, force=refresh)


# ---------------- Setores ----------------

@router.get("/properties/{property_id}/zones", response_model=list[ZoneOut])
def list_zones(property_id: int, svc: FarmService = Depends(farm)):
    return [svc.zone_out(z) for z in svc.list_zones(property_id)]


@router.post(
    "/properties/{property_id}/zones", response_model=ZoneOut, status_code=201
)
def create_zone(property_id: int, payload: ZoneIn, svc: FarmService = Depends(farm)):
    return svc.zone_out(svc.create_zone(property_id, payload.model_dump()))


@router.get("/zones/{zone_id}", response_model=ZoneOut)
def get_zone(zone_id: int, svc: FarmService = Depends(farm)):
    return svc.zone_out(svc.get_zone(zone_id))


@router.patch("/zones/{zone_id}", response_model=ZoneOut)
def update_zone(zone_id: int, payload: ZonePatch, svc: FarmService = Depends(farm)):
    zone = svc.update_zone(zone_id, payload.model_dump(exclude_unset=True))
    return svc.zone_out(zone)


@router.delete("/zones/{zone_id}", status_code=204)
def delete_zone(zone_id: int, svc: FarmService = Depends(farm)):
    svc.delete_zone(zone_id)
    return Response(status_code=204)


# ---------------- Dispositivos ----------------

@router.get("/properties/{property_id}/devices", response_model=list[DeviceOut])
def list_devices(property_id: int, svc: FarmService = Depends(farm)):
    return svc.list_devices(property_id)


@router.post(
    "/properties/{property_id}/devices", response_model=DeviceOut, status_code=201
)
def create_device(
    property_id: int, payload: DeviceIn, svc: FarmService = Depends(farm)
):
    return svc.create_device(property_id, payload.model_dump())


@router.patch("/devices/{device_id}", response_model=DeviceOut)
def update_device(
    device_id: int, payload: DevicePatch, svc: FarmService = Depends(farm)
):
    return svc.update_device(device_id, payload.model_dump(exclude_unset=True))


@router.delete("/devices/{device_id}", status_code=204)
def delete_device(device_id: int, svc: FarmService = Depends(farm)):
    svc.delete_device(device_id)
    return Response(status_code=204)


# ---------------- Sensores ----------------

@router.get("/properties/{property_id}/sensors", response_model=list[SensorOut])
def list_sensors(property_id: int, svc: FarmService = Depends(farm)):
    return svc.list_sensors(property_id)


@router.post(
    "/properties/{property_id}/sensors", response_model=SensorOut, status_code=201
)
def create_sensor(
    property_id: int, payload: SensorIn, svc: FarmService = Depends(farm)
):
    return svc.create_sensor(property_id, payload.model_dump())


@router.patch("/sensors/{sensor_id}", response_model=SensorOut)
def update_sensor(
    sensor_id: int, payload: SensorPatch, svc: FarmService = Depends(farm)
):
    return svc.update_sensor(sensor_id, payload.model_dump(exclude_unset=True))


@router.delete("/sensors/{sensor_id}", status_code=204)
def delete_sensor(sensor_id: int, svc: FarmService = Depends(farm)):
    svc.delete_sensor(sensor_id)
    return Response(status_code=204)


@router.get("/sensors/{sensor_id}/readings", response_model=list[SensorReadingOut])
def list_sensor_readings(
    sensor_id: int,
    limit: int = Query(100, ge=1, le=1000),
    svc: FarmService = Depends(farm),
):
    return svc.list_readings(sensor_id, limit)


@router.post("/sensors/{sensor_id}/readings")
def create_sensor_reading(
    sensor_id: int, payload: SensorValueIn, svc: FarmService = Depends(farm)
):
    """
    Envia uma leitura do sensor. Leituras de umidade disparam a avaliação
    da planta no motor de irrigação (a decisão volta em "decision").
    """
    sensor = svc.get_sensor(sensor_id)
    return SensorReadingService(svc.db).create_for_sensor(sensor, payload)
