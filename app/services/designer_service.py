"""
Irriva Designer 3D: projetos salvos, publicação e ativação da automação.

Regras de segurança da publicação (pedido do Daniel no prompt do Designer):
- Publicar só cadastra/atualiza: propriedade, setores, plantas com regra,
  dispositivos e sensores. Nada é ligado.
- Setores e regras entram DESATIVADOS; sensores também. Dispositivos entram
  OFFLINE e sem número de série.
- Ligar a automação de um setor exige: cultura com regra, sensor de umidade
  no setor, atuador associado (número de série da válvula do setor, ou da
  bomba quando o setor não tem válvula) e confirmação explícita.
- Objetos que saíram do projeto não são apagados do Irriva; aparecem como
  "fora do projeto" na prévia.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.designer_project import DesignerLink, DesignerProject
from app.models.device import Device
from app.models.irrigation_rule import IrrigationRule
from app.models.irrigation_zone import IrrigationZone
from app.models.plant_catalog import PlantCatalog
from app.models.plant_stage_template import PlantStageTemplate
from app.models.property import Property
from app.models.sensor import Sensor
from app.models.user_plant import UserPlant
from app.schemas.designer import (
    MAX_PROJECT_BYTES,
    AutomationIn,
    DesignerProjectIn,
    DesignerProjectUpdate,
    PlanIssue,
    PlanItem,
    PublishedDevice,
    PublishedSensor,
    PublishedState,
    PublishedZone,
    PublishIn,
    PublishPlan,
    PublishResult,
)
from app.services import agronomy
from app.services.farm_service import FarmService
from app.services.user_plant_service import UserPlantService

PROPERTY_KEY = "property"

TYPE_LABEL = {
    "PROPERTY": "Propriedade",
    "ZONE": "Setor",
    "USER_PLANT": "Planta",
    "DEVICE": "Dispositivo",
    "SENSOR": "Sensor",
}

TARGET_MODEL = {
    "PROPERTY": Property,
    "ZONE": IrrigationZone,
    "USER_PLANT": UserPlant,
    "DEVICE": Device,
    "SENSOR": Sensor,
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class _Plan:
    plan: PublishPlan
    links: dict[tuple[str, str], DesignerLink]
    existing: dict[tuple[str, str], object]
    catalogs: dict[str, PlantCatalog] = field(default_factory=dict)
    templates: dict[tuple[int, str], PlantStageTemplate] = field(default_factory=dict)
    # Propriedade existente escolhida como destino
    target: Property | None = None
    # Vínculos com outra propriedade, descartados ao trocar de destino
    dropped_links: list[DesignerLink] = field(default_factory=list)


class DesignerService:

    def __init__(self, db: Session, user_id: int):
        self.db = db
        self.user_id = user_id
        self.farm = FarmService(db, user_id)

    # ======================================================
    # Projetos
    # ======================================================

    @staticmethod
    def _check_size(data: dict) -> int:
        raw = json.dumps(data, ensure_ascii=False)
        if len(raw.encode("utf-8")) > MAX_PROJECT_BYTES:
            raise HTTPException(status_code=413, detail="Projeto grande demais (máximo 5 MB)")
        version = data.get("schemaVersion")
        return int(version) if isinstance(version, int) else 1

    def list_projects(self) -> list[DesignerProject]:
        return (
            self.db.query(DesignerProject)
            .filter(DesignerProject.user_id == self.user_id)
            .order_by(DesignerProject.updated_at.desc(), DesignerProject.id.desc())
            .all()
        )

    def get_project(self, project_id: int) -> DesignerProject:
        project = (
            self.db.query(DesignerProject)
            .filter(DesignerProject.id == project_id, DesignerProject.user_id == self.user_id)
            .first()
        )
        if not project:
            raise HTTPException(status_code=404, detail="Projeto não encontrado")
        return project

    def create_project(self, payload: DesignerProjectIn) -> DesignerProject:
        version = self._check_size(payload.data)
        project = DesignerProject(
            user_id=self.user_id,
            name=payload.name.strip(),
            data=payload.data,
            schema_version=version,
            revision=1,
        )
        self.db.add(project)
        self.db.commit()
        self.db.refresh(project)
        return project

    def update_project(self, project_id: int, payload: DesignerProjectUpdate) -> DesignerProject:
        project = self.get_project(project_id)
        if payload.revision != project.revision:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "O projeto foi alterado em outro lugar depois que você abriu. "
                    "Abra a versão do servidor ou salve como um projeto novo.",
                    "server_revision": project.revision,
                },
            )
        project.schema_version = self._check_size(payload.data)
        project.name = payload.name.strip()
        project.data = payload.data
        project.revision = project.revision + 1
        project.updated_at = utcnow()
        self.db.commit()
        self.db.refresh(project)
        return project

    def delete_project(self, project_id: int) -> None:
        """Apaga só o projeto 3D. O que já foi publicado continua no Irriva."""
        project = self.get_project(project_id)
        self.db.query(DesignerLink).filter(DesignerLink.project_id == project.id).delete()
        self.db.delete(project)
        self.db.commit()

    # ======================================================
    # Vínculos com o que já foi publicado
    # ======================================================

    def _links(self, project: DesignerProject) -> dict[tuple[str, str], DesignerLink]:
        rows = self.db.query(DesignerLink).filter(DesignerLink.project_id == project.id).all()
        return {(r.target_type, r.entity_key): r for r in rows}

    def _owned(self, target_type: str, target_id: int):
        """Registro vinculado, se ainda existe e é do usuário."""
        model = TARGET_MODEL[target_type]
        obj = self.db.get(model, target_id)
        if obj is None:
            return None
        if target_type == "PROPERTY":
            return obj if obj.user_id == self.user_id else None
        if target_type == "USER_PLANT":
            return obj if obj.user_id == self.user_id else None
        prop = self.db.get(Property, obj.property_id)
        return obj if prop is not None and prop.user_id == self.user_id else None

    # ======================================================
    # Prévia
    # ======================================================

    def _build_plan(self, project: DesignerProject, payload: PublishIn) -> _Plan:
        issues: list[PlanIssue] = []
        items: list[PlanItem] = []
        links = self._links(project)
        existing: dict[tuple[str, str], object] = {}
        ctx = _Plan(
            plan=None,  # type: ignore[arg-type]
            links=links,
            existing=existing,
        )

        def err(msg: str, key: str | None = None):
            issues.append(PlanIssue(severity="error", message=msg, key=key))

        def warn(msg: str, key: str | None = None):
            issues.append(PlanIssue(severity="warning", message=msg, key=key))

        def plan_item(target_type: str, key: str, name: str, detail: str | None = None):
            link = links.get((target_type, key))
            obj = self._owned(target_type, link.target_id) if link else None
            if obj is not None:
                existing[(target_type, key)] = obj
                items.append(PlanItem(target_type=target_type, key=key, name=name,
                                      operation="UPDATE", target_id=link.target_id, detail=detail))
            else:
                if link is not None:
                    detail = ((detail + " ") if detail else "") + "(o registro anterior foi apagado no Irriva; será recriado)"
                items.append(PlanItem(target_type=target_type, key=key, name=name,
                                      operation="CREATE", detail=detail))

        if payload.revision != project.revision:
            err("O projeto mudou depois desta prévia. Salve e gere a prévia de novo.")

        # Destino: propriedade já cadastrada no Irriva
        if payload.target_property_id is not None:
            target = self._owned("PROPERTY", payload.target_property_id)
            if target is None:
                err("A propriedade escolhida não existe ou não é sua.")
            else:
                ctx.target = target
                prop_link = links.get(("PROPERTY", PROPERTY_KEY))
                if links and (prop_link is None or prop_link.target_id != target.id):
                    old = self._owned("PROPERTY", prop_link.target_id) if prop_link else None
                    warn(
                        f"O projeto estava publicado em \"{old.name if old else 'outra propriedade'}\". "
                        f"Em \"{target.name}\" tudo será criado de novo; o que já está na outra continua lá."
                    )
                    ctx.dropped_links = list(links.values())
                    links = {}
                    ctx.links = links

        keys = [z.key for z in payload.zones] + [d.key for d in payload.devices] + [s.key for s in payload.sensors]
        dup = {k for k in keys if keys.count(k) > 1}
        for k in sorted(dup):
            err(f"Identificador repetido no projeto: {k}", k)

        # Propriedade
        if ctx.target is not None:
            existing[("PROPERTY", PROPERTY_KEY)] = ctx.target
            items.append(PlanItem(target_type="PROPERTY", key=PROPERTY_KEY, name=ctx.target.name,
                                  operation="UPDATE", target_id=ctx.target.id,
                                  detail="propriedade já cadastrada: nome e local não mudam"))
            has_coords = ctx.target.latitude is not None or payload.property.latitude is not None
        else:
            plan_item("PROPERTY", PROPERTY_KEY, payload.property.name)
            has_coords = payload.property.latitude is not None and payload.property.longitude is not None
        if not has_coords:
            warn("Propriedade sem latitude/longitude: o Irriva não conseguirá buscar a previsão do tempo.")

        zone_keys = {z.key for z in payload.zones}
        moisture_zones = {s.zone_key for s in payload.sensors if s.sensor_type == "SOIL_MOISTURE" and s.zone_key}

        # Setores e plantas
        for z in payload.zones:
            try:
                agronomy.get_soil(z.soil_type)
                agronomy.get_system(z.irrigation_system)
            except ValueError as exc:
                err(f"{z.name}: {exc}", z.key)
            plan_item("ZONE", z.key, z.name, "entra desativado")
            if not z.crop_name:
                warn(f"{z.name}: sem cultura, não terá regra de irrigação.", z.key)
            else:
                cat = ctx.catalogs.get(z.crop_name)
                if cat is None:
                    cat = (
                        self.db.query(PlantCatalog)
                        .filter(func.lower(PlantCatalog.name) == z.crop_name.lower())
                        .first()
                    )
                if cat is None:
                    err(f"{z.name}: cultura \"{z.crop_name}\" não existe no catálogo do Irriva.", z.key)
                else:
                    ctx.catalogs[z.crop_name] = cat
                    template = None
                    if z.stage:
                        template = (
                            self.db.query(PlantStageTemplate)
                            .filter(PlantStageTemplate.plant_catalog_id == cat.id,
                                    PlantStageTemplate.stage == z.stage)
                            .first()
                        )
                    if template is None:
                        err(f"{z.name}: fase \"{z.stage}\" inválida para {cat.name}.", z.key)
                    else:
                        ctx.templates[(cat.id, z.stage)] = template
                        link = links.get(("USER_PLANT", z.key))
                        old = self._owned("USER_PLANT", link.target_id) if link else None
                        if old is not None and old.catalog_id != cat.id:
                            existing[("USER_PLANT_OLD", z.key)] = old
                            items.append(PlanItem(target_type="USER_PLANT", key=z.key, name=f"{z.name} · {cat.name}",
                                                  operation="CREATE",
                                                  detail="cultura mudou: a planta anterior fica no Irriva, fora do setor"))
                        else:
                            plan_item("USER_PLANT", z.key, f"{z.name} · {cat.name}", "regra entra desativada")
            if z.key not in moisture_zones:
                warn(f"{z.name}: sem sensor de umidade; a automação deste setor não poderá ser ligada.", z.key)
            if z.flow_rate_lpm is None:
                warn(f"{z.name}: sem vazão calculada; o consumo de água será estimado pela regra.", z.key)

        for d in payload.devices:
            if d.zone_key and d.zone_key not in zone_keys:
                err(f"{d.name}: setor do dispositivo não está no projeto.", d.key)
            plan_item("DEVICE", d.key, d.name, "entra desligado (OFFLINE), sem número de série")

        for s in payload.sensors:
            if s.zone_key and s.zone_key not in zone_keys:
                err(f"{s.name}: setor do sensor não está no projeto.", s.key)
            if s.sensor_type == "SOIL_MOISTURE" and not s.zone_key:
                warn(f"{s.name}: sensor de umidade fora de setor; não será ligado a nenhuma planta.", s.key)
            plan_item("SENSOR", s.key, s.name, "entra desativado")

        present = {(i.target_type, i.key) for i in items}
        orphans = [
            PlanItem(target_type=t, key=k, name=TYPE_LABEL[t], operation="KEEP", target_id=l.target_id,
                     detail="não está mais no projeto; continua no Irriva (apague por lá se quiser)")
            for (t, k), l in links.items()
            if (t, k) not in present and self._owned(t, l.target_id) is not None
        ]
        for o in orphans:
            obj = self._owned(o.target_type, o.target_id)
            o.name = getattr(obj, "name", None) or getattr(obj, "nickname", None) or o.name

        issues.append(PlanIssue(
            severity="info",
            message="Publicar não liga nenhum equipamento. Setores, regras e sensores entram desativados; "
                    "a automação é ligada depois, setor por setor, com confirmação.",
        ))

        ctx.plan = PublishPlan(
            project_id=project.id,
            revision=project.revision,
            property_id=getattr(existing.get(("PROPERTY", PROPERTY_KEY)), "id", None),
            items=items,
            orphans=orphans,
            issues=issues,
            can_publish=not any(i.severity == "error" for i in issues),
        )
        return ctx

    def preview(self, project_id: int, payload: PublishIn) -> PublishPlan:
        return self._build_plan(self.get_project(project_id), payload).plan

    # ======================================================
    # Publicação
    # ======================================================

    def _link(self, project: DesignerProject, links, target_type: str, key: str, target_id: int):
        link = links.get((target_type, key))
        if link is None:
            link = DesignerLink(project_id=project.id, entity_key=key, target_type=target_type, target_id=target_id)
            self.db.add(link)
            links[(target_type, key)] = link
        else:
            link.target_id = target_id

    def publish(self, project_id: int, payload: PublishIn) -> PublishResult:
        if not payload.confirm:
            raise HTTPException(status_code=400, detail="Confirme a publicação (confirm=true).")
        project = self.get_project(project_id)
        ctx = self._build_plan(project, payload)
        if not ctx.plan.can_publish:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "O projeto tem erros que impedem a publicação.",
                    "issues": [i.model_dump() for i in ctx.plan.issues if i.severity == "error"],
                },
            )
        links, existing = ctx.links, ctx.existing
        try:
            for old_link in ctx.dropped_links:
                self.db.delete(old_link)
            self.db.flush()

            # Propriedade
            p = payload.property
            prop = existing.get(("PROPERTY", PROPERTY_KEY))
            if ctx.target is not None:
                # Propriedade do usuário: só completa o que estiver vazio
                if prop.latitude is None and prop.longitude is None:
                    prop.latitude, prop.longitude = p.latitude, p.longitude
                prop.city = prop.city or p.city
                prop.state = prop.state or (p.state.upper() if p.state else None)
                prop.area_ha = prop.area_ha or p.area_ha
            else:
                if prop is None:
                    prop = Property(user_id=self.user_id, name=p.name)
                    self.db.add(prop)
                prop.name = p.name
                prop.city = p.city
                prop.state = p.state.upper() if p.state else None
                prop.latitude = p.latitude
                prop.longitude = p.longitude
                prop.area_ha = p.area_ha
            self.db.flush()
            self._link(project, links, "PROPERTY", PROPERTY_KEY, prop.id)

            # Setores (novos entram desativados; os existentes mantêm o estado)
            zones: dict[str, IrrigationZone] = {}
            for z in payload.zones:
                zone = existing.get(("ZONE", z.key))
                if zone is None:
                    zone = IrrigationZone(property_id=prop.id, name=z.name, enabled=False)
                    self.db.add(zone)
                zone.property_id = prop.id
                zone.name = z.name
                zone.soil_type = z.soil_type.upper()
                zone.irrigation_system = z.irrigation_system.upper()
                zone.flow_rate_lpm = z.flow_rate_lpm
                zone.area_m2 = z.area_m2
                self.db.flush()
                zones[z.key] = zone
                self._link(project, links, "ZONE", z.key, zone.id)

            # Plantas e regras (regra nova entra desativada)
            plants: dict[str, UserPlant] = {}
            for z in payload.zones:
                cat = ctx.catalogs.get(z.crop_name) if z.crop_name else None
                if cat is None:
                    continue
                template = ctx.templates[(cat.id, z.stage)]
                zone = zones[z.key]
                up = existing.get(("USER_PLANT", z.key))
                old = existing.get(("USER_PLANT_OLD", z.key))
                if old is not None:
                    # Cultura trocada: a planta antiga sai do setor e tem a regra
                    # desligada, mas não é apagada (histórico continua no Irriva)
                    old.zone_id = None
                    self.db.query(IrrigationRule).filter(IrrigationRule.user_plant_id == old.id).update(
                        {IrrigationRule.enabled: False}
                    )
                if up is None:
                    up = UserPlant(user_id=self.user_id, catalog_id=cat.id, stage=z.stage, quantity=1)
                    self.db.add(up)
                up.zone_id = zone.id
                up.stage = z.stage
                up.nickname = z.name
                up.area_m2 = z.area_m2
                up.planted_at = z.planted_at
                self.db.flush()
                computed = UserPlantService._compute(template, cat, zone.soil_type, zone.irrigation_system, up.area_m2)
                rule = self.db.query(IrrigationRule).filter(IrrigationRule.user_plant_id == up.id).first()
                if rule is None:
                    rule = IrrigationRule(user_plant_id=up.id, enabled=False)
                    self.db.add(rule)
                UserPlantService._apply_template(rule, template, computed)
                plants[z.key] = up
                self._link(project, links, "USER_PLANT", z.key, up.id)

            # Dispositivos: OFFLINE e sem número de série até a associação física
            for d in payload.devices:
                dev = existing.get(("DEVICE", d.key))
                if dev is None:
                    dev = Device(property_id=prop.id, name=d.name, device_type=d.device_type, status="OFFLINE")
                    self.db.add(dev)
                dev.property_id = prop.id
                dev.name = d.name
                dev.device_type = d.device_type
                dev.zone_id = zones[d.zone_key].id if d.zone_key else None
                self.db.flush()
                self._link(project, links, "DEVICE", d.key, dev.id)

            # Sensores: novos entram desativados
            for s in payload.sensors:
                sen = existing.get(("SENSOR", s.key))
                if sen is None:
                    sen = Sensor(property_id=prop.id, name=s.name, sensor_type=s.sensor_type, enabled=False)
                    self.db.add(sen)
                sen.property_id = prop.id
                sen.name = s.name
                sen.sensor_type = s.sensor_type
                sen.zone_id = zones[s.zone_key].id if s.zone_key else None
                plant = plants.get(s.zone_key) if s.zone_key else None
                sen.user_plant_id = plant.id if (plant is not None and s.sensor_type == "SOIL_MOISTURE") else None
                self.db.flush()
                self._link(project, links, "SENSOR", s.key, sen.id)

            project.property_id = prop.id
            project.published_at = utcnow()
            project.published_revision = project.revision
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        done = self._build_plan(project, payload).plan
        return PublishResult(**done.model_dump(), published_at=project.published_at)

    # ======================================================
    # Situação publicada e automação
    # ======================================================

    def state(self, project_id: int) -> PublishedState:
        project = self.get_project(project_id)
        links = self._links(project)
        by_type: dict[str, list[tuple[str, object]]] = {}
        for (t, k), link in links.items():
            obj = self._owned(t, link.target_id)
            if obj is not None:
                by_type.setdefault(t, []).append((k, obj))

        devices = [d for _, d in by_type.get("DEVICE", [])]
        sensors = [s for _, s in by_type.get("SENSOR", [])]
        plants = dict(by_type.get("USER_PLANT", []))

        zones_out = []
        for key, zone in sorted(by_type.get("ZONE", []), key=lambda kv: kv[1].id):
            up = plants.get(key)
            if up is not None and up.zone_id != zone.id:
                up = None
            rule = (
                self.db.query(IrrigationRule).filter(IrrigationRule.user_plant_id == up.id).first()
                if up is not None else None
            )
            zone_sensors = [s for s in sensors if s.zone_id == zone.id]
            zones_out.append(PublishedZone(
                key=key,
                zone_id=zone.id,
                name=zone.name,
                enabled=bool(zone.enabled),
                user_plant_id=up.id if up is not None else None,
                rule_enabled=bool(rule.enabled) if rule is not None else None,
                sensors=[s.id for s in zone_sensors],
                blockers=self._blockers(zone, rule, zone_sensors, devices),
            ))

        return PublishedState(
            project_id=project.id,
            property_id=project.property_id,
            published_at=project.published_at,
            published_revision=project.published_revision,
            zones=zones_out,
            devices=[
                PublishedDevice(key=k, device_id=d.id, name=d.name, device_type=d.device_type,
                                zone_id=d.zone_id, serial=d.serial, status=d.status)
                for k, d in sorted(by_type.get("DEVICE", []), key=lambda kv: kv[1].id)
            ],
            sensors=[
                PublishedSensor(key=k, sensor_id=s.id, name=s.name, sensor_type=s.sensor_type,
                                zone_id=s.zone_id, enabled=bool(s.enabled))
                for k, s in sorted(by_type.get("SENSOR", []), key=lambda kv: kv[1].id)
            ],
        )

    @staticmethod
    def _blockers(zone, rule, zone_sensors, devices) -> list[str]:
        out = []
        if rule is None:
            out.append("setor sem cultura (sem regra de irrigação)")
        if not any(s.sensor_type == "SOIL_MOISTURE" for s in zone_sensors):
            out.append("sem sensor de umidade no setor")
        valves = [d for d in devices if d.device_type == "VALVE" and d.zone_id == zone.id]
        pumps = [d for d in devices if d.device_type == "PUMP" and d.property_id == zone.property_id]
        if valves:
            if not any(d.serial for d in valves):
                out.append("associe o número de série da válvula do setor")
        elif pumps:
            if not any(d.serial for d in pumps):
                out.append("associe o número de série da bomba (o setor não tem válvula)")
        else:
            out.append("sem válvula ou bomba para acionar o setor")
        return out

    def set_automation(self, project_id: int, payload: AutomationIn) -> PublishedState:
        if payload.enabled and not payload.confirm:
            raise HTTPException(status_code=400, detail="Confirme para ligar a automação (confirm=true).")
        state = self.state(project_id)
        by_key = {z.key: z for z in state.zones}
        missing = [k for k in payload.zone_keys if k not in by_key]
        if missing:
            raise HTTPException(status_code=404, detail=f"Setor não publicado: {', '.join(missing)}")
        if payload.enabled:
            blocked = {by_key[k].name: by_key[k].blockers for k in payload.zone_keys if by_key[k].blockers}
            if blocked:
                raise HTTPException(
                    status_code=400,
                    detail={"message": "Há setores que ainda não podem ser ligados.", "blocked": blocked},
                )
        for k in payload.zone_keys:
            z = by_key[k]
            zone = self.db.get(IrrigationZone, z.zone_id)
            zone.enabled = payload.enabled
            if z.user_plant_id is not None:
                self.db.query(IrrigationRule).filter(IrrigationRule.user_plant_id == z.user_plant_id).update(
                    {IrrigationRule.enabled: payload.enabled}
                )
            if payload.enabled and z.sensors:
                # Ao ligar, os sensores do setor passam a valer; ao desligar, continuam medindo
                self.db.query(Sensor).filter(Sensor.id.in_(z.sensors)).update(
                    {Sensor.enabled: True}, synchronize_session=False
                )
        self.db.commit()
        return self.state(project_id)
