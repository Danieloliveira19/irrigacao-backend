from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
)
from sqlalchemy.sql import func

from app.database.base import Base


class Plant(Base):
    __tablename__ = "plants"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String, nullable=False)

    scientific_name = Column(String, nullable=True)

    category = Column(String, nullable=True)

    description = Column(String, nullable=True)

    image_url = Column(String, nullable=True)

    water_requirement = Column(String, nullable=True)

    default_threshold_percent = Column(Float, nullable=False)

    default_duration_minutes = Column(Integer, nullable=False)

    default_volume_liters = Column(Float, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )