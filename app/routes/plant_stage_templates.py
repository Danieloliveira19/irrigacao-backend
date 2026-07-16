from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.deps import get_db

from app.schemas.plant_stage_template import (
    PlantStageTemplateOut,
)

from app.services.stage_service import StageService


router = APIRouter(
    prefix="/plants/stages",
    tags=["Plant Stages"],
)


@router.get(
    "/catalog/{catalog_id}",
    response_model=list[PlantStageTemplateOut],
)
def get_catalog_stages(
    catalog_id: int,
    db: Session = Depends(get_db),
):
    """
    Lista todas as fases de uma planta do catálogo.
    """

    return StageService(db).get_catalog_stages(catalog_id)