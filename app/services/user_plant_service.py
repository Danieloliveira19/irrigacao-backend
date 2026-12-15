from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.user_plant import UserPlant
from app.models.plant_catalog import PlantCatalog
from app.models.plant import Plant
from app.models.plant_stage_template import PlantStageTemplate
from app.models.irrigation_rule import IrrigationRule

from app.repositories.user_plant_repository import UserPlantRepository
from app.repositories.irrigation_rule_repository import IrrigationRuleRepository
from app.repositories.irrigation_event_repository import IrrigationEventRepository

from app.schemas.user_plant import (
    AddFromCatalogIn,
    AddCustomPlantIn,
    UpdateStageIn,
)

from app.schemas.user_plant_read import UserPlantRead

from app.services import agronomy


def default_stop_percent(threshold_percent: float) -> float:
    """
    Trava de "solo já úmido": 20 pontos acima do limiar de irrigação
    (máximo 95%).
    """
    return min(float(threshold_percent) + 20.0, 95.0)


class UserPlantService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = UserPlantRepository(db)
        self.rule_repository = IrrigationRuleRepository(db)
        self.event_repository = IrrigationEventRepository(db)

    def list_user_plants(self, user_id: int):

        user_plants = self.repository.get_by_user_id(user_id)

        result = []

        for up in user_plants:

            catalog = None
            custom = None

            if up.catalog_id:
                catalog = (
                    self.db.query(PlantCatalog)
                    .filter(PlantCatalog.id == up.catalog_id)
                    .first()
                )

            elif up.plant_id:
                custom = (
                    self.db.query(Plant)
                    .filter(Plant.id == up.plant_id)
                    .first()
                )

            stage = None

            if catalog:
                stage = (
                    self.db.query(PlantStageTemplate)
                    .filter(
                        PlantStageTemplate.plant_catalog_id == catalog.id,
                        PlantStageTemplate.stage == up.stage,
                    )
                    .first()
                )

            rule = self.rule_repository.get_by_user_plant_id(up.id)

            last_event = self.event_repository.get_last_by_user_plant_id(up.id)

            plant = catalog if catalog else custom

            result.append(
                UserPlantRead(
                    user_plant_id=up.id,
                    user_id=up.user_id,
                    catalog_id=up.catalog_id,
                    plant_id=up.plant_id,
                    zone_id=up.zone_id,
                    plant_name=plant.name if plant else "Planta",
                    scientific_name=getattr(plant, "scientific_name", None),
                    category=getattr(plant, "category", None),
                    description=getattr(plant, "description", None),
                    water_requirement=getattr(plant, "water_requirement", None),
                    image_url=getattr(plant, "image_url", None),
                    nickname=up.nickname,
                    notes=up.notes,
                    quantity=up.quantity,
                    area_m2=up.area_m2,
                    stage=up.stage,
                    stage_description=stage.description if stage else None,
                    threshold_percent=rule.threshold_percent if rule else None,
                    duration_minutes=rule.duration_minutes if rule else None,
                    min_interval_minutes=rule.min_interval_minutes if rule else None,
                    recommended_volume_liters=(
                        rule.volume_liters
                        if rule and rule.volume_liters is not None
                        else (stage.recommended_volume_liters if stage else None)
                    ),
                    target_percent=rule.moisture_stop_percent if rule else None,
                    soil_type=rule.soil_type if rule else None,
                    irrigation_system=rule.irrigation_system if rule else None,
                    kc=stage.kc if stage else None,
                    sensitivity=stage.sensitivity if stage else None,
                    status="OK",
                    last_irrigation_at=(
                        last_event.created_at
                        if last_event
                        else None
                    ),
                    next_irrigation_prediction=None,
                    planted_at=up.planted_at,
                    created_at=up.created_at,
                )
            )

        return result

    def add_from_catalog(
        self,
        user_id: int,
        payload: AddFromCatalogIn,
    ):

        cat = (
            self.db.query(PlantCatalog)
            .filter(PlantCatalog.id == payload.catalog_id)
            .first()
        )

        if not cat:
            raise HTTPException(
                status_code=404,
                detail="Planta do catálogo não encontrada",
            )

        stage_template = (
            self.db.query(PlantStageTemplate)
            .filter(
                PlantStageTemplate.plant_catalog_id == cat.id,
                PlantStageTemplate.stage == payload.stage,
            )
            .first()
        )

        if not stage_template:
            raise HTTPException(
                status_code=400,
                detail="Fase inválida para esta planta",
            )

        zone = self._zone_for(user_id, payload.zone_id)

        # Valida solo/sistema antes de gravar a planta.
        # Sem solo/sistema informados, usa os do setor (se houver).
        computed = self._compute(
            stage_template,
            cat,
            payload.soil_type or (zone.soil_type if zone else None),
            payload.irrigation_system or (zone.irrigation_system if zone else None),
            payload.area_m2,
        )

        up = UserPlant(
            user_id=user_id,
            catalog_id=cat.id,
            zone_id=zone.id if zone else None,
            stage=payload.stage,
            nickname=payload.nickname,
            notes=payload.notes,
            quantity=payload.quantity,
            area_m2=payload.area_m2,
            planted_at=payload.planted_at,
        )

        up = self.repository.create(up)

        rule = IrrigationRule(user_plant_id=up.id, enabled=True)
        self._apply_template(rule, stage_template, computed)
        self.rule_repository.create(rule)

        return up

    def _zone_for(self, user_id: int, zone_id: int | None):
        if zone_id is None:
            return None
        from app.services.farm_service import FarmService

        return FarmService(self.db, user_id).get_zone(zone_id)

    @staticmethod
    def _compute(
        template: PlantStageTemplate,
        catalog: PlantCatalog | None,
        soil_type: str | None,
        irrigation_system: str | None,
        area_m2: float | None,
    ) -> dict | None:
        """
        Calcula a regra da fase para o solo e o sistema escolhidos.
        Retorna None para templates antigos sem dados agronômicos.
        """
        if template.threshold_ad_percent is None:
            return None
        try:
            return agronomy.compute_for_template(
                template,
                catalog,
                soil_type=soil_type,
                irrigation_system=irrigation_system,
                area_m2=area_m2,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @staticmethod
    def _apply_template(
        rule: IrrigationRule,
        template: PlantStageTemplate,
        computed: dict | None,
    ) -> IrrigationRule:
        rule.stage = template.stage
        rule.min_interval_minutes = template.min_interval_minutes

        if computed is None:
            # Template antigo (sem base agronômica)
            rule.threshold_percent = template.threshold_percent
            rule.duration_minutes = template.duration_minutes
            rule.moisture_stop_percent = default_stop_percent(
                template.threshold_percent
            )
            return rule

        rule.threshold_percent = computed["threshold_percent"]
        rule.threshold_ad_percent = computed["threshold_ad_percent"]
        rule.duration_minutes = computed["duration_minutes"]
        rule.min_interval_minutes = computed["min_interval_minutes"]
        # Trava = alvo da irrigação (capacidade de campo no % do sensor)
        rule.moisture_stop_percent = computed["target_percent"]
        rule.volume_liters = computed["volume_liters"]
        rule.soil_type = computed["soil_type"]
        rule.irrigation_system = computed["irrigation_system"]
        return rule

    def add_custom(
        self,
        user_id: int,
        payload: AddCustomPlantIn,
    ):

        zone = self._zone_for(user_id, payload.zone_id)

        plant = Plant(
            name=payload.name,
            scientific_name=payload.scientific_name,
            category=payload.category,
            description=payload.description,
            water_requirement=payload.water_requirement,
            image_url=payload.image_url,
            default_threshold_percent=payload.default_threshold_percent,
            default_duration_minutes=payload.default_duration_minutes,
            default_volume_liters=payload.default_volume_liters,
        )

        self.db.add(plant)
        self.db.commit()
        self.db.refresh(plant)

        up = UserPlant(
            user_id=user_id,
            plant_id=plant.id,
            zone_id=zone.id if zone else None,
            stage=payload.stage,
            nickname=payload.nickname,
            notes=payload.notes,
            quantity=payload.quantity,
            area_m2=payload.area_m2,
            planted_at=payload.planted_at,
        )

        up = self.repository.create(up)

        rule = IrrigationRule(
            user_plant_id=up.id,
            stage=payload.stage,
            threshold_percent=plant.default_threshold_percent,
            duration_minutes=plant.default_duration_minutes,
            min_interval_minutes=60,
            moisture_stop_percent=default_stop_percent(
                plant.default_threshold_percent
            ),
            enabled=True,
        )

        self.rule_repository.create(rule)

        return up

    def update_stage(
        self,
        user_id: int,
        user_plant_id: int,
        payload: UpdateStageIn,
    ):

        up = self.repository.get_by_id(
            user_plant_id,
            user_id,
        )

        if not up:
            raise HTTPException(
                status_code=404,
                detail="User plant not found",
            )

        # Plantas do catálogo: a fase precisa existir nos templates e a
        # regra de irrigação passa a usar os valores da nova fase.
        if up.catalog_id:
            template = (
                self.db.query(PlantStageTemplate)
                .filter(
                    PlantStageTemplate.plant_catalog_id == up.catalog_id,
                    PlantStageTemplate.stage == payload.stage,
                )
                .first()
            )

            if not template:
                raise HTTPException(
                    status_code=400,
                    detail="Fase inválida para esta planta",
                )

            catalog = (
                self.db.query(PlantCatalog)
                .filter(PlantCatalog.id == up.catalog_id)
                .first()
            )

            rule = self.rule_repository.get_by_user_plant_id(up.id)

            # Mantém o solo e o sistema que a planta já usa
            computed = self._compute(
                template,
                catalog,
                rule.soil_type if rule else None,
                rule.irrigation_system if rule else None,
                up.area_m2,
            )

            if rule is None:
                rule = IrrigationRule(user_plant_id=up.id, enabled=True)

            self._apply_template(rule, template, computed)
            self.db.add(rule)

        up.stage = payload.stage

        return self.repository.update(up)

    def delete(self, user_id: int, user_plant_id: int) -> None:
        """
        Remove a planta, a regra, as leituras e o histórico de irrigação.
        Sensores ligados à planta ficam sem planta e desativados.
        """
        from app.models.irrigation_event import IrrigationEvent
        from app.models.sensor import Sensor, SensorReading

        up = self.repository.get_by_id(user_plant_id, user_id)
        if not up:
            raise HTTPException(status_code=404, detail="Planta não encontrada")

        for sensor in self.db.query(Sensor).filter(Sensor.user_plant_id == up.id):
            sensor.user_plant_id = None
            sensor.enabled = False

        self.db.query(SensorReading).filter(
            SensorReading.user_plant_id == up.id
        ).delete(synchronize_session=False)
        self.db.query(IrrigationEvent).filter(
            IrrigationEvent.user_plant_id == up.id
        ).delete(synchronize_session=False)
        self.db.query(IrrigationRule).filter(
            IrrigationRule.user_plant_id == up.id
        ).delete(synchronize_session=False)

        self.db.delete(up)
        self.db.commit()
