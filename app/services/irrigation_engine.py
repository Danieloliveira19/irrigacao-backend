from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone, timedelta

from sqlalchemy import desc
from sqlalchemy.orm import Session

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
            SensorReading.user_plant_id == user_plant_id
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

    if moisture_percent >= moisture_stop:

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
    )

    db.add(event)
    db.commit()
    db.refresh(event)

    return event


# ============================================================
# ENGINE PRINCIPAL
# ============================================================

def run_engine_once(
    db: Session,
) -> dict:
    """
    Executa uma rodada do sistema de irrigação.

    Para cada planta:

    1. Busca a regra ativa
    2. Busca o último sensor
    3. Obtém umidade
    4. Obtém chuva
    5. Verifica última irrigação
    6. Verifica cooldown
    7. Verifica chuva
    8. Verifica umidade alta
    9. Verifica threshold
    10. Registra o evento
    11. Retorna o resultado

    Retorno:

    {
        "plants_evaluated": ...,
        "plants_irrigated": ...,
        "plants_blocked": ...,
        "blocked_breakdown": {...},
        "details": [...],
        "ran_at": ...
    }
    """

    now = utcnow()

    plants_evaluated = 0
    plants_irrigated = 0
    plants_blocked = 0

    blocked_breakdown = defaultdict(int)

    details: list[dict] = []

    # ========================================================
    # BUSCA TODAS AS PLANTAS
    # ========================================================

    user_plants = (
        db.query(UserPlant)
        .all()
    )

    # ========================================================
    # PROCESSA CADA PLANTA
    # ========================================================

    for up in user_plants:

        plants_evaluated += 1

        # ----------------------------------------------------
        # REGRA ATIVA MAIS RECENTE
        # ----------------------------------------------------

        rule = (
            db.query(IrrigationRule)
            .filter(
                IrrigationRule.user_plant_id == up.id,
                IrrigationRule.enabled == True,
            )
            .order_by(
                IrrigationRule.id.desc()
            )
            .first()
        )

        # ----------------------------------------------------
        # ÚLTIMO SENSOR
        # ----------------------------------------------------

        last_sensor = _last_sensor(
            db,
            up.id,
        )

        moisture = _get_moisture_percent(
            last_sensor
        )

        rain_mm = _get_rain_mm(
            last_sensor
        )

        # ----------------------------------------------------
        # ÚLTIMA IRRIGAÇÃO REALIZADA
        # ----------------------------------------------------

        last_irrigation_event = (
            _last_irrigation_event(
                db,
                up.id,
            )
        )

        last_irrigation_at = None

        if last_irrigation_event:

            last_irrigation_at = (
                last_irrigation_event.created_at
            )

        # ====================================================
        # SEM REGRA
        # ====================================================

        if rule is None:

            reason_code = REASON_NO_RULE

            note = (
                "Sem regra cadastrada "
                "para esta planta."
            )

            log_event(
                db=db,
                user_id=up.user_id,
                user_plant_id=up.id,
                stage=up.stage,
                moisture_percent=moisture,
                threshold_percent=None,
                should_irrigate=False,
                duration_minutes=None,
                rule_source="engine",
                note=note,
                status=STATUS_SKIPPED,
                reason=reason_code,
            )

            plants_blocked += 1

            blocked_breakdown[
                reason_code
            ] += 1

            details.append(
                {
                    "user_plant_id": up.id,
                    "rule_id": None,
                    "status": STATUS_SKIPPED,
                    "reason": reason_code,
                    "note": note,
                    "moisture_percent": moisture,
                    "rain_mm": rain_mm,
                    "threshold_percent": None,
                    "last_irrigation_at": (
                        last_irrigation_at.isoformat()
                        if last_irrigation_at
                        else None
                    ),
                }
            )

            continue

        # ====================================================
        # DECIDE
        # ====================================================

        should_irrigate, reason_code, note = (
            decide_for_rule(
                now=now,
                rule=rule,
                moisture_percent=moisture,
                rain_mm=rain_mm,
                last_irrigation_at=(
                    last_irrigation_at
                ),
            )
        )

        # ====================================================
        # DEFINE STATUS
        # ====================================================

        if should_irrigate:

            status = STATUS_IRRIGATED

            # Quando irrigou, não precisamos
            # guardar um motivo de bloqueio.
            reason_to_save = None

        else:

            status = STATUS_SKIPPED

            reason_to_save = reason_code

        # ====================================================
        # REGISTRA EVENTO
        # ====================================================

        log_event(
            db=db,
            user_id=up.user_id,
            user_plant_id=up.id,
            stage=up.stage,
            moisture_percent=moisture,
            threshold_percent=(
                rule.threshold_percent
            ),
            should_irrigate=should_irrigate,
            duration_minutes=(
                rule.duration_minutes
                if should_irrigate
                else None
            ),
            rule_source="engine",
            note=note,
            status=status,
            reason=reason_to_save,
        )

        # ====================================================
        # CONTADORES
        # ====================================================

        if should_irrigate:

            plants_irrigated += 1

        else:

            plants_blocked += 1

            blocked_breakdown[
                reason_code
            ] += 1

        # ====================================================
        # DETALHES
        # ====================================================

        details.append(
            {
                "user_plant_id": up.id,
                "rule_id": rule.id,
                "status": status,
                "reason": reason_to_save,
                "note": note,
                "moisture_percent": moisture,
                "rain_mm": rain_mm,
                "threshold_percent": (
                    rule.threshold_percent
                ),
                "last_irrigation_at": (
                    last_irrigation_at.isoformat()
                    if last_irrigation_at
                    else None
                ),
            }
        )

    # ========================================================
    # RETORNO FINAL
    # ========================================================

    return {
        "plants_evaluated": plants_evaluated,
        "plants_irrigated": plants_irrigated,
        "plants_blocked": plants_blocked,
        "blocked_breakdown": dict(
            blocked_breakdown
        ),
        "details": details,
        "ran_at": now.isoformat(),
    }