from pydantic import BaseModel


class DashboardPlantOut(BaseModel):
    user_plant_id: int

    plant_name: str | None
    nickname: str | None

    stage: str

    moisture_percent: float | None
    threshold_percent: float | None

    status: str
    reason: str | None

    duration_minutes: int | None
    recommended_volume_liters: float | None

    last_irrigation_at: str | None


class DashboardOut(BaseModel):
    user_id: int

    total_plants: int
    total_events: int

    total_irrigated: int
    total_skipped: int

    plants_needing_irrigation: int
    plants_ready_to_irrigate: int
    plants_blocked: int

    last_event_at: str | None

    plants: list[DashboardPlantOut]