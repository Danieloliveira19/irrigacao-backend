from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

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

from app.services.user_plant_service import UserPlantService


router = APIRouter(
    prefix="/users/{user_id}/plants",
    tags=["User Plants"],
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