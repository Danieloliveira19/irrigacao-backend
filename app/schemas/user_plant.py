from datetime import datetime

from pydantic import BaseModel


# ------------------------
# Resposta da API
# ------------------------

class UserPlantOut(BaseModel):
    id: int

    user_id: int

    catalog_id: int | None = None

    plant_id: int | None = None

    nickname: str | None = None

    notes: str | None = None

    quantity: int

    area_m2: float | None = None

    stage: str

    planted_at: datetime | None = None

    created_at: datetime

    class Config:
        from_attributes = True


# ------------------------
# Adicionar planta catálogo
# ------------------------

class AddFromCatalogIn(BaseModel):
    catalog_id: int
    stage: str


# ------------------------
# Planta personalizada
# ------------------------

class AddCustomPlantIn(BaseModel):

    name: str

    scientific_name: str | None = None

    category: str | None = None

    description: str | None = None

    water_requirement: str | None = None

    image_url: str | None = None

    nickname: str | None = None

    notes: str | None = None

    quantity: int = 1

    area_m2: float | None = None

    default_threshold_percent: float

    default_duration_minutes: int

    default_volume_liters: float

    stage: str


# ------------------------
# Atualizar fase
# ------------------------

class UpdateStageIn(BaseModel):
    stage: str