from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import require_path_user
from app.database.deps import get_db
from app.schemas.sensor import SensorReadingIn
from app.services.sensor_reading_service import SensorReadingService


router = APIRouter(
    prefix="/users/{user_id}/plants/{user_plant_id}",
    tags=["Sensor"],
    dependencies=[Depends(require_path_user)],
)


@router.post("/sensor-reading")
def create_sensor_reading(
    user_id: int,
    user_plant_id: int,
    payload: SensorReadingIn,
    db: Session = Depends(get_db),
):
    service = SensorReadingService(db)

    return service.create_reading(
        user_id=user_id,
        user_plant_id=user_plant_id,
        payload=payload,
    )