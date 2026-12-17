"""
Fazenda virtual: simulação que roda dentro do Irriva.

Como funciona
-------------
- Os sensores e equipamentos da propriedade viram "virtuais" (simulated=true).
- A cada passo de 15 minutos o solo de cada setor perde água pela
  evapotranspiração (ETo da previsão Open-Meteo do dia x Kc da fase) e ganha
  com a chuva prevista e com a irrigação.
- De hora em hora os sensores virtuais mandam leituras pelo MESMO caminho do
  ESP32 (SensorReadingService.create_for_sensor). O motor de irrigação decide
  como decidiria com o hardware real; quando ele manda irrigar, a válvula
  virtual aplica a água no solo simulado e o sensor de fluxo registra o volume.
- Leituras e eventos gerados aqui ficam com simulated=true, para aparecerem
  marcados nas telas e poderem ser apagados quando o hardware real chegar.

Segurança: a simulação só começa numa propriedade sem nenhum dispositivo com
número de série (hardware real). Ela nunca envia comando a equipamento físico.
"""

from __future__ import annotations

import logging
import math
import random
import threading
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.device import Device
from app.models.farm_simulation import FarmSimulation
from app.models.irrigation_event import IrrigationEvent
from app.models.irrigation_rule import IrrigationRule
from app.models.irrigation_zone import IrrigationZone
from app.models.plant_stage_template import PlantStageTemplate
from app.models.property import Property
from app.models.sensor import Sensor, SensorReading
from app.models.user_plant import UserPlant
from app.schemas.farm import SensorValueIn
from app.services import agronomy
from app.services.sensor_reading_service import SensorReadingService
from app.services.weather_service import WeatherError, WeatherService, property_tz

log = logging.getLogger("irriva.simulator")

STEP = timedelta(minutes=15)
MAX_BACKFILL_DAYS = 14
# Se o servidor ficou desligado mais que isso, a simulação pula o intervalo
MAX_CATCH_UP = timedelta(days=2)

# Clima usado quando a previsão do dia não está no cache (dias passados)
DEFAULT_ETO_MM = 4.0
DEFAULT_TMIN_C = 18.0
DEFAULT_TMAX_C = 29.0
RAIN_HOURS = (14, 15, 16, 17)
RAIN_INFILTRATION = 0.8
SENSOR_NOISE = 0.4

SIMULATED_SENSOR_TYPES = ("SOIL_MOISTURE", "SOIL_MULTI", "RAIN", "TEMPERATURE", "FLOW")

