from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone, timedelta

import math

from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.irrigation_zone import IrrigationZone
from app.models.property import Property
from app.models.sensor import Sensor

from app.models.user_plant import UserPlant
from app.models.irrigation_rule import IrrigationRule
from app.models.sensor import SensorReading
from app.models.irrigation_event import IrrigationEvent


# ============================================================
# STATUS
# ============================================================

STATUS_IRRIGATED = "IRRIGATED"
STATUS_SKIPPED = "SKIPPED"


# ============================================================
# REASONS
# ============================================================

REASON_RULE_DISABLED = "RULE_DISABLED"
REASON_NO_SENSOR = "NO_SENSOR"
REASON_NO_RULE = "NO_RULE"
REASON_COOLDOWN = "COOLDOWN"
REASON_RAIN = "RAIN"
REASON_MOISTURE_HIGH = "MOISTURE_HIGH"
REASON_MOISTURE_OK = "MOISTURE_OK"
REASON_MOISTURE_LOW = "MOISTURE_LOW"
REASON_RAIN_FORECAST = "RAIN_FORECAST"
REASON_ZONE_DISABLED = "ZONE_DISABLED"

# Se a umidade estiver mais de X pontos abaixo do limiar, a planta está em
# situação crítica: a PREVISÃO de chuva não segura a irrigação.
FORECAST_CRITICAL_MARGIN = 10.0


# ============================================================
# DATE / TIME
# ============================================================

