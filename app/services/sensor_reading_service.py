from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.device import Device
from app.models.sensor import SensorReading
from app.models.user_plant import UserPlant
from app.repositories.sensor_reading_repository import SensorReadingRepository
from app.schemas.farm import SensorValueIn
from app.schemas.sensor import SensorReadingIn
from app.services.irrigation_engine import evaluate_user_plant


class SensorReadingService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = SensorReadingRepository(db)

    def create_reading(
        self,
        user_id: int,
        user_plant_id: int,
        payload: SensorReadingIn,
    ) -> dict:

        # 1. Validar planta do usuário
        up = (
            self.db.query(UserPlant)
            .filter(
                UserPlant.id == user_plant_id,
                UserPlant.user_id == user_id,
            )
            .first()
        )

        if not up:
            raise HTTPException(status_code=404, detail="Planta não encontrada")

        # 2. Salvar leitura (a faixa 0-100 já é validada no schema)
        reading = self.repository.create(
            SensorReading(
                user_plant_id=user_plant_id,
                humidity=payload.current_moisture_percent,
                rain_mm=payload.rain_mm,
                temperature_c=payload.temperature_c,
            )
        )

        # 3. Avaliar com o mesmo motor de irrigação usado em /engine/run
        decision = evaluate_user_plant(self.db, up, rule_source="sensor")

        return {
            "reading_id": reading.id,
            "user_id": user_id,
            **decision,
        }


    def create_for_sensor(
        self,
        sensor,
        payload: SensorValueIn,
        at: datetime | None = None,
        simulated: bool = False,
    ) -> dict:
        """
        Leitura enviada por um sensor cadastrado (é o caminho que o
        simulador e o ESP32 vão usar).

        `at` e `simulated` são só para a fazenda virtual (horário da
        simulação e marca de dado simulado); o ESP32 não manda esses campos.
        """
        values = {
            "SOIL_MOISTURE": payload.moisture_percent,
            "SOIL_MULTI": payload.moisture_percent,
            "RAIN": payload.rain_mm,
            "TEMPERATURE": payload.temperature_c,
            "FLOW": payload.flow_liters,
        }
        main_value = values.get(sensor.sensor_type)
        if main_value is None:
            field = {
                "SOIL_MOISTURE": "moisture_percent",
                "SOIL_MULTI": "moisture_percent",
                "RAIN": "rain_mm",
                "TEMPERATURE": "temperature_c",
                "FLOW": "flow_liters",
            }[sensor.sensor_type]
            raise HTTPException(
                status_code=422,
                detail=f"Sensor {sensor.sensor_type} precisa do campo {field}",
            )
        if not sensor.enabled:
            raise HTTPException(status_code=409, detail="Sensor desativado")

        is_soil = sensor.sensor_type in ("SOIL_MOISTURE", "SOIL_MULTI")

        reading = self.repository.create(
            SensorReading(
                sensor_id=sensor.id,
                user_plant_id=sensor.user_plant_id if is_soil else None,
                humidity=payload.moisture_percent if is_soil else None,
                rain_mm=payload.rain_mm,
                temperature_c=payload.temperature_c,
                flow_liters=payload.flow_liters,
                simulated=simulated,
                **({"created_at": at} if at is not None else {}),
            )
        )

        now = at or datetime.now(timezone.utc)
        sensor.last_value = main_value
        sensor.last_reading_at = now
        if sensor.device_id:
            device = self.db.get(Device, sensor.device_id)
            if device:
                device.last_seen_at = now
                device.status = "ONLINE"
        self.db.commit()

        result = {
            "reading_id": reading.id,
            "sensor_id": sensor.id,
            "sensor_type": sensor.sensor_type,
            "value": main_value,
            "decision": None,
        }

        # Umidade nova: o motor avalia a planta na hora
        if is_soil and sensor.user_plant_id:
            up = self.db.get(UserPlant, sensor.user_plant_id)
            if up:
                result["decision"] = evaluate_user_plant(
                    self.db, up, now=at, rule_source="sensor", simulated=simulated
                )
        return result
