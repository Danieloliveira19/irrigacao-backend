from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.deps import get_db

from app.models.plant_stage_template import PlantStageTemplate

from app.schemas.plant_stage_template import (
    PlantStageTemplateOut,
)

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
    return (
        db.query(PlantStageTemplate)
        .filter(
            PlantStageTemplate.plant_catalog_id == catalog_id
        )
        .all()
    )