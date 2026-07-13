from pydantic import BaseModel


class CatalogSeedIn(BaseModel):
    plants: list[dict]


class CatalogPlantOut(BaseModel):
    id: int

    name: str

    scientific_name: str | None = None

    category: str | None = None

    description: str | None = None

    water_requirement: str | None = None

    image_url: str | None = None

    default_threshold_percent: float

    default_duration_minutes: int

    default_volume_liters: float

    class Config:
        from_attributes = True