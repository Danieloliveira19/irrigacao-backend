import json
from pathlib import Path
from sqlalchemy.orm import Session
from app.models.plant_catalog import PlantCatalog
from app.repositories.catalog_repository import CatalogRepository


class CatalogService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = CatalogRepository(db)

    def list_catalog(self):
        return self.repository.get_all()

    def seed_catalog(self):

        if self.repository.count() > 0:
            return {
                "ok": True,
                "message": "Catalog already seeded",
            }

        json_path = (
            Path(__file__)
            .resolve()
            .parent.parent
            / "data"
            / "plant_catalog.json"
        )

        with open(json_path, "r", encoding="utf-8") as file:
            plants = json.load(file)

        items = []

        for plant in plants:
            items.append(
                PlantCatalog(
                    name=plant["name"],
                    scientific_name=plant.get("scientific_name"),
                    category=plant.get("category"),
                    description=plant.get("description"),
                    water_requirement=plant.get("water_requirement"),
                    image_url=plant.get("image_url"),
                    default_threshold_percent=plant["default_threshold_percent"],
                    default_duration_minutes=plant["default_duration_minutes"],
                    default_volume_liters=plant["default_volume_liters"],
                )
            )

        self.repository.create_many(items)

        return {
            "ok": True,
            "seeded": len(items),
        }