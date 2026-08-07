from sqlalchemy.orm import Session

from app.models.irrigation_rule import IrrigationRule


class IrrigationRuleRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_by_user_plant_id(self, user_plant_id: int):
        return (
            self.db.query(IrrigationRule)
            .filter(IrrigationRule.user_plant_id == user_plant_id)
            .first()
        )

    def create(self, rule: IrrigationRule):
        self.db.add(rule)
        self.db.commit()
        self.db.refresh(rule)
        return rule

    def update(self, rule: IrrigationRule):
        self.db.add(rule)
        self.db.commit()
        self.db.refresh(rule)
        return rule