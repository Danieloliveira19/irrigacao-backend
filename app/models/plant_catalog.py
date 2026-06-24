from sqlalchemy import Column, Integer, String, Float
from sqlalchemy.orm import relationship

from app.database.base import Base


class PlantCatalog(Base):
    __tablename__ = "plant_catalog"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String, nullable=False, index=True)

    description = Column(String, nullable=True)

    water_requirement = Column(String, nullable=True)

    default_threshold_percent = Column(Float, nullable=False, default=30.0)

    default_duration_minutes = Column(Integer, nullable=False, default=20)

    default_volume_liters = Column(Float, nullable=False, default=2.0)

    stage_templates = relationship(
        "PlantStageTemplate",
        back_populates="plant_catalog",
        cascade="all, delete-orphan"
    )