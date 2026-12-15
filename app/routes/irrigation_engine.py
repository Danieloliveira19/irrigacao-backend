from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.deps import get_db
from app.models.property import Property
from app.models.user import User
from app.services.irrigation_engine import run_engine_once
from app.services.weather_service import WeatherService


router = APIRouter(
    prefix="/engine",
    tags=["Irrigation Engine"],
)


@router.post("/run")
def run_engine(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Executa a engine de irrigação para as plantas do usuário logado e
    retorna um resumo (plants_evaluated, plants_irrigated, plants_blocked,
    blocked_breakdown, details, ran_at).
    """
    # Atualiza a previsão do tempo das propriedades (se estiver velha).
    # Falha na internet não impede a rodada: o motor usa o cache.
    weather = WeatherService(db)
    for prop in db.query(Property).filter(Property.user_id == current_user.id):
        weather.refresh_if_stale(prop)

    return run_engine_once(db, user_id=current_user.id)
