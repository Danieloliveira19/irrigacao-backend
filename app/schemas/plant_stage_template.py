from pydantic import BaseModel


class PlantStageTemplateOut(BaseModel):
    id: int

    stage: str

    description: str | None = None

    threshold_percent: float

    duration_minutes: int

    min_interval_minutes: int

    recommended_volume_liters: float

    class Config:
        from_attributes = True