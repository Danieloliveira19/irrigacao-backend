from datetime import datetime

from pydantic import BaseModel, Field


class SimulationStartIn(BaseModel):
    # Dias de histórico simulado gerados na hora (para já ter gráficos)
    backfill_days: int = Field(default=7, ge=0, le=14)
    confirm: bool = False


class SimulationZoneOut(BaseModel):
    zone_id: int
    name: str | None = None
    moisture_percent: float
    threshold_percent: float | None = None
    target_percent: float | None = None
    irrigating: bool = False


class SimulationOut(BaseModel):
    property_id: int
    # NONE / RUNNING / STOPPED
    status: str
    started_at: datetime | None = None
    sim_time: datetime | None = None
    can_start: bool
    problems: list[str] = []
    zones: list[SimulationZoneOut] = []
    readings: int = 0
    irrigations: int = 0
    water_liters: float = 0.0


class SimulationClearOut(BaseModel):
    property_id: int
    readings_deleted: int
    events_deleted: int
