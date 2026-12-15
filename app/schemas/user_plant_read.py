from datetime import datetime

from pydantic import BaseModel


class UserPlantRead(BaseModel):

    user_plant_id: int

    user_id: int

    catalog_id: int | None = None

    plant_id: int | None = None

    zone_id: int | None = None

    plant_name: str

    scientific_name: str | None = None

    category: str | None = None

    description: str | None = None

    water_requirement: str | None = None

    image_url: str | None = None

    nickname: str | None = None

    notes: str | None = None

    quantity: int

    area_m2: float | None = None

    stage: str

    stage_description: str | None = None

    threshold_percent: float | None = None

    duration_minutes: int | None = None

    min_interval_minutes: int | None = None

    recommended_volume_liters: float | None = None

    # Alvo da irrigação (% do sensor) e base agronômica da regra
    target_percent: float | None = None

    soil_type: str | None = None

    irrigation_system: str | None = None

    kc: float | None = None

    sensitivity: str | None = None

    status: str

    last_irrigation_at: datetime | None = None

    next_irrigation_prediction: datetime | None = None

    planted_at: datetime | None = None

    created_at: datetime | None = None