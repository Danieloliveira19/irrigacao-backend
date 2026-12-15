from pydantic import BaseModel, ConfigDict


class IrrigationRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_plant_id: int

    stage: str | None = None

    threshold_percent: float
    duration_minutes: int
    min_interval_minutes: int
    enabled: bool

    # ===== NOVAS REGRAS =====
    rain_skip_mm: float
    moisture_stop_percent: float

    # ===== Base agronômica =====
    soil_type: str | None = None
    irrigation_system: str | None = None
    threshold_ad_percent: float | None = None
    volume_liters: float | None = None



class IrrigationRulePatchIn(BaseModel):
    stage: str | None = None
    threshold_percent: float | None = None
    duration_minutes: int | None = None
    min_interval_minutes: int | None = None
    enabled: bool | None = None

    # ===== NOVAS REGRAS =====
    rain_skip_mm: float | None = None
    moisture_stop_percent: float | None = None
    volume_liters: float | None = None
