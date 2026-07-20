from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.deps import get_db
from app.schemas.plant_catalog import CatalogPlantOut
from app.services.catalog_service import CatalogService
from app.services.stage_service import StageService

router = APIRouter(
    prefix="/plants/catalog",
    tags=["Plant Catalog"],
)


@router.get(
    "/",
    response_model=list[CatalogPlantOut],
)
def list_catalog(
    db: Session = Depends(get_db),
):
    return CatalogService(db).list_catalog()


@router.post(
    "/seed",
    response_model=dict,
)
def seed_catalog(
    db: Session = Depends(get_db),
):
    return CatalogService(db).seed_catalog()


@router.post(
    "/seed-stages",
    response_model=dict,
)
def seed_stages(
    db: Session = Depends(get_db),
):
    return StageService(db).seed_stages()