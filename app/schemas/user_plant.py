from datetime import datetime

from pydantic import BaseModel, ConfigDict


# ------------------------
# Resposta da API
# ------------------------

class UserPlantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int

    user_id: int

    catalog_id: int | None = None

    plant_id: int | None = None

    zone_id: int | None = None

    nickname: str | None = None

    notes: str | None = None

    quantity: int

    area_m2: float | None = None

    stage: str

    planted_at: datetime | None = None

    created_at: datetime



# ------------------------
# Adicionar planta catálogo
# ------------------------

class AddFromCatalogIn(BaseModel):
    catalog_id: int
    stage: str

    # Solo e sistema usados no cálculo da regra
    # (padrão: solo MEDIO e o sistema padrão da cultura, normalmente DRIP)
    soil_type: str | None = None
    irrigation_system: str | None = None

    # Setor da planta: se informado, solo e sistema vêm do setor
    # (a não ser que soil_type/irrigation_system sejam enviados)
    zone_id: int | None = None

    nickname: str | None = None
    notes: str | None = None
    quantity: int = 1
    area_m2: float | None = None
    planted_at: datetime | None = None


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

    stage: str = "DEVELOPMENT"

    zone_id: int | None = None

    planted_at: datetime | None = None


# ------------------------
# Atualizar fase
# ------------------------

class UpdateStageIn(BaseModel):
    stage: str
