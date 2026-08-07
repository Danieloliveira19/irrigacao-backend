from sqlalchemy.orm import Session

from app.models.irrigation_event import IrrigationEvent


class IrrigationEventRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_last_by_user_plant_id(self, user_plant_id: int):
        return (
            self.db.query(IrrigationEvent)
            .filter(IrrigationEvent.user_plant_id == user_plant_id)
            .order_by(IrrigationEvent.created_at.desc())
            .first()
        )

    def create(self, event: IrrigationEvent):
        self.db.add(event)
        self.db.commit()
        self.db.refresh(event)
        return event