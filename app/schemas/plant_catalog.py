from pydantic import BaseModel


class CatalogPlantOut(BaseModel):
    id: int
    name: str

    description: str | None = None

    water_requirement: str | None = None

    default_threshold_percent: float

    default_duration_minutes: int

    default_volume_liters: float

    class Config:
        from_attributes = True