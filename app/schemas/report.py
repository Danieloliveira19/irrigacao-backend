from datetime import date

from pydantic import BaseModel


class WaterReportItem(BaseModel):
    key: str
    label: str | None = None
    liters: float
    irrigations: int


class WaterReportOut(BaseModel):
    start: date
    end: date
    group_by: str
    property_id: int | None = None
    total_liters: float
    total_m3: float
    irrigations: int
    irrigations_estimated: int
    irrigations_without_volume: int
    # Irrigações da fazenda virtual (dados simulados)
    irrigations_simulated: int = 0
    simulated_liters: float = 0.0
    items: list[WaterReportItem]
