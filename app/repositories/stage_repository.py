from sqlalchemy.orm import Session

from app.models.plant_stage_template import PlantStageTemplate


class StageRepository:

    def __init__(self, db: Session):
        self.db = db

    def count(self):
        return (
            self.db.query(PlantStageTemplate)
            .count()
        )

    def get_by_catalog_id(self, catalog_id: int):
        return (
            self.db.query(PlantStageTemplate)
            .filter(
                PlantStageTemplate.plant_catalog_id == catalog_id
            )
            .order_by(PlantStageTemplate.stage_order, PlantStageTemplate.id)
            .all()
        )

    def create_many(self, stages: list[PlantStageTemplate]):
        self.db.add_all(stages)
        self.db.commit()