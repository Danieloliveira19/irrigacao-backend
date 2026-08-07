from sqlalchemy.orm import Session

from app.models.sensor import SensorReading


class SensorReadingRepository:

    def __init__(self, db: Session):
        self.db = db

    def create(self, reading: SensorReading):
        self.db.add(reading)
        self.db.commit()
        self.db.refresh(reading)

        return reading