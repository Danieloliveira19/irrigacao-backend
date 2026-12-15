from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.deps import get_db
from app.models.irrigation_rule import IrrigationRule
from app.models.user import User
from app.models.user_plant import UserPlant
from app.schemas.irrigation_rule import IrrigationRuleOut, IrrigationRulePatchIn

router = APIRouter(prefix="/rules", tags=["Irrigation Rules"])


def _owned_user_plant(db: Session, user_plant_id: int, user_id: int) -> UserPlant:
    up = (
        db.query(UserPlant)
        .filter(UserPlant.id == user_plant_id, UserPlant.user_id == user_id)
        .first()
    )
    if not up:
        raise HTTPException(status_code=404, detail="Planta não encontrada")
    return up


@router.get("/user-plant/{user_plant_id}", response_model=list[IrrigationRuleOut])
def list_rules(
    user_plant_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _owned_user_plant(db, user_plant_id, current_user.id)
    return (
        db.query(IrrigationRule)
        .filter(IrrigationRule.user_plant_id == user_plant_id)
        .all()
    )


@router.patch("/{rule_id}", response_model=IrrigationRuleOut)
def patch_rule(
    rule_id: int,
    payload: IrrigationRulePatchIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = db.query(IrrigationRule).filter(IrrigationRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Regra não encontrada")

    _owned_user_plant(db, rule.user_plant_id, current_user.id)

    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(rule, k, v)

    db.commit()
    db.refresh(rule)
    return rule
