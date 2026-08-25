from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.deps import get_db
from app.schemas.dashboard import DashboardOut
from app.services.dashboard_service import DashboardService


router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
)


@router.get(
    "/user/{user_id}",
    response_model=DashboardOut,
)
def dashboard_user(
    user_id: int,
    db: Session = Depends(get_db),
):
    service = DashboardService(db)

    return service.get_dashboard(user_id)