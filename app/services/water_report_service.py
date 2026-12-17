"""
Relatório de consumo de água.

Soma o volume (volume_liters) das irrigações realizadas (status IRRIGATED).
Enquanto não há sensor de fluxo, o volume é estimado:
- FLOW_RATE: vazão cadastrada do setor x tempo de irrigação
- RULE_ESTIMATE: volume calculado pela regra agronômica
Irrigações sem estimativa entram na contagem, mas não no total de litros.
"""

from __future__ import annotations

from collections import OrderedDict
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.irrigation_event import IrrigationEvent
from app.models.irrigation_zone import IrrigationZone
from app.models.plant import Plant
from app.models.plant_catalog import PlantCatalog
from app.models.property import Property
from app.models.user_plant import UserPlant

LOCAL_TZ = ZoneInfo("America/Sao_Paulo")
GROUPS = ("day", "plant", "zone", "property")


def _local(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(LOCAL_TZ)


class WaterReportService:

    def __init__(self, db: Session, user_id: int):
        self.db = db
        self.user_id = user_id

    def _plant_labels(self) -> dict[int, str]:
        labels = {}
        rows = self.db.query(UserPlant).filter(UserPlant.user_id == self.user_id)
        for up in rows:
            name = None
            if up.catalog_id:
                cat = self.db.get(PlantCatalog, up.catalog_id)
                name = cat.name if cat else None
            elif up.plant_id:
                plant = self.db.get(Plant, up.plant_id)
                name = plant.name if plant else None
            label = name or "Planta"
            if up.nickname:
                label = f"{up.nickname} ({label})"
            labels[up.id] = label
        return labels

    def report(
        self,
        start: date | None = None,
        end: date | None = None,
        group_by: str = "day",
        property_id: int | None = None,
    ) -> dict:
        today = datetime.now(LOCAL_TZ).date()
        end = end or today
        start = start or (end - timedelta(days=29))

        start_utc = datetime.combine(start, time.min, LOCAL_TZ).astimezone(timezone.utc)
        end_utc = datetime.combine(
            end + timedelta(days=1), time.min, LOCAL_TZ
        ).astimezone(timezone.utc)

        q = (
            self.db.query(IrrigationEvent)
            .filter(
                IrrigationEvent.user_id == self.user_id,
                IrrigationEvent.status == "IRRIGATED",
                IrrigationEvent.created_at >= start_utc,
                IrrigationEvent.created_at < end_utc,
            )
            .order_by(IrrigationEvent.created_at)
        )

        zones = {
            z.id: z
            for z in self.db.query(IrrigationZone)
            .join(Property, Property.id == IrrigationZone.property_id)
            .filter(Property.user_id == self.user_id)
        }
        props = {
            p.id: p
            for p in self.db.query(Property).filter(Property.user_id == self.user_id)
        }

        if property_id is not None:
            zone_ids = [z.id for z in zones.values() if z.property_id == property_id]
            q = q.filter(IrrigationEvent.zone_id.in_(zone_ids))

        events = q.all()
        plant_labels = self._plant_labels() if group_by == "plant" else {}

        groups: "OrderedDict[str, dict]" = OrderedDict()
        if group_by == "day":
            d = start
            while d <= end:
                groups[d.isoformat()] = {
                    "key": d.isoformat(), "label": d.strftime("%d/%m"),
                    "liters": 0.0, "irrigations": 0,
                }
                d += timedelta(days=1)

        total_liters = 0.0
        estimated = 0
        without_volume = 0
        simulated = 0
        simulated_liters = 0.0

        for ev in events:
            if group_by == "day":
                key = _local(ev.created_at).date().isoformat()
                label = None
            elif group_by == "plant":
                key = str(ev.user_plant_id)
                label = plant_labels.get(ev.user_plant_id, f"Planta {key}")
            elif group_by == "zone":
                zone = zones.get(ev.zone_id)
                key = str(ev.zone_id) if zone else "none"
                label = zone.name if zone else "Sem setor"
            else:
                zone = zones.get(ev.zone_id)
                prop = props.get(zone.property_id) if zone else None
                key = str(prop.id) if prop else "none"
                label = prop.name if prop else "Sem propriedade"

            item = groups.setdefault(
                key, {"key": key, "label": label, "liters": 0.0, "irrigations": 0}
            )
            item["irrigations"] += 1
            if ev.simulated:
                simulated += 1
                simulated_liters += ev.volume_liters or 0.0
            if ev.volume_liters is None:
                without_volume += 1
            else:
                item["liters"] += ev.volume_liters
                total_liters += ev.volume_liters
                if ev.volume_source in ("FLOW_RATE", "RULE_ESTIMATE"):
                    estimated += 1

        items = list(groups.values())
        for item in items:
            item["liters"] = round(item["liters"], 2)
        if group_by != "day":
            items.sort(key=lambda i: i["liters"], reverse=True)

        return {
            "start": start,
            "end": end,
            "group_by": group_by,
            "property_id": property_id,
            "total_liters": round(total_liters, 2),
            "total_m3": round(total_liters / 1000.0, 3),
            "irrigations": len(events),
            "irrigations_estimated": estimated,
            "irrigations_without_volume": without_volume,
            "irrigations_simulated": simulated,
            "simulated_liters": round(simulated_liters, 2),
            "items": items,
        }
