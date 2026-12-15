from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_path_user
from app.database.deps import get_db
from app.models.irrigation_event import IrrigationEvent
from app.models.user import User
from app.models.user_plant import UserPlant
from app.schemas.irrigation_event import IrrigationEventOut

router = APIRouter(prefix="/events", tags=["Irrigation Events"])


@router.get("/me", response_model=list[IrrigationEventOut])
def list_my_events(
    limit: int = Query(200, ge=1, le=2000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Eventos do usuário logado, do mais recente para o mais antigo.
    """
    return (
        db.query(IrrigationEvent)
        .filter(IrrigationEvent.user_id == current_user.id)
        .order_by(desc(IrrigationEvent.id))
        .limit(limit)
        .all()
    )


@router.get(
    "/user/{user_id}",
    response_model=list[IrrigationEventOut],
    dependencies=[Depends(require_path_user)],
)
def list_user_events(user_id: int, db: Session = Depends(get_db)):
    return (
        db.query(IrrigationEvent)
        .filter(IrrigationEvent.user_id == user_id)
        .order_by(desc(IrrigationEvent.id))
        .all()
    )


@router.get("/plant/{user_plant_id}", response_model=list[IrrigationEventOut])
def list_plant_events(
    user_plant_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owns = (
        db.query(UserPlant.id)
        .filter(UserPlant.id == user_plant_id, UserPlant.user_id == current_user.id)
        .first()
    )
    if not owns:
        raise HTTPException(status_code=404, detail="Planta não encontrada")

    return (
        db.query(IrrigationEvent)
        .filter(IrrigationEvent.user_plant_id == user_plant_id)
        .order_by(desc(IrrigationEvent.id))
        .all()
    )