def utcnow() -> datetime:
    """
    Retorna a data/hora atual em UTC.
    """
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime) -> datetime:
    """
    Garante que o datetime tenha timezone.
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)

    return dt


# ============================================================
# BUSCA DE EVENTOS
# ============================================================

def _last_event(
    db: Session,
    user_plant_id: int,
) -> IrrigationEvent | None:
    """
    Retorna o último evento registrado para a planta.
    """

    return (
        db.query(IrrigationEvent)
        .filter(
            IrrigationEvent.user_plant_id == user_plant_id
        )
        .order_by(desc(IrrigationEvent.id))
        .first()
    )


def _last_irrigation_event(
    db: Session,
    user_plant_id: int,
) -> IrrigationEvent | None:
    """
    Retorna somente a última irrigação realmente realizada.

    Isso é importante para o cooldown.

    Um evento SKIPPED não deve reiniciar o intervalo
    de irrigação.
    """

    return (
        db.query(IrrigationEvent)
        .filter(
            IrrigationEvent.user_plant_id == user_plant_id,
            IrrigationEvent.status == STATUS_IRRIGATED,
        )
        .order_by(desc(IrrigationEvent.id))
        .first()
    )


# ============================================================
# BUSCA DE SENSOR
# ============================================================

def _last_sensor(
    db: Session,
    user_plant_id: int,
) -> SensorReading | None:
    """
    Retorna a leitura mais recente do sensor.
    """

    return (
        db.query(SensorReading)
        .filter(
            SensorReading.user_plant_id == user_plant_id,
            SensorReading.humidity.isnot(None),
        )
        .order_by(desc(SensorReading.id))
        .first()
    )


def _get_moisture_percent(
    sensor: SensorReading | None,
) -> float | None:
    """
    Obtém a umidade do sensor.

    Compatível com o modelo atual:

    humidity

    E também com uma possível versão futura:

    current_moisture_percent
    """

    if not sensor:
        return None

    value = getattr(
        sensor,
        "current_moisture_percent",
        None,
    )

    if value is None:
        value = getattr(
            sensor,
            "humidity",
            None,
        )

    if value is None:
        return None

    return float(value)


def _get_rain_mm(
    sensor: SensorReading | None,
) -> float:
    """
    Obtém a quantidade de chuva da leitura.

    Como o modelo atual ainda pode não possuir rain_mm,
    o valor padrão será 0.
    """

    if not sensor:
        return 0.0

    value = getattr(
        sensor,
        "rain_mm",
        None,
    )

    if value is None:
        return 0.0

    return float(value or 0.0)


# ============================================================
# DECISÃO DA IRRIGAÇÃO
# ============================================================

def decide_for_rule(
    now: datetime,
    rule: IrrigationRule,
    moisture_percent: float | None,
    rain_mm: float,
    last_irrigation_at: datetime | None,
    forecast_rain_mm: float | None = None,
    forecast_probability: float | None = None,
) -> tuple[bool, str, str]:
    """
    Decide se a planta deve ser irrigada.

    Retorna:

    (
        should_irrigate,
        reason_code,
        human_note
    )
    """

    # --------------------------------------------------------
    # 1. REGRA DESABILITADA
    # --------------------------------------------------------

    if not rule.enabled:
        return (
            False,
            REASON_RULE_DISABLED,
            "Regra desabilitada",
        )

    # --------------------------------------------------------
    # 2. SEM SENSOR
    # --------------------------------------------------------

    if moisture_percent is None:
        return (
            False,
            REASON_NO_SENSOR,
            "Sem leitura de sensor",
        )

    # --------------------------------------------------------
    # 3. COOLDOWN
    # --------------------------------------------------------

    if last_irrigation_at is not None:

        last_irrigation_at = _ensure_aware(
            last_irrigation_at
        )

        next_allowed = (
            last_irrigation_at
            + timedelta(
                minutes=rule.min_interval_minutes
            )
        )

        if now < next_allowed:

            remaining_seconds = (
                next_allowed - now
            ).total_seconds()

            remaining_minutes = max(
                0,
                int(remaining_seconds // 60),
            )

            return (
                False,
                REASON_COOLDOWN,
                (
                    "Intervalo mínimo ainda não "
                    f"atingido ({remaining_minutes} min)"
                ),
            )

    # --------------------------------------------------------
    # 4. CHUVA
    # --------------------------------------------------------

    rain_skip_mm = float(
        getattr(
            rule,
            "rain_skip_mm",
            0.0,
        )
        or 0.0
    )

    if (
        rain_skip_mm > 0
        and rain_mm >= rain_skip_mm
    ):
        return (
            False,
            REASON_RAIN,
            (
                "Chuva detectada "
                f"(rain_mm={rain_mm:.2f} "
                f">= {rain_skip_mm:.2f})"
            ),
        )

    # --------------------------------------------------------
    # 4b. PREVISÃO DE CHUVA (Open-Meteo)
    # --------------------------------------------------------

    critical = moisture_percent < (
        rule.threshold_percent - FORECAST_CRITICAL_MARGIN
    )

    if (
        not critical
        and rain_skip_mm > 0
        and forecast_rain_mm is not None
        and forecast_rain_mm >= rain_skip_mm
        and (forecast_probability or 0)
        >= settings.RAIN_FORECAST_MIN_PROBABILITY
        and moisture_percent <= rule.threshold_percent
    ):
        return (
            False,
            REASON_RAIN_FORECAST,
            (
                "Chuva prevista para hoje "
                f"({forecast_rain_mm:.1f} mm, "
                f"{forecast_probability:.0f}%)"
            ),
        )

    # --------------------------------------------------------
    # 5. UMIDADE ALTA
    # --------------------------------------------------------

    moisture_stop = float(
        getattr(
            rule,
            "moisture_stop_percent",
            100.0,
        )
        or 100.0
    )

    # A trava só faz sentido se estiver ACIMA do limiar de irrigação;
    # caso contrário ela bloquearia plantas que realmente precisam de água.
    if (
        moisture_stop > rule.threshold_percent
        and moisture_percent >= moisture_stop
    ):

        return (
            False,
            REASON_MOISTURE_HIGH,
            (
                "Umidade alta "
                f"(={moisture_percent:.1f}% "
                f">= {moisture_stop:.1f}%)"
            ),
        )

    # --------------------------------------------------------
    # 6. REGRA PRINCIPAL
    # --------------------------------------------------------

    if moisture_percent <= rule.threshold_percent:

        return (
            True,
            REASON_MOISTURE_LOW,
            "Umidade abaixo do limiar",
        )

    return (
        False,
        REASON_MOISTURE_OK,
        "Umidade acima do limiar",
    )


# ============================================================
# REGISTRO DO EVENTO
# ============================================================

def log_event(
    db: Session,
    user_id: int,
    user_plant_id: int,
    stage: str | None,
    moisture_percent: float | None,
    threshold_percent: float | None,
    should_irrigate: bool,
    duration_minutes: int | None,
    rule_source: str,
    note: str | None,
    status: str,
    reason: str | None,
    zone_id: int | None = None,
    volume_liters: float | None = None,
    volume_source: str | None = None,
    created_at: datetime | None = None,
    simulated: bool = False,
) -> IrrigationEvent:
    """
    Registra o resultado da decisão do Engine
    na tabela irrigation_events.
    """

    event = IrrigationEvent(
        user_id=user_id,
        user_plant_id=user_plant_id,
        stage=stage,
        moisture_percent=moisture_percent,
        threshold_percent=threshold_percent,
        should_irrigate=1 if should_irrigate else 0,
        duration_minutes=duration_minutes,
        rule_source=rule_source,
        note=note,
        status=status,
        reason=reason,
        zone_id=zone_id,
        volume_liters=volume_liters,
        volume_source=volume_source,
        simulated=simulated,
    )
    if created_at is not None:
        event.created_at = created_at

    db.add(event)
    db.commit()
    db.refresh(event)

    return event


# ============================================================
# AVALIAÇÃO DE UMA PLANTA
# ============================================================

def _property_rain_24h(
    db: Session,
    property_id: int | None,
    zone_id: int | None,
    now: datetime,
) -> float:
    """
    Soma a chuva medida nas últimas 24 h pelos sensores de chuva da
    propriedade (sensores sem setor valem para todos os setores).
    """
    if property_id is None:
        return 0.0

    sensors = db.query(Sensor.id).filter(
        Sensor.property_id == property_id,
        Sensor.sensor_type == "RAIN",
        Sensor.enabled == True,  # noqa: E712
    )
    if zone_id is not None:
        sensors = sensors.filter(
            (Sensor.zone_id == zone_id) | (Sensor.zone_id.is_(None))
        )

    total = (
        db.query(func.coalesce(func.sum(SensorReading.rain_mm), 0.0))
        .filter(
            SensorReading.sensor_id.in_(sensors.subquery().select()),
            SensorReading.created_at >= now - timedelta(hours=24),
            SensorReading.created_at <= now,
        )
        .scalar()
    )
    return float(total or 0.0)


def _water_for_irrigation(
    rule: IrrigationRule,
    zone: IrrigationZone | None,
) -> tuple[int, float | None, str | None]:
    """
    Duração e volume da irrigação.

    - Setor com vazão (L/min): se a regra tem o volume necessário, o tempo
      passa a ser volume / vazão; o volume gasto é vazão x tempo.
    - Sem vazão: usa a duração da regra e o volume estimado pelo cálculo
      agronômico (quando existir).
    """
    duration = int(rule.duration_minutes)

    if zone is not None and zone.flow_rate_lpm:
        if rule.volume_liters:
            duration = max(1, math.ceil(rule.volume_liters / zone.flow_rate_lpm))
        return duration, round(zone.flow_rate_lpm * duration, 2), "FLOW_RATE"

    if rule.volume_liters:
        return duration, round(float(rule.volume_liters), 2), "RULE_ESTIMATE"

    return duration, None, None


def evaluate_user_plant(
    db: Session,
    up: UserPlant,
    now: datetime | None = None,
    rule_source: str = "engine",
    simulated: bool = False,
) -> dict:
    """
    Avalia uma planta do usuário, registra o evento e devolve o detalhe.

    Usado pela rodada completa do engine (run_engine_once) e também
    logo após uma nova leitura de sensor.

    Passos:
    1. Regra ativa mais recente e setor/propriedade da planta
    2. Última leitura de umidade + chuva medida (planta e sensores de chuva)
    3. Previsão de chuva do dia (cache da Open-Meteo)
    4. Última irrigação realizada (cooldown)
    5. Decide, calcula tempo e água, e registra o evento
    """

    now = now or utcnow()

    rule = (
        db.query(IrrigationRule)
        .filter(
            IrrigationRule.user_plant_id == up.id,
            IrrigationRule.enabled == True,  # noqa: E712
        )
        .order_by(IrrigationRule.id.desc())
        .first()
    )

    zone = db.get(IrrigationZone, up.zone_id) if up.zone_id else None
    prop = db.get(Property, zone.property_id) if zone else None

    last_sensor = _last_sensor(db, up.id)
    moisture = _get_moisture_percent(last_sensor)
    rain_mm = max(
        _get_rain_mm(last_sensor),
        _property_rain_24h(db, prop.id if prop else None, up.zone_id, now),
    )

    forecast_rain = forecast_prob = None
    if prop is not None:
        from app.services.weather_service import WeatherService

        today = WeatherService(db).today(prop, now)
        if today is not None:
            forecast_rain = today.precipitation_mm
            forecast_prob = today.precipitation_probability

    last_irrigation_event = _last_irrigation_event(db, up.id)
    last_irrigation_at = (
        last_irrigation_event.created_at if last_irrigation_event else None
    )

    if rule is None:
        should_irrigate = False
        reason_code = REASON_NO_RULE
        note = "Sem regra ativa para esta planta."
    elif zone is not None and not zone.enabled:
        should_irrigate = False
        reason_code = REASON_ZONE_DISABLED
        note = f"Setor {zone.name} desativado."
    else:
        should_irrigate, reason_code, note = decide_for_rule(
            now=now,
            rule=rule,
            moisture_percent=moisture,
            rain_mm=rain_mm,
            last_irrigation_at=last_irrigation_at,
            forecast_rain_mm=forecast_rain,
            forecast_probability=forecast_prob,
        )

    status = STATUS_IRRIGATED if should_irrigate else STATUS_SKIPPED
    # Quando irrigou, não guardamos motivo de bloqueio.
    reason_to_save = None if should_irrigate else reason_code

    duration = volume = volume_source = None
    if should_irrigate and rule is not None:
        duration, volume, volume_source = _water_for_irrigation(rule, zone)

    event = log_event(
        db=db,
        user_id=up.user_id,
        user_plant_id=up.id,
        stage=up.stage,
        moisture_percent=moisture,
        threshold_percent=rule.threshold_percent if rule else None,
        should_irrigate=should_irrigate,
        duration_minutes=duration,
        rule_source=rule_source,
        note=note,
        status=status,
        reason=reason_to_save,
        zone_id=up.zone_id,
        volume_liters=volume,
        volume_source=volume_source,
        created_at=now,
        simulated=simulated,
    )

    return {
        "event_id": event.id,
        "user_plant_id": up.id,
        "zone_id": up.zone_id,
        "rule_id": rule.id if rule else None,
        "status": status,
        "should_irrigate": should_irrigate,
        "reason": reason_to_save,
        "reason_code": reason_code,
        "note": note,
        "stage": up.stage,
        "moisture_percent": moisture,
        "rain_mm": rain_mm,
        "forecast_rain_mm": forecast_rain,
        "forecast_probability": forecast_prob,
        "threshold_percent": rule.threshold_percent if rule else None,
        "duration_minutes": duration or 0,
        "volume_liters": volume,
        "volume_source": volume_source,
        "last_irrigation_at": (
            _ensure_aware(last_irrigation_at).isoformat()
            if last_irrigation_at
            else None
        ),
    }


# ============================================================
# ENGINE PRINCIPAL
# ============================================================

def run_engine_once(
    db: Session,
    user_id: int | None = None,
) -> dict:
    """
    Executa uma rodada do sistema de irrigação.

    - user_id informado: avalia só as plantas desse usuário (rota /engine/run).
    - user_id None: avalia todas as plantas (uso interno / agendador).
    """

    now = utcnow()

    query = db.query(UserPlant)
    if user_id is not None:
        query = query.filter(UserPlant.user_id == user_id)

    plants_irrigated = 0
    plants_blocked = 0
    blocked_breakdown: dict[str, int] = defaultdict(int)
    details: list[dict] = []

    user_plants = query.all()

    for up in user_plants:
        detail = evaluate_user_plant(db, up, now=now)
        details.append(detail)

        if detail["should_irrigate"]:
            plants_irrigated += 1
        else:
            plants_blocked += 1
            blocked_breakdown[detail["reason_code"]] += 1

    return {
        "plants_evaluated": len(user_plants),
        "plants_irrigated": plants_irrigated,
        "plants_blocked": plants_blocked,
        "blocked_breakdown": dict(blocked_breakdown),
        "details": details,
        "ran_at": now.isoformat(),
    }
