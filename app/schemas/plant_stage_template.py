from pydantic import BaseModel, ConfigDict


class PlantStageTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int

    stage: str

    stage_order: int | None = None

    description: str | None = None

    # Irrigar quando o sensor ficar abaixo deste % (umidade do solo)
    threshold_percent: float

    # Alvo da irrigação em % do sensor (capacidade de campo)
    target_percent: float | None = None

    duration_minutes: int

    min_interval_minutes: int

    # Litros por m² de canteiro em cada irrigação
    recommended_volume_liters: float

    # Litros para a área informada (area_m2, padrão 1 m²)
    volume_liters: float | None = None

    # Base agronômica
    days: int | None = None

    kc: float | None = None

    root_depth_cm: float | None = None

    threshold_ad_percent: float | None = None

    target_ad_percent: float | None = None

    sensitivity: str | None = None

    notes: str | None = None

    soil_type: str | None = None

    irrigation_system: str | None = None
