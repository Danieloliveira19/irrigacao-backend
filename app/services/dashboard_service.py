from datetime import datetime, timezone, timedelta

from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.models.user_plant import UserPlant
from app.models.plant_catalog import PlantCatalog
from app.models.plant import Plant
from app.models.irrigation_rule import IrrigationRule
from app.models.sensor import SensorReading
from app.models.irrigation_event import IrrigationEvent


class DashboardService:

    def __init__(self, db: Session):
        self.db = db

    # ==========================================================
    # SENSOR
    # ==========================================================

    def _last_sensor(self, user_plant_id: int):
        return (
            self.db.query(SensorReading)
            .filter(
                SensorReading.user_plant_id == user_plant_id,
                SensorReading.humidity.isnot(None),
            )
            .order_by(desc(SensorReading.id))
            .first()
        )

    # ==========================================================
    # ÚLTIMO EVENTO
    # ==========================================================

    def _last_event(self, user_plant_id: int):
        return (
            self.db.query(IrrigationEvent)
            .filter(
                IrrigationEvent.user_plant_id == user_plant_id
            )
            .order_by(desc(IrrigationEvent.id))
            .first()
        )

    # ==========================================================
    # ÚLTIMA IRRIGAÇÃO REAL
    # ==========================================================

    def _last_irrigation(self, user_plant_id: int):
        return (
            self.db.query(IrrigationEvent)
            .filter(
                IrrigationEvent.user_plant_id == user_plant_id,
                IrrigationEvent.status == "IRRIGATED",
            )
            .order_by(desc(IrrigationEvent.id))
            .first()
        )

    # ==========================================================
    # REGRA
    # ==========================================================

    def _rule(self, user_plant_id: int):
        return (
            self.db.query(IrrigationRule)
            .filter(
                IrrigationRule.user_plant_id == user_plant_id,
                IrrigationRule.enabled == True,
            )
            .order_by(IrrigationRule.id.asc())
            .first()
        )

    # ==========================================================
    # CATÁLOGO
    # ==========================================================

    def _catalog(self, catalog_id: int | None):
        if catalog_id is None:
            return None

        return (
            self.db.query(PlantCatalog)
            .filter(
                PlantCatalog.id == catalog_id
            )
            .first()
        )

    # ==========================================================
    # DASHBOARD
    # ==========================================================

    def get_dashboard(self, user_id: int) -> dict:

        user_plants = (
            self.db.query(UserPlant)
            .filter(
                UserPlant.user_id == user_id
            )
            .all()
        )

        total_plants = len(user_plants)

        total_events = (
            self.db.query(IrrigationEvent)
            .filter(
                IrrigationEvent.user_id == user_id
            )
            .count()
        )

        total_irrigated = (
            self.db.query(IrrigationEvent)
            .filter(
                IrrigationEvent.user_id == user_id,
                IrrigationEvent.status == "IRRIGATED",
            )
            .count()
        )

        total_skipped = (
            self.db.query(IrrigationEvent)
            .filter(
                IrrigationEvent.user_id == user_id,
                IrrigationEvent.status == "SKIPPED",
            )
            .count()
        )

        last_event = (
            self.db.query(IrrigationEvent)
            .filter(
                IrrigationEvent.user_id == user_id
            )
            .order_by(desc(IrrigationEvent.id))
            .first()
        )

        plants_needing_irrigation = 0
        plants_ready_to_irrigate = 0
        plants_blocked = 0

        plants = []

        now = datetime.now(timezone.utc)

        # ======================================================
        # CADA PLANTA
        # ======================================================

        for up in user_plants:

            catalog = self._catalog(up.catalog_id)

            plant_name = None

            if catalog:
                plant_name = catalog.name
            elif up.plant_id:
                custom = (
                    self.db.query(Plant)
                    .filter(Plant.id == up.plant_id)
                    .first()
                )
                plant_name = custom.name if custom else None

            # --------------------------------------------------
            # REGRA
            # --------------------------------------------------

            rule = self._rule(up.id)

            # --------------------------------------------------
            # SENSOR
            # --------------------------------------------------

            sensor = self._last_sensor(up.id)

            moisture = None

            if sensor:

                moisture = getattr(
                    sensor,
                    "humidity",
                    None,
                )

                if moisture is not None:
                    moisture = float(moisture)

            # --------------------------------------------------
            # ÚLTIMO EVENTO
            # --------------------------------------------------

            last_event = self._last_event(up.id)

            # --------------------------------------------------
            # ÚLTIMA IRRIGAÇÃO REAL
            # --------------------------------------------------

            last_irrigation = self._last_irrigation(up.id)

            last_irrigation_at = None

            if (
                last_irrigation
                and last_irrigation.created_at
            ):
                last_irrigation_at = (
                    last_irrigation.created_at.isoformat()
                )

            # --------------------------------------------------
            # CONFIGURAÇÃO
            # --------------------------------------------------

            threshold = None
            duration = None
            min_interval = None

            if rule:

                threshold = rule.threshold_percent

                duration = rule.duration_minutes

                min_interval = rule.min_interval_minutes

            # --------------------------------------------------
            # VOLUME
            # --------------------------------------------------

            recommended_volume = None

            if rule and rule.volume_liters is not None:
                recommended_volume = rule.volume_liters

            elif catalog:
                recommended_volume = (
                    catalog.default_volume_liters
                )

            # ==================================================
            # ESTADO ATUAL DA PLANTA
            # ==================================================

            status = "SKIPPED"
            reason = None

            needs_irrigation = False
            ready_to_irrigate = False

            # --------------------------------------------------
            # SEM SENSOR
            # --------------------------------------------------

            if moisture is None:

                status = "SKIPPED"
                reason = "NO_SENSOR"

            # --------------------------------------------------
            # SEM REGRA
            # --------------------------------------------------

            elif rule is None:

                status = "SKIPPED"
                reason = "NO_RULE"

            # --------------------------------------------------
            # COM SENSOR + REGRA
            # --------------------------------------------------

            else:

                # ==============================================
                # UMIDADE BAIXA
                # ==============================================

                if moisture <= threshold:

                    needs_irrigation = True

                    # ==========================================
                    # COOLDOWN
                    # ==========================================

                    if (
                        last_irrigation
                        and last_irrigation.created_at
                        and min_interval is not None
                    ):

                        last_time = (
                            last_irrigation.created_at
                        )

                        if last_time.tzinfo is None:
                            last_time = (
                                last_time.replace(
                                    tzinfo=timezone.utc
                                )
                            )

                        next_allowed = (
                            last_time
                            + timedelta(
                                minutes=min_interval
                            )
                        )

                        if now < next_allowed:

                            status = "SKIPPED"
                            reason = "COOLDOWN"

                        else:

                            status = "READY"
                            reason = "MOISTURE_LOW"
                            ready_to_irrigate = True

                    else:

                        status = "READY"
                        reason = "MOISTURE_LOW"
                        ready_to_irrigate = True

                # ==============================================
                # UMIDADE OK
                # ==============================================

                else:

                    status = "SKIPPED"
                    reason = "MOISTURE_OK"

            # ==================================================
            # CONTADORES
            # ==================================================

            if needs_irrigation:
                plants_needing_irrigation += 1

            if ready_to_irrigate:
                plants_ready_to_irrigate += 1

            if (
                needs_irrigation
                and not ready_to_irrigate
            ):
                plants_blocked += 1

            # ==================================================
            # PLANTA
            # ==================================================

            plants.append(
                {
                    "user_plant_id": up.id,

                    "plant_name": plant_name,

                    "nickname": up.nickname,

                    "stage": up.stage,

                    "moisture_percent": moisture,

                    "threshold_percent": threshold,

                    "status": status,

                    "reason": reason,

                    "duration_minutes": duration,

                    "recommended_volume_liters": (
                        recommended_volume
                    ),

                    "last_irrigation_at": (
                        last_irrigation_at
                    ),
                }
            )

        # ======================================================
        # RETORNO
        # ======================================================

        # Consumo de água (estimado) hoje e nos últimos 7 dias
        from app.services.water_report_service import WaterReportService

        water = WaterReportService(self.db, user_id).report(group_by="day")
        days = water["items"]

        return {
            "user_id": user_id,

            "water_liters_today": days[-1]["liters"] if days else 0.0,
            "water_liters_7d": round(sum(d["liters"] for d in days[-7:]), 2),
            "water_liters_30d": water["total_liters"],

            "total_plants": total_plants,

            "total_events": total_events,

            "total_irrigated": total_irrigated,

            "total_skipped": total_skipped,

            "plants_needing_irrigation": (
                plants_needing_irrigation
            ),

            "plants_ready_to_irrigate": (
                plants_ready_to_irrigate
            ),

            "plants_blocked": plants_blocked,

            "last_event_at": (
                last_event.created_at.isoformat()
                if last_event
                and last_event.created_at
                else None
            ),

            "plants": plants,
        }