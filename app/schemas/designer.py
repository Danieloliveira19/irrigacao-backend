"""
Schemas do Irriva Designer 3D: projetos salvos e publicação.

A publicação recebe um resumo já normalizado pelo Designer (setores com
solo/sistema/vazão do Irriva, dispositivos e sensores nos tipos do backend).
O JSON completo do projeto fica em DesignerProject.data.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.farm import DeviceType, SensorType

MAX_PROJECT_BYTES = 5_000_000


# ---------------- Projetos ----------------

class DesignerProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    data: dict[str, Any]


class DesignerProjectUpdate(DesignerProjectIn):
    # Revisão que o cliente tem; precisa ser igual à do servidor
    revision: int = Field(ge=1)


class DesignerProjectSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    schema_version: int
    revision: int
    property_id: int | None = None
    published_at: datetime | None = None
    published_revision: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DesignerProjectOut(DesignerProjectSummary):
    data: dict[str, Any]


# ---------------- Publicação ----------------

class PublishProperty(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    city: str | None = None
    state: str | None = Field(default=None, max_length=2)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    area_ha: float | None = Field(default=None, gt=0)


class PublishZone(BaseModel):
    key: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    soil_type: str
    irrigation_system: str
    flow_rate_lpm: float | None = Field(default=None, gt=0)
    area_m2: float | None = Field(default=None, gt=0)
    # Cultura pelo nome do catálogo do Irriva (null = setor sem cultura)
    crop_name: str | None = None
    stage: str | None = None
    planted_at: datetime | None = None


class PublishDevice(BaseModel):
    key: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    device_type: DeviceType
    zone_key: str | None = None


class PublishSensor(BaseModel):
    key: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    sensor_type: SensorType
    zone_key: str | None = None


class PublishIn(BaseModel):
    # Revisão do projeto que foi revisada na prévia
    revision: int = Field(ge=1)
    property: PublishProperty
    # Publicar numa propriedade que já existe no Irriva (nome e local dela
    # não mudam). None = propriedade do próprio projeto (cria ou atualiza).
    target_property_id: int | None = None
    zones: list[PublishZone] = []
    devices: list[PublishDevice] = []
    sensors: list[PublishSensor] = []
    # Precisa ser true em /publish (na prévia é ignorado)
    confirm: bool = False


Operation = Literal["CREATE", "UPDATE", "KEEP"]


class PlanItem(BaseModel):
    target_type: str
    key: str
    name: str
    operation: Operation
    target_id: int | None = None
    detail: str | None = None


class PlanIssue(BaseModel):
    severity: Literal["error", "warning", "info"]
    message: str
    key: str | None = None


class PublishPlan(BaseModel):
    project_id: int
    revision: int
    property_id: int | None = None
    items: list[PlanItem]
    # Publicados antes e que não estão mais no projeto: ficam no Irriva
    orphans: list[PlanItem] = []
    issues: list[PlanIssue]
    can_publish: bool


class PublishResult(PublishPlan):
    published_at: datetime


# ---------------- Situação publicada e automação ----------------

class PublishedZone(BaseModel):
    key: str
    zone_id: int
    name: str
    enabled: bool
    user_plant_id: int | None = None
    rule_enabled: bool | None = None
    sensors: list[int] = []
    # O que falta para poder ligar a automação deste setor
    blockers: list[str] = []


class PublishedDevice(BaseModel):
    key: str
    device_id: int
    name: str
    device_type: str
    zone_id: int | None = None
    serial: str | None = None
    status: str


class PublishedSensor(BaseModel):
    key: str
    sensor_id: int
    name: str
    sensor_type: str
    zone_id: int | None = None
    enabled: bool


class PublishedState(BaseModel):
    project_id: int
    property_id: int | None
    published_at: datetime | None
    published_revision: int | None
    zones: list[PublishedZone]
    devices: list[PublishedDevice]
    sensors: list[PublishedSensor]


class AutomationIn(BaseModel):
    zone_keys: list[str] = Field(min_length=1)
    enabled: bool
    # Ligar exige confirmação explícita
    confirm: bool = False
