import json
from pathlib import Path

from sqlalchemy.orm import Session

from app.models.plant_catalog import PlantCatalog
from app.models.plant_stage_template import PlantStageTemplate
from app.repositories.stage_repository import StageRepository


class StageService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = StageRepository(db)

    def get_catalog_stages(self, catalog_id: int):
        return self.repository.get_by_catalog_id(catalog_id)

    def seed_stages(self):

        if self.repository.count() > 0:
            return {
                "ok": True,
                "message": "Stages already seeded",
            }

        json_path = (
            Path(__file__)
            .resolve()
            .parent.parent
            / "data"
            / "plant_stage_templates.json"
        )

        with open(json_path, "r", encoding="utf-8") as file:
            stages_data = json.load(file)

        plants = self.db.query(PlantCatalog).all()

        plant_map = {plant.name: plant.id for plant in plants}

        items = []

        for stage in stages_data:

            plant_name = stage["plant"]

            if plant_name not in plant_map:
                continue

            items.append(
                PlantStageTemplate(
                    plant_catalog_id=plant_map[plant_name],
                    stage=stage["stage"],
                    description=stage["description"],
                    threshold_percent=stage["threshold_percent"],
                    duration_minutes=stage["duration_minutes"],
                    min_interval_minutes=stage["min_interval_minutes"],
                    recommended_volume_liters=stage[
                        "recommended_volume_liters"
                    ],
                )
            )

        self.repository.create_many(items)

        return {
            "ok": True,
            "seeded": len(items),
        }