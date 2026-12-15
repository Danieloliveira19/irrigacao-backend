from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_path_user
from app.database.deps import get_db
from app.models.user import User
from app.schemas.dashboard import DashboardOut
from app.services.dashboard_service import DashboardService


router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
)


@router.get("/me", response_model=DashboardOut)
def dashboard_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return DashboardService(db).get_dashboard(current_user.id)


@router.get(
    "/user/{user_id}",
    response_model=DashboardOut,
    dependencies=[Depends(require_path_user)],
)
def dashboard_user(
    user_id: int,
    db: Session = Depends(get_db),
):
    return DashboardService(db).get_dashboard(user_id)
