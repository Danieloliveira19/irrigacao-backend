from fastapi import APIRouter, Depends, HTTPException, Query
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
    soil_type: str | None = Query(None, description="ARENOSO, MEDIO ou ARGILOSO"),
    irrigation_system: str | None = Query(
        None, description="DRIP, MICRO_SPRINKLER, SPRINKLER, FURROW ou MANUAL"
    ),
    area_m2: float | None = Query(None, gt=0),
    db: Session = Depends(get_db),
):
    """
    Lista as fases de uma planta do catálogo com a regra de irrigação
    calculada para o solo e o sistema informados.
    """
    try:
        return StageService(db).get_catalog_stages(
            catalog_id,
            soil_type=soil_type,
            irrigation_system=irrigation_system,
            area_m2=area_m2,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