# Um passo de cada vez (o laço de fundo e as rotas não podem simular juntos)
_lock = threading.Lock()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class FarmSimulator:

    def __init__(self, db: Session, user_id: int | None = None):
        self.db = db
        self.user_id = user_id
        self._weather_cache: dict = {}

    # ======================================================
    # Consultas
    # ======================================================

    def _property(self, property_id: int) -> Property:
        prop = self.db.get(Property, property_id)
        if prop is None or (self.user_id is not None and prop.user_id != self.user_id):
            raise HTTPException(status_code=404, detail="Propriedade não encontrada")
        return prop

    def _sim(self, prop: Property) -> FarmSimulation | None:
        return self.db.query(FarmSimulation).filter(FarmSimulation.property_id == prop.id).first()

    def _zones_ready(self, prop: Property) -> tuple[list[dict], list[str]]:
        """Setores que podem ser simulados e os problemas dos que não podem."""
        ready, problems = [], []
        zones = self.db.query(IrrigationZone).filter(IrrigationZone.property_id == prop.id).all()
        sensors = self.db.query(Sensor).filter(Sensor.property_id == prop.id).all()
        for zone in zones:
            plants = self.db.query(UserPlant).filter(UserPlant.zone_id == zone.id).all()
            if not plants:
                problems.append(f"{zone.name}: sem cultura no setor.")
                continue
            for up in plants:
                rule = (
                    self.db.query(IrrigationRule)
                    .filter(IrrigationRule.user_plant_id == up.id)
                    .order_by(IrrigationRule.id.desc())
                    .first()
                )
                soil = [
                    s for s in sensors
                    if s.sensor_type in ("SOIL_MOISTURE", "SOIL_MULTI") and s.user_plant_id == up.id
                ]
                if rule is None:
                    problems.append(f"{zone.name}: planta sem regra de irrigação.")
                elif not soil:
                    problems.append(f"{zone.name}: sem sensor de umidade ligado à planta.")
                else:
                    ready.append({"zone": zone, "plant": up, "rule": rule, "sensors": soil})
        return ready, problems

    def _hardware_devices(self, prop: Property) -> list[Device]:
        return (
            self.db.query(Device)
            .filter(Device.property_id == prop.id, Device.serial.isnot(None), Device.serial != "")
            .all()
        )

    # ======================================================
    # Status
    # ======================================================

    def status(self, property_id: int) -> dict:
        prop = self._property(property_id)
        sim = self._sim(prop)
        ready, problems = self._zones_ready(prop)
        hardware = self._hardware_devices(prop)
        if hardware:
            problems.insert(0, "Há equipamentos com número de série (hardware real): "
                               + ", ".join(d.name for d in hardware)
                               + ". A simulação só roda sem hardware real.")
        if not ready and not problems:
            problems.append("Nenhum setor com cultura, regra e sensor de umidade.")

        out = {
            "property_id": prop.id,
            "status": sim.status if sim else "NONE",
            "started_at": sim.started_at if sim else None,
            "sim_time": sim.sim_time if sim else None,
            "can_start": bool(ready) and not hardware,
            "problems": problems,
            "zones": [],
            "readings": 0,
            "irrigations": 0,
            "water_liters": 0.0,
        }
        if sim is None:
            return out

        state = sim.state or {}
        for zid, z in (state.get("zones") or {}).items():
            out["zones"].append({
                "zone_id": int(zid),
                "name": z.get("name"),
                "moisture_percent": round(z["theta"], 1),
                "threshold_percent": z.get("threshold"),
                "target_percent": z.get("target"),
                "irrigating": z.get("irr_steps", 0) > 0,
            })
        sensor_ids = [s.id for s in self.db.query(Sensor.id).filter(Sensor.property_id == prop.id)]
        if sensor_ids:
            out["readings"] = (
                self.db.query(SensorReading)
                .filter(SensorReading.sensor_id.in_(sensor_ids), SensorReading.simulated.is_(True))
                .count()
            )
        plant_ids = self._plant_ids(prop)
        if plant_ids:
            q = self.db.query(IrrigationEvent).filter(
                IrrigationEvent.user_plant_id.in_(plant_ids),
                IrrigationEvent.simulated.is_(True),
                IrrigationEvent.status == "IRRIGATED",
            )
            events = q.all()
            out["irrigations"] = len(events)
            out["water_liters"] = round(sum(e.volume_liters or 0 for e in events), 1)
        return out

    def _plant_ids(self, prop: Property) -> list[int]:
        zone_ids = [z.id for z in self.db.query(IrrigationZone.id).filter(IrrigationZone.property_id == prop.id)]
        if not zone_ids:
            return []
        return [p.id for p in self.db.query(UserPlant.id).filter(UserPlant.zone_id.in_(zone_ids))]

    # ======================================================
    # Iniciar / parar / apagar
    # ======================================================

    def start(self, property_id: int, backfill_days: int, confirm: bool) -> dict:
        if not confirm:
            raise HTTPException(status_code=400, detail="Confirme o início da simulação (confirm=true).")
        backfill_days = max(0, min(MAX_BACKFILL_DAYS, int(backfill_days)))
        prop = self._property(property_id)
        sim = self._sim(prop)
        if sim is not None and sim.status == "RUNNING":
            raise HTTPException(status_code=409, detail="A simulação já está rodando nesta propriedade.")

        hardware = self._hardware_devices(prop)
        if hardware:
            raise HTTPException(
                status_code=409,
                detail="Esta propriedade tem equipamentos com número de série (hardware real). "
                       "A simulação só roda em propriedade sem hardware real.",
            )
        ready, _ = self._zones_ready(prop)
        if not ready:
            raise HTTPException(
                status_code=400,
                detail="Nenhum setor pronto: é preciso cultura com regra e sensor de umidade ligado à planta.",
            )

        # Previsão do tempo (ETo e chuva). Se falhar, usa o clima padrão.
        try:
            WeatherService(self.db).refresh_if_stale(prop)
        except WeatherError:
            pass

        # Relógio da simulação em passos redondos de 15 min (leituras na hora cheia)
        now = utcnow().replace(second=0, microsecond=0)
        now = now - timedelta(minutes=now.minute % 15)
        with _lock:
            resuming = sim is not None
            if sim is None:
                sim = FarmSimulation(
                    property_id=prop.id,
                    user_id=prop.user_id,
                    status="RUNNING",
                    started_at=now,
                    sim_time=now - timedelta(days=backfill_days),
                    state={"before": self._snapshot(prop), "zones": {}},
                )
                self.db.add(sim)
            else:
                # Retomar: não recalcula o tempo em que ficou parada
                sim.status = "RUNNING"
                sim.sim_time = now

            self._turn_virtual_on(prop, ready)
            state = dict(sim.state or {})
            zones = dict(state.get("zones") or {})
            for item in ready:
                zone, rule = item["zone"], item["rule"]
                key = str(zone.id)
                if key not in zones:
                    soil = agronomy.get_soil(zone.soil_type)
                    target = rule.moisture_stop_percent or soil["field_capacity_percent"]
                    # Cada setor começa num ponto diferente, para não irrigarem todos juntos
                    start_frac = 0.25 + 0.6 * random.random()
                    zones[key] = {
                        "name": zone.name,
                        "theta": round(rule.threshold_percent + (target - rule.threshold_percent) * start_frac, 2),
                        "irr_steps": 0,
                        "irr_per_step": 0.0,
                    }
                zones[key].update({
                    "name": zone.name,
                    "threshold": rule.threshold_percent,
                    "target": rule.moisture_stop_percent,
                })
            state["zones"] = zones
            state.setdefault("seed", random.randint(1, 10_000))
            sim.state = state
            self.db.commit()

            self._advance(sim, now)
        log.info("Simulação %s na propriedade %s", "retomada" if resuming else "iniciada", prop.id)
        return self.status(prop.id)

    def stop(self, property_id: int) -> dict:
        prop = self._property(property_id)
        sim = self._sim(prop)
        if sim is None:
            raise HTTPException(status_code=404, detail="Não há simulação nesta propriedade.")
        with _lock:
            sim.status = "STOPPED"
            for dev in self.db.query(Device).filter(Device.property_id == prop.id, Device.simulated.is_(True)):
                dev.status = "OFFLINE"
            self.db.commit()
        return self.status(prop.id)

    def clear(self, property_id: int, confirm: bool) -> dict:
        """
        Apaga tudo que a simulação gerou e devolve setores, regras, sensores e
        equipamentos ao estado de antes (para cadastrar o hardware real).
        """
        if not confirm:
            raise HTTPException(status_code=400, detail="Confirme a remoção dos dados simulados (confirm=true).")
        prop = self._property(property_id)
        sim = self._sim(prop)
        with _lock:
            sensor_ids = [s.id for s in self.db.query(Sensor.id).filter(Sensor.property_id == prop.id)]
            plant_ids = self._plant_ids(prop)
            readings = events = 0
            if sensor_ids:
                readings = (
                    self.db.query(SensorReading)
                    .filter(SensorReading.sensor_id.in_(sensor_ids), SensorReading.simulated.is_(True))
                    .delete(synchronize_session=False)
                )
            if plant_ids:
                events = (
                    self.db.query(IrrigationEvent)
                    .filter(IrrigationEvent.user_plant_id.in_(plant_ids), IrrigationEvent.simulated.is_(True))
                    .delete(synchronize_session=False)
                )
            before = (sim.state or {}).get("before", {}) if sim else {}
            self._restore(prop, before)
            if sim is not None:
                self.db.delete(sim)
            self.db.commit()
        return {"property_id": prop.id, "readings_deleted": readings, "events_deleted": events}

    def _snapshot(self, prop: Property) -> dict:
        zones = self.db.query(IrrigationZone).filter(IrrigationZone.property_id == prop.id).all()
        plant_ids = self._plant_ids(prop)
        rules = (
            self.db.query(IrrigationRule).filter(IrrigationRule.user_plant_id.in_(plant_ids)).all()
            if plant_ids else []
        )
        sensors = self.db.query(Sensor).filter(Sensor.property_id == prop.id).all()
        devices = self.db.query(Device).filter(Device.property_id == prop.id).all()
        return {
            "zones": {str(z.id): bool(z.enabled) for z in zones},
            "rules": {str(r.id): bool(r.enabled) for r in rules},
            "sensors": {str(s.id): bool(s.enabled) for s in sensors},
            "devices": {str(d.id): d.status for d in devices},
        }

    def _turn_virtual_on(self, prop: Property, ready: list[dict]) -> None:
        now = utcnow()
        for sen in self.db.query(Sensor).filter(Sensor.property_id == prop.id):
            if sen.sensor_type in SIMULATED_SENSOR_TYPES:
                sen.simulated = True
                sen.enabled = True
        for dev in self.db.query(Device).filter(Device.property_id == prop.id):
            dev.simulated = True
            dev.status = "ONLINE"
            dev.last_seen_at = now
        for item in ready:
            item["zone"].enabled = True
            item["rule"].enabled = True

    def _restore(self, prop: Property, before: dict) -> None:
        zones_b = before.get("zones", {})
        rules_b = before.get("rules", {})
        sensors_b = before.get("sensors", {})
        devices_b = before.get("devices", {})
        for z in self.db.query(IrrigationZone).filter(IrrigationZone.property_id == prop.id):
            if str(z.id) in zones_b:
                z.enabled = zones_b[str(z.id)]
        plant_ids = self._plant_ids(prop)
        if plant_ids:
            for r in self.db.query(IrrigationRule).filter(IrrigationRule.user_plant_id.in_(plant_ids)):
                if str(r.id) in rules_b:
                    r.enabled = rules_b[str(r.id)]
        for s in self.db.query(Sensor).filter(Sensor.property_id == prop.id):
            if s.simulated:
                s.simulated = False
                s.last_value = None
                s.last_reading_at = None
            if str(s.id) in sensors_b:
                s.enabled = sensors_b[str(s.id)]
        for d in self.db.query(Device).filter(Device.property_id == prop.id):
            if d.simulated:
                d.simulated = False
                d.last_seen_at = None
                d.status = devices_b.get(str(d.id), "OFFLINE")

    # ======================================================
    # Passo da simulação
    # ======================================================

    def _weather(self, prop: Property, local_date) -> dict:
        key = (prop.id, local_date)
        if key not in self._weather_cache:
            day = WeatherService(self.db).day(prop, local_date)
            self._weather_cache[key] = {
                "eto": day.et0_mm if day and day.et0_mm is not None else DEFAULT_ETO_MM,
                "rain": day.precipitation_mm if day and day.precipitation_mm else 0.0,
                "tmin": day.temp_min_c if day and day.temp_min_c is not None else DEFAULT_TMIN_C,
                "tmax": day.temp_max_c if day and day.temp_max_c is not None else DEFAULT_TMAX_C,
            }
        return self._weather_cache[key]

    def _advance(self, sim: FarmSimulation, until: datetime) -> int:
        """Avança a simulação em passos de 15 min até `until`. Chamar com _lock."""
        prop = self.db.get(Property, sim.property_id)
        if prop is None:
            return 0
        tz = property_tz(prop)
        state = dict(sim.state or {})
        zones_state = {k: dict(v) for k, v in (state.get("zones") or {}).items()}
        rng = random.Random(f"{state.get('seed', 1)}-{sim.sim_time.isoformat()}")

        # Dados fixos de cada setor (solo, raiz, Kc, sensores)
        ready, _ = self._zones_ready(prop)
        info: dict[str, dict] = {}
        for item in ready:
            zone, up, rule = item["zone"], item["plant"], item["rule"]
            key = str(zone.id)
            if key not in zones_state:
                continue
            soil = agronomy.get_soil(zone.soil_type)
            system = agronomy.get_system(zone.irrigation_system)
            tpl = (
                self.db.query(PlantStageTemplate)
                .filter(PlantStageTemplate.plant_catalog_id == up.catalog_id,
                        PlantStageTemplate.stage == up.stage)
                .first()
            )
            info[key] = {
                "zone": zone,
                "sensors": item["sensors"],
                "cc": soil["field_capacity_percent"],
                "pmp": soil["wilting_point_percent"],
                "root_mm": max(50.0, ((tpl.root_depth_cm if tpl and tpl.root_depth_cm else 20.0) * 10)),
                "kc": tpl.kc if tpl and tpl.kc else 1.0,
                "area": zone.area_m2 or up.area_m2,
                "eff": system.get("efficiency", 0.9),
                "wet": system.get("wetted_fraction", 1.0) or 1.0,
                "rule": rule,
            }

        sensors = self.db.query(Sensor).filter(
            Sensor.property_id == prop.id, Sensor.simulated.is_(True), Sensor.enabled.is_(True)
        ).all()
        rain_sensors = [s for s in sensors if s.sensor_type == "RAIN"]
        temp_sensors = [s for s in sensors if s.sensor_type == "TEMPERATURE"]
        flow_sensors = [s for s in sensors if s.sensor_type == "FLOW"]
        devices = self.db.query(Device).filter(Device.property_id == prop.id, Device.simulated.is_(True)).all()
        svc = SensorReadingService(self.db)

        t = _aware(sim.sim_time)
        until = _aware(until)
        if t.minute % 15 or t.second or t.microsecond:
            t = t.replace(second=0, microsecond=0) - timedelta(minutes=t.minute % 15)
        if until - t > MAX_CATCH_UP + timedelta(days=MAX_BACKFILL_DAYS):
            t = until - MAX_CATCH_UP
        steps = 0
        rain_hour = 0.0
        dt_h = STEP.total_seconds() / 3600

        while t + STEP <= until:
            t = t + STEP
            steps += 1
            local = t.astimezone(tz)
            mid_h = (local - STEP / 2).hour + (local - STEP / 2).minute / 60
            w = self._weather(prop, (local - STEP / 2).date())

            # Chuva do passo (concentrada à tarde)
            rain_step = w["rain"] / (len(RAIN_HOURS) / dt_h) if int(mid_h) in RAIN_HOURS else 0.0
            rain_hour += rain_step

            for key, z in zones_state.items():
                i = info.get(key)
                if i is None:
                    continue
                # Evapotranspiração (curva de seno entre 6 h e 18 h)
                if 6 <= mid_h <= 18:
                    eto_h = w["eto"] * (math.pi / 24) * math.sin(math.pi * (mid_h - 6) / 12)
                    etc_mm = eto_h * i["kc"] * dt_h
                    z["theta"] -= etc_mm / i["root_mm"] * 100
                # Chuva
                if rain_step > 0:
                    z["theta"] += rain_step * RAIN_INFILTRATION / i["root_mm"] * 100
                # Irrigação em andamento (válvula virtual aberta)
                if z.get("irr_steps", 0) > 0:
                    z["theta"] += z.get("irr_per_step", 0.0)
                    z["irr_steps"] -= 1
                # Drenagem do excesso acima da capacidade de campo
                if z["theta"] > i["cc"]:
                    z["theta"] -= (z["theta"] - i["cc"]) * (1 - 0.6 ** dt_h)
                z["theta"] = max(i["pmp"] - 2, min(i["cc"] + 8, z["theta"]))

            if local.minute != 0:
                continue

            # ---- De hora em hora: leituras dos sensores virtuais ----
            hour = local.hour + local.minute / 60
            temp = w["tmin"] + (w["tmax"] - w["tmin"]) * (0.5 + 0.5 * math.sin(math.pi * (hour - 9) / 12))
            for s in rain_sensors:
                svc.create_for_sensor(s, SensorValueIn(rain_mm=round(rain_hour, 2)), at=t, simulated=True)
            rain_hour = 0.0
            for s in temp_sensors:
                svc.create_for_sensor(s, SensorValueIn(temperature_c=round(temp, 1)), at=t, simulated=True)
            # Equipamentos virtuais dão sinal de vida a cada hora
            for d in devices:
                d.last_seen_at = t
                d.status = "ONLINE"

            for key, z in zones_state.items():
                i = info.get(key)
                if i is None:
                    continue
                value = max(0.0, min(100.0, z["theta"] + rng.gauss(0, SENSOR_NOISE)))
                decision = None
                for s in i["sensors"]:
                    if not s.enabled or not s.simulated:
                        continue
                    res = svc.create_for_sensor(
                        s, SensorValueIn(moisture_percent=round(value, 1)), at=t, simulated=True
                    )
                    decision = decision or res.get("decision")
                if decision and decision.get("should_irrigate"):
                    self._open_valve(z, i, decision, t, flow_sensors, svc)

            sim.sim_time = t
            state["zones"] = zones_state
            sim.state = {**state, "zones": {k: dict(v) for k, v in zones_state.items()}}
            self.db.commit()

        sim.sim_time = t
        sim.state = {**state, "zones": {k: dict(v) for k, v in zones_state.items()}}
        self.db.commit()
        return steps

    def _open_valve(self, z: dict, i: dict, decision: dict, t: datetime, flow_sensors, svc) -> None:
        duration = max(1, int(decision.get("duration_minutes") or 0))
        steps = max(1, math.ceil(duration / 15))
        volume = decision.get("volume_liters")
        if volume and i["area"]:
            # L/m² = mm; a água fica na faixa molhada
            net_mm = volume * i["eff"] / (i["area"] * i["wet"])
            gain = net_mm / i["root_mm"] * 100
        else:
            gain = max(0.0, (i["rule"].moisture_stop_percent or i["cc"]) - z["theta"])
        z["irr_steps"] = steps
        z["irr_per_step"] = gain / steps
        if volume:
            for s in flow_sensors:
                if s.zone_id in (None, i["zone"].id):
                    svc.create_for_sensor(s, SensorValueIn(flow_liters=round(volume, 1)), at=t, simulated=True)


def tick_all(session_factory) -> int:
    """Avança todas as simulações em andamento até agora (laço de fundo)."""
    total = 0
    with session_factory() as db:
        sims = db.query(FarmSimulation).filter(FarmSimulation.status == "RUNNING").all()
        for sim in sims:
            try:
                with _lock:
                    db.refresh(sim)
                    if sim.status != "RUNNING":
                        continue
                    total += FarmSimulator(db)._advance(sim, utcnow())
            except Exception:  # noqa: BLE001
                db.rollback()
                log.exception("Falha ao avançar a simulação da propriedade %s", sim.property_id)
    return total
