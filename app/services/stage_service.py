from sqlalchemy.orm import Session

from app.models.plant_catalog import PlantCatalog
from app.repositories.stage_repository import StageRepository
from app.services import agronomy
from app.services.catalog_service import CatalogService


class StageService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = StageRepository(db)

    def get_catalog_stages(
        self,
        catalog_id: int,
        soil_type: str | None = None,
        irrigation_system: str | None = None,
        area_m2: float | None = None,
    ) -> list[dict]:
        """
        Fases da planta com a regra calculada para o solo e o sistema
        informados (padrão: solo médio + sistema padrão da cultura).
        """
        catalog = (
            self.db.query(PlantCatalog)
            .filter(PlantCatalog.id == catalog_id)
            .first()
        )
        templates = self.repository.get_by_catalog_id(catalog_id)

        result = []
        for template in templates:
            data = {
                column.name: getattr(template, column.name)
                for column in template.__table__.columns
            }
            if template.threshold_ad_percent is not None:
                computed = agronomy.compute_for_template(
                    template,
                    catalog,
                    soil_type=soil_type,
                    irrigation_system=irrigation_system,
                    area_m2=area_m2,
                )
                data.update(
                    soil_type=computed["soil_type"],
                    irrigation_system=computed["irrigation_system"],
                    threshold_ad_percent=computed["threshold_ad_percent"],
                    threshold_percent=computed["threshold_percent"],
                    target_percent=computed["target_percent"],
                    duration_minutes=computed["duration_minutes"],
                    recommended_volume_liters=computed["volume_liters_per_m2"],
                    volume_liters=computed["volume_liters"],
                )
            result.append(data)

        return result

    def seed_stages(self):
        return CatalogService(self.db).sync_stages()
