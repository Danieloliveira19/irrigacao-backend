from sqlalchemy.orm import Session
from app.models.plant_catalog import PlantCatalog


class CatalogRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_all(self):
        return (
            self.db.query(PlantCatalog)
            .order_by(PlantCatalog.name)
            .all()
        )

    def count(self):
        return (
            self.db.query(PlantCatalog)
            .count()
        )

    def get_by_id(self, catalog_id: int):
        return (
            self.db.query(PlantCatalog)
            .filter(
                PlantCatalog.id == catalog_id
            )
            .first()
        )

    def get_by_name(self, name: str):
        return (
            self.db.query(PlantCatalog)
            .filter(
                PlantCatalog.name == name
            )
            .first()
        )

    def create(self, plant: PlantCatalog):
        self.db.add(plant)
        self.db.commit()
        self.db.refresh(plant)
        return plant

    def create_many(self, plants: list[PlantCatalog]):
        self.db.add_all(plants)
        self.db.commit()