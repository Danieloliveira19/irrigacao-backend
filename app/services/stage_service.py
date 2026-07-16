from sqlalchemy.orm import Session

from app.models.plant_stage_template import PlantStageTemplate


class StageService:

    def __init__(self, db: Session):
        self.db = db

    def get_catalog_stages(self, catalog_id: int):
        """
        Retorna todas as fases cadastradas
        para uma planta do catálogo.
        """

        return (
            self.db.query(PlantStageTemplate)
            .filter(
                PlantStageTemplate.plant_catalog_id == catalog_id
            )
            .order_by(PlantStageTemplate.id)
            .all()
        )