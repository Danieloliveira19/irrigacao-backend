from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.deps import get_db
from app.models.user import User
from app.schemas.report import WaterReportOut
from app.services.farm_service import FarmService
from app.services.water_report_service import WaterReportService

router = APIRouter(prefix="/reports", tags=["Relatórios"])


@router.get("/water", response_model=WaterReportOut)
def water_report(
    start: date | None = None,
    end: date | None = None,
    group_by: Literal["day", "plant", "zone", "property"] = "day",
    property_id: int | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Consumo de água das irrigações realizadas. Padrão: últimos 30 dias,
    agrupado por dia (horário de Brasília).
    """
    if start and end and start > end:
        raise HTTPException(status_code=400, detail="start deve ser antes de end")
    if property_id is not None:
        FarmService(db, current_user.id).get_property(property_id)
    return WaterReportService(db, current_user.id).report(
        start=start, end=end, group_by=group_by, property_id=property_id
    )
