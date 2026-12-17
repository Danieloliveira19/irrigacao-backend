"""
Regras de negócio de propriedades, setores, dispositivos e sensores.

Tudo é filtrado pelo usuário logado: um usuário nunca enxerga nem altera
dados de outro (sempre 404, para não revelar que o id existe).
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.device import Device
from app.models.irrigation_zone import IrrigationZone
from app.models.plant_catalog import PlantCatalog
from app.models.plant_stage_template import PlantStageTemplate
from app.models.property import Property
from app.models.sensor import Sensor, SensorReading
from app.models.user_plant import UserPlant
from app.repositories.irrigation_rule_repository import IrrigationRuleRepository
from app.services import agronomy


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _not_found(what: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{what} não encontrado(a)")


def validate_soil_and_system(soil_type: str | None, irrigation_system: str | None):
    try:
        if soil_type is not None:
            agronomy.get_soil(soil_type)
        if irrigation_system is not None:
            agronomy.get_system(irrigation_system)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class FarmService:

    def __init__(self, db: Session, user_id: int):
        self.db = db
        self.user_id = user_id

    # ======================================================
    # Busca com verificação de dono
    # ======================================================

    def get_property(self, property_id: int) -> Property:
        prop = (
            self.db.query(Property)
            .filter(Property.id == property_id, Property.user_id == self.user_id)
            .first()
        )
        if not prop:
            raise _not_found("Propriedade")
        return prop

    def get_zone(self, zone_id: int) -> IrrigationZone:
        zone = (
            self.db.query(IrrigationZone)
            .join(Property, Property.id == IrrigationZone.property_id)
            .filter(IrrigationZone.id == zone_id, Property.user_id == self.user_id)
            .first()
        )
        if not zone:
            raise _not_found("Setor")
        return zone

    def get_device(self, device_id: int) -> Device:
        device = (
            self.db.query(Device)
            .join(Property, Property.id == Device.property_id)
            .filter(Device.id == device_id, Property.user_id == self.user_id)
            .first()
        )
        if not device:
            raise _not_found("Dispositivo")
        return device

    def get_sensor(self, sensor_id: int) -> Sensor:
        sensor = (
            self.db.query(Sensor)
            .join(Property, Property.id == Sensor.property_id)
            .filter(Sensor.id == sensor_id, Property.user_id == self.user_id)
            .first()
        )
        if not sensor:
            raise _not_found("Sensor")
        return sensor

    def get_user_plant(self, user_plant_id: int) -> UserPlant:
        up = (
            self.db.query(UserPlant)
            .filter(UserPlant.id == user_plant_id, UserPlant.user_id == self.user_id)
            .first()
        )
        if not up:
            raise _not_found("Planta")
        return up

    def _check_zone_in_property(self, zone_id: int | None, property_id: int):
        if zone_id is None:
            return
        zone = self.get_zone(zone_id)
        if zone.property_id != property_id:
            raise HTTPException(
                status_code=400, detail="O setor não pertence a esta propriedade"
            )

    def _check_device_in_property(self, device_id: int | None, property_id: int):
        if device_id is None:
            return
        device = self.get_device(device_id)
        if device.property_id != property_id:
            raise HTTPException(
                status_code=400,
                detail="O dispositivo não pertence a esta propriedade",
            )

    def _save(self, obj):
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    # ======================================================
    # Propriedades
    # ======================================================

    def list_properties(self) -> list[Property]:
        return (
            self.db.query(Property)
            .filter(Property.user_id == self.user_id)
            .order_by(Property.id)
            .all()
        )

    def create_property(self, data: dict) -> Property:
        return self._save(Property(user_id=self.user_id, **data))

    def update_property(self, property_id: int, data: dict) -> Property:
        prop = self.get_property(property_id)
        for key, value in data.items():
            setattr(prop, key, value)
        return self._save(prop)

    def delete_property(self, property_id: int) -> None:
        prop = self.get_property(property_id)
        has_children = any(
            self.db.query(model.id).filter(model.property_id == prop.id).first()
            for model in (IrrigationZone, Device, Sensor)
        )
        if has_children:
            raise HTTPException(
                status_code=409,
                detail="Remova os setores, dispositivos e sensores antes de "
                "excluir a propriedade",
            )
        from app.models.weather_forecast import WeatherForecast

        from app.models.farm_simulation import FarmSimulation

        self.db.query(WeatherForecast).filter(
            WeatherForecast.property_id == prop.id
        ).delete()
        self.db.query(FarmSimulation).filter(
            FarmSimulation.property_id == prop.id
        ).delete()
        self.db.delete(prop)
        self.db.commit()

    # ======================================================
    # Setores
    # ======================================================

    def zone_out(self, zone: IrrigationZone) -> dict:
        count = (
            self.db.query(func.count(UserPlant.id))
            .filter(UserPlant.zone_id == zone.id)
            .scalar()
        )
        data = {c.name: getattr(zone, c.name) for c in zone.__table__.columns}
        data["plants_count"] = count or 0
        return data

    def list_zones(self, property_id: int) -> list[IrrigationZone]:
        self.get_property(property_id)
        return (
            self.db.query(IrrigationZone)
            .filter(IrrigationZone.property_id == property_id)
            .order_by(IrrigationZone.id)
            .all()
        )

    def create_zone(self, property_id: int, data: dict) -> IrrigationZone:
        self.get_property(property_id)
        data["soil_type"] = data["soil_type"].upper()
        data["irrigation_system"] = data["irrigation_system"].upper()
        validate_soil_and_system(data["soil_type"], data["irrigation_system"])
        return self._save(IrrigationZone(property_id=property_id, **data))

    def update_zone(self, zone_id: int, data: dict) -> IrrigationZone:
        zone = self.get_zone(zone_id)
        for key in ("soil_type", "irrigation_system"):
            if data.get(key):
                data[key] = data[key].upper()
        validate_soil_and_system(data.get("soil_type"), data.get("irrigation_system"))

        for key, value in data.items():
            setattr(zone, key, value)
        zone = self._save(zone)

        # Solo/sistema mudaram: recalcula as regras das plantas do setor
        if {"soil_type", "irrigation_system"} & data.keys():
            for up in self.db.query(UserPlant).filter(UserPlant.zone_id == zone.id):
                self.recompute_rule(up, zone)
            self.db.commit()
        return zone

    def delete_zone(self, zone_id: int) -> None:
        zone = self.get_zone(zone_id)
        if self.db.query(UserPlant.id).filter(UserPlant.zone_id == zone.id).first():
            raise HTTPException(
                status_code=409,
                detail="Mova ou remova as plantas do setor antes de excluí-lo",
            )
        for model in (Device, Sensor):
            self.db.query(model).filter(model.zone_id == zone.id).update(
                {model.zone_id: None}
            )
        self.db.delete(zone)
        self.db.commit()

    # ======================================================
    # Planta <-> setor
    # ======================================================

    def recompute_rule(self, up: UserPlant, zone: IrrigationZone | None) -> None:
        """
        Recalcula a regra de uma planta do catálogo com o solo e o sistema
        do setor. Plantas personalizadas mantêm a regra manual.
        """
        if not up.catalog_id:
            return

        from app.services.user_plant_service import UserPlantService

        template = (
            self.db.query(PlantStageTemplate)
            .filter(
                PlantStageTemplate.plant_catalog_id == up.catalog_id,
                PlantStageTemplate.stage == up.stage,
            )
            .first()
        )
        if not template:
            return

        catalog = self.db.get(PlantCatalog, up.catalog_id)
        rules = IrrigationRuleRepository(self.db)
        rule = rules.get_by_user_plant_id(up.id)
        if rule is None:
            return

        computed = UserPlantService._compute(
            template,
            catalog,
            zone.soil_type if zone else rule.soil_type,
            zone.irrigation_system if zone else rule.irrigation_system,
            up.area_m2,
        )
        UserPlantService._apply_template(rule, template, computed)
        self.db.add(rule)

    def assign_zone(self, user_plant_id: int, zone_id: int | None) -> UserPlant:
        up = self.get_user_plant(user_plant_id)
        zone = self.get_zone(zone_id) if zone_id is not None else None

        up.zone_id = zone.id if zone else None
        if zone:
            self.recompute_rule(up, zone)

        # Sensores de umidade da planta acompanham o setor
        if zone:
            self.db.query(Sensor).filter(Sensor.user_plant_id == up.id).update(
                {Sensor.zone_id: zone.id, Sensor.property_id: zone.property_id}
            )
        return self._save(up)

    # ======================================================
    # Dispositivos
    # ======================================================

    def list_devices(self, property_id: int) -> list[Device]:
        self.get_property(property_id)
        return (
            self.db.query(Device)
            .filter(Device.property_id == property_id)
            .order_by(Device.id)
            .all()
        )

    def _check_serial(self, serial: str | None, device_id: int | None = None):
        if not serial:
            return
        q = self.db.query(Device.id).filter(Device.serial == serial)
        if device_id is not None:
            q = q.filter(Device.id != device_id)
        if q.first():
            raise HTTPException(status_code=409, detail="Número de série já cadastrado")

    def create_device(self, property_id: int, data: dict) -> Device:
        self.get_property(property_id)
        self._check_zone_in_property(data.get("zone_id"), property_id)
        self._check_serial(data.get("serial"))
        return self._save(Device(property_id=property_id, **data))

    def update_device(self, device_id: int, data: dict) -> Device:
        device = self.get_device(device_id)
        if "zone_id" in data:
            self._check_zone_in_property(data["zone_id"], device.property_id)
        if "serial" in data:
            self._check_serial(data["serial"], device.id)
        for key, value in data.items():
            setattr(device, key, value)
        return self._save(device)

    def delete_device(self, device_id: int) -> None:
        device = self.get_device(device_id)
        self.db.query(Sensor).filter(Sensor.device_id == device.id).update(
            {Sensor.device_id: None}
        )
        self.db.delete(device)
        self.db.commit()

    # ======================================================
    # Sensores
    # ======================================================

    def list_sensors(self, property_id: int) -> list[Sensor]:
        self.get_property(property_id)
        return (
            self.db.query(Sensor)
            .filter(Sensor.property_id == property_id)
            .order_by(Sensor.id)
            .all()
        )

    def _check_sensor_links(self, data: dict, property_id: int, sensor_type: str):
        self._check_zone_in_property(data.get("zone_id"), property_id)
        self._check_device_in_property(data.get("device_id"), property_id)

        if data.get("user_plant_id") is not None:
            up = self.get_user_plant(data["user_plant_id"])
            if up.zone_id is not None:
                zone = self.get_zone(up.zone_id)
                if zone.property_id != property_id:
                    raise HTTPException(
                        status_code=400,
                        detail="A planta está em um setor de outra propriedade",
                    )
                if data.get("zone_id") is None:
                    data["zone_id"] = up.zone_id

        if sensor_type in ("SOIL_MOISTURE", "SOIL_MULTI") and not data.get(
            "user_plant_id"
        ):
            raise HTTPException(
                status_code=400,
                detail="Sensor de umidade precisa estar ligado a uma planta "
                "(user_plant_id)",
            )

    def create_sensor(self, property_id: int, data: dict) -> Sensor:
        self.get_property(property_id)
        self._check_sensor_links(data, property_id, data["sensor_type"])
        return self._save(Sensor(property_id=property_id, **data))

    def update_sensor(self, sensor_id: int, data: dict) -> Sensor:
        sensor = self.get_sensor(sensor_id)
        merged = {
            "zone_id": sensor.zone_id,
            "device_id": sensor.device_id,
            "user_plant_id": sensor.user_plant_id,
            **data,
        }
        self._check_sensor_links(merged, sensor.property_id, sensor.sensor_type)
        for key, value in data.items():
            setattr(sensor, key, value)
        return self._save(sensor)

    def delete_sensor(self, sensor_id: int) -> None:
        sensor = self.get_sensor(sensor_id)
        # Mantém o histórico de leituras, só desliga o vínculo
        self.db.query(SensorReading).filter(
            SensorReading.sensor_id == sensor.id
        ).update({SensorReading.sensor_id: None})
        self.db.delete(sensor)
        self.db.commit()

    def list_readings(self, sensor_id: int, limit: int = 100) -> list[SensorReading]:
        self.get_sensor(sensor_id)
        return (
            self.db.query(SensorReading)
            .filter(SensorReading.sensor_id == sensor_id)
            .order_by(SensorReading.id.desc())
            .limit(limit)
            .all()
        )
