from datetime import datetime
from pydantic import BaseModel, ConfigDict


class IrrigationEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    user_plant_id: int

    stage: str | None = None
    moisture_percent: float | None = None
    threshold_percent: float | None = None

    should_irrigate: int
    duration_minutes: int | None = None

    rule_source: str | None = None
    note: str | None = None

    # ===== NOVOS CAMPOS =====
    # IRRIGATED | SKIPPED
    status: str

    # RAIN | MOISTURE_HIGH | COOLDOWN | NO_SENSOR | ...
    reason: str | None = None

    # ===== SETOR E CONSUMO DE ÁGUA =====
    zone_id: int | None = None
    volume_liters: float | None = None
    volume_source: str | None = None

    # Decisão sobre leitura da fazenda virtual
    simulated: bool = False

    # agora é datetime (não string)
    created_at: datetime

