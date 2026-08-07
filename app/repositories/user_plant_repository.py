from sqlalchemy.orm import Session

from app.models.user_plant import UserPlant


class UserPlantRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_by_user_id(self, user_id: int):
        return (
            self.db.query(UserPlant)
            .filter(UserPlant.user_id == user_id)
            .all()
        )

    def get_by_id(self, user_plant_id: int, user_id: int):
        return (
            self.db.query(UserPlant)
            .filter(
                UserPlant.id == user_plant_id,
                UserPlant.user_id == user_id,
            )
            .first()
        )

    def create(self, user_plant: UserPlant):
        self.db.add(user_plant)
        self.db.commit()
        self.db.refresh(user_plant)
        return user_plant

    def update(self, user_plant: UserPlant):
        self.db.add(user_plant)
        self.db.commit()
        self.db.refresh(user_plant)
        return user_plant