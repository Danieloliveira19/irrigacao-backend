from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.user_plant import UserPlant
from app.models.sensor import SensorReading
from app.models.irrigation_rule import IrrigationRule
from app.models.irrigation_event import IrrigationEvent

from app.repositories.sensor_reading_repository import SensorReadingRepository

from app.schemas.sensor import SensorReadingIn


class SensorReadingService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = SensorReadingRepository(db)

    def create_reading(
        self,
        user_id: int,
        user_plant_id: int,
        payload: SensorReadingIn,
    ):

        # =========================
        # 1. Validar planta do usuário
        # =========================

        up = (
            self.db.query(UserPlant)
            .filter(
                UserPlant.id == user_plant_id,
                UserPlant.user_id == user_id,
            )
            .first()
        )

        if not up:
            raise HTTPException(
                status_code=404,
                detail="User plant not found",
            )

        # =========================
        # 2. Validar umidade
        # =========================

        if (
            payload.current_moisture_percent < 0
            or payload.current_moisture_percent > 100
        ):
            raise HTTPException(
                status_code=400,
                detail="Moisture must be between 0 and 100",
            )

        # =========================
        # 3. Salvar leitura do sensor
        # =========================

        reading = SensorReading(
            user_plant_id=user_plant_id,
            humidity=payload.current_moisture_percent,
        )

        reading = self.repository.create(reading)

        # =========================
        # 4. Buscar regra de irrigação
        # =========================

        rule = (
            self.db.query(IrrigationRule)
            .filter(
                IrrigationRule.user_plant_id == user_plant_id
            )
            .order_by(IrrigationRule.id.asc())
            .first()
        )

        # Valores padrão caso não exista regra
        threshold = rule.threshold_percent if rule else 30.0
        duration = rule.duration_minutes if rule else 20

        # =========================
        # 5. Decidir se precisa irrigar
        # =========================

        should_irrigate = (
            payload.current_moisture_percent <= threshold
        )

        # =========================
        # 6. Registrar evento
        # =========================

        event = IrrigationEvent(
            user_id=user_id,
            user_plant_id=user_plant_id,
            stage=up.stage,
            moisture_percent=payload.current_moisture_percent,
            threshold_percent=threshold,
            should_irrigate=1 if should_irrigate else 0,
            duration_minutes=duration if should_irrigate else None,
            rule_source="template",
            note="Umidade informada manualmente.",
        )

        self.db.add(event)
        self.db.commit()
        self.db.refresh(event)

        # =========================
        # 7. Retorno
        # =========================

        return {
            "user_id": user_id,
            "user_plant_id": user_plant_id,
            "stage": up.stage,
            "moisture_percent": payload.current_moisture_percent,
            "threshold_percent": threshold,
            "should_irrigate": should_irrigate,
            "duration_minutes": (
                duration if should_irrigate else 0
            ),
            "rule_source": "template",
            "note": "Umidade informada manualmente.",
        }