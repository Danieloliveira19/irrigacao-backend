from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import require_path_user
from app.database.deps import get_db

from app.schemas.user_plant import (
    UserPlantOut,
    AddFromCatalogIn,
    AddCustomPlantIn,
    UpdateStageIn,
)

from app.schemas.user_plant_read import (
    UserPlantRead,
)

from app.schemas.farm import AssignZoneIn
from app.services.farm_service import FarmService
from app.services.user_plant_service import UserPlantService


router = APIRouter(
    prefix="/users/{user_id}/plants",
    tags=["User Plants"],
    dependencies=[Depends(require_path_user)],
)


@router.get(
    "/",
    response_model=list[UserPlantRead],
)
def list_user_plants(
    user_id: int,
    db: Session = Depends(get_db),
):
    """
    Lista todas as plantas cadastradas pelo usuário.
    """
    service = UserPlantService(db)
    return service.list_user_plants(user_id)


@router.post(
    "/from-catalog",
    response_model=UserPlantOut,
)
def add_from_catalog(
    user_id: int,
    payload: AddFromCatalogIn,
    db: Session = Depends(get_db),
):
    """
    Adiciona uma planta existente do catálogo ao usuário.
    """
    service = UserPlantService(db)
    return service.add_from_catalog(
        user_id,
        payload,
    )


@router.post(
    "/custom",
    response_model=UserPlantOut,
)
def add_custom(
    user_id: int,
    payload: AddCustomPlantIn,
    db: Session = Depends(get_db),
):
    """
    Cria uma planta personalizada.
    """
    service = UserPlantService(db)
    return service.add_custom(
        user_id,
        payload,
    )


@router.put(
    "/{user_plant_id}/stage",
    response_model=UserPlantOut,
)
def update_stage(
    user_id: int,
    user_plant_id: int,
    payload: UpdateStageIn,
    db: Session = Depends(get_db),
):
    """
    Atualiza a fase de desenvolvimento da planta.
    """
    service = UserPlantService(db)
    return service.update_stage(
        user_id,
        user_plant_id,
        payload,
    )

@router.put(
    "/{user_plant_id}/zone",
    response_model=UserPlantOut,
)
def assign_zone(
    user_id: int,
    user_plant_id: int,
    payload: AssignZoneIn,
    db: Session = Depends(get_db),
):
    """
    Coloca a planta em um setor (ou tira, com zone_id = null).
    Plantas do catálogo têm a regra recalculada com o solo e o sistema
    do setor.
    """
    return FarmService(db, user_id).assign_zone(user_plant_id, payload.zone_id)


@router.delete(
    "/{user_plant_id}",
    status_code=204,
)
def delete_user_plant(
    user_id: int,
    user_plant_id: int,
    db: Session = Depends(get_db),
):
    """
    Remove a planta do usuário junto com a regra, as leituras e o
    histórico dela. Sensores ligados a ela ficam sem planta e desativados.
    """
    UserPlantService(db).delete(user_id, user_plant_id)
