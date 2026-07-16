from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.models.user_plant import UserPlant
from app.models.plant_catalog import PlantCatalog
from app.models.plant import Plant
from app.models.plant_stage_template import PlantStageTemplate
from app.models.irrigation_rule import IrrigationRule
from app.models.irrigation_event import IrrigationEvent
from app.schemas.user_plant import (
    AddFromCatalogIn,
    AddCustomPlantIn,
    UpdateStageIn,
)
from app.schemas.user_plant_read import UserPlantRead


class UserPlantService:

    def __init__(self, db: Session):
        self.db = db

    def list_user_plants(self, user_id: int):

        user_plants = (
            self.db.query(UserPlant)
            .filter(UserPlant.user_id == user_id)
            .all()
        )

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

            rule = (
                self.db.query(IrrigationRule)
                .filter(IrrigationRule.user_plant_id == up.id)
                .first()
            )

            last_event = (
                self.db.query(IrrigationEvent)
                .filter(IrrigationEvent.user_plant_id == up.id)
                .order_by(IrrigationEvent.created_at.desc())
                .first()
            )

            plant = catalog if catalog else custom

            result.append(
                UserPlantRead(
                    user_plant_id=up.id,
                    user_id=up.user_id,
                    catalog_id=up.catalog_id,
                    plant_id=up.plant_id,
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
                        stage.recommended_volume_liters
                        if stage
                        else None
                    ),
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

        up = UserPlant(
            user_id=user_id,
            catalog_id=cat.id,
            stage=payload.stage,
        )

        self.db.add(up)
        self.db.commit()
        self.db.refresh(up)

        rule = IrrigationRule(
            user_plant_id=up.id,
            stage=stage_template.stage,
            threshold_percent=stage_template.threshold_percent,
            duration_minutes=stage_template.duration_minutes,
            min_interval_minutes=stage_template.min_interval_minutes,
            enabled=True,
        )

        self.db.add(rule)
        self.db.commit()

        return up

    def add_custom(
        self,
        user_id: int,
        payload: AddCustomPlantIn,
    ):

        plant = Plant(
            name=payload.name,
            default_threshold_percent=payload.default_threshold_percent,
            default_duration_minutes=payload.default_duration_minutes,
        )

        self.db.add(plant)
        self.db.commit()
        self.db.refresh(plant)

        up = UserPlant(
            user_id=user_id,
            plant_id=plant.id,
            stage="DEVELOPMENT",
        )

        self.db.add(up)
        self.db.commit()
        self.db.refresh(up)

        rule = IrrigationRule(
            user_plant_id=up.id,
            stage="DEVELOPMENT",
            threshold_percent=plant.default_threshold_percent,
            duration_minutes=plant.default_duration_minutes,
            min_interval_minutes=60,
            enabled=True,
        )

        self.db.add(rule)
        self.db.commit()

        return up

    def update_stage(
        self,
        user_id: int,
        user_plant_id: int,
        payload: UpdateStageIn,
    ):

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

        up.stage = payload.stage

        self.db.commit()
        self.db.refresh(up)

        return up