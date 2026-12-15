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
    items: list[WaterReportItem]
