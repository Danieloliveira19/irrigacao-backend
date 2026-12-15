from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.deps import get_db
from app.schemas.plant_catalog import CatalogOptionsOut, CatalogPlantOut
from app.services import agronomy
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


@router.get(
    "/options",
    response_model=CatalogOptionsOut,
)
def catalog_options():
    """
    Tipos de solo e sistemas de irrigação aceitos no cálculo das regras.
    """
    return {
        "soil_types": list(agronomy.soil_types().values()),
        "irrigation_systems": list(agronomy.irrigation_systems().values()),
        "default_soil_type": agronomy.DEFAULT_SOIL_TYPE,
        "default_irrigation_system": agronomy.DEFAULT_IRRIGATION_SYSTEM,
    }


@router.post(
    "/seed",
    response_model=dict,
    dependencies=[Depends(get_current_user)],
)
def seed_catalog(
    db: Session = Depends(get_db),
):
    """
    Cria ou atualiza as culturas a partir de app/data/plant_catalog.json.
    Pode rodar quantas vezes quiser.
    """
    return CatalogService(db).seed_catalog()


@router.post(
    "/seed-stages",
    response_model=dict,
    dependencies=[Depends(get_current_user)],
)
def seed_stages(
    db: Session = Depends(get_db),
):
    """
    Cria, atualiza ou remove fases a partir de app/data/stage_templates.json.
    Pode rodar quantas vezes quiser.
    """
    return StageService(db).seed_stages()
