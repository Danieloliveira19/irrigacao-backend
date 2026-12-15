from pydantic import BaseModel, ConfigDict


class CatalogSeedIn(BaseModel):
    plants: list[dict]


class CatalogPlantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int

    name: str

    scientific_name: str | None = None

    category: str | None = None

    description: str | None = None

    water_requirement: str | None = None

    image_url: str | None = None

    # Valores da fase vegetativa, solo médio e sistema padrão
    default_threshold_percent: float

    default_duration_minutes: int

    default_volume_liters: float

    default_irrigation_system: str | None = None

    cycle_days: int | None = None

    critical_phase: str | None = None

    sources: str | None = None

    assumptions: str | None = None


class SoilTypeOut(BaseModel):
    code: str
    name: str
    field_capacity_percent: float
    wilting_point_percent: float
    notes: str | None = None


class IrrigationSystemOut(BaseModel):
    code: str
    name: str
    efficiency: float
    wetted_fraction: float
    application_rate_mm_h: float
    localized: bool
    notes: str | None = None


class CatalogOptionsOut(BaseModel):
    soil_types: list[SoilTypeOut]
    irrigation_systems: list[IrrigationSystemOut]
    default_soil_type: str
    default_irrigation_system: str
