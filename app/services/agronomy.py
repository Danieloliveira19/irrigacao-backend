"""
Cálculos agronômicos das regras de irrigação.

O catálogo guarda, para cada fase, o momento de irrigar em % de Água
Disponível (AD): 0% = ponto de murcha (PMP) e 100% = capacidade de campo (CC).
Aqui convertemos para o % que o sensor de umidade mostra (umidade volumétrica),
de acordo com o tipo de solo e o sistema de irrigação:

    sensor% = PMP + AD/100 x (CC - PMP)

Fontes: FAO-56 (Kc, raiz, fator p), Embrapa Hortaliças (AD e tensões para
irrigar). Os dados ficam em app/data/*.json.
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

DEFAULT_SOIL_TYPE = "MEDIO"
DEFAULT_IRRIGATION_SYSTEM = "DRIP"

# Nunca deixar a AD de irrigação abaixo disso, mesmo com o ajuste por sistema.
MIN_THRESHOLD_AD = 50.0


def _load(name: str) -> list[dict]:
    with open(DATA_DIR / name, "r", encoding="utf-8") as file:
        return json.load(file)


@lru_cache
def soil_types() -> dict[str, dict]:
    return {item["code"]: item for item in _load("soil_types.json")}


@lru_cache
def irrigation_systems() -> dict[str, dict]:
    return {item["code"]: item for item in _load("irrigation_systems.json")}


def get_soil(code: str | None) -> dict:
    code = (code or DEFAULT_SOIL_TYPE).upper()
    if code not in soil_types():
        raise ValueError(
            f"Tipo de solo inválido: {code}. Use: {', '.join(soil_types())}"
        )
    return soil_types()[code]


def get_system(code: str | None) -> dict:
    code = (code or DEFAULT_IRRIGATION_SYSTEM).upper()
    if code not in irrigation_systems():
        raise ValueError(
            "Sistema de irrigação inválido: "
            f"{code}. Use: {', '.join(irrigation_systems())}"
        )
    return irrigation_systems()[code]


def ad_to_sensor_percent(ad_percent: float, soil: dict) -> float:
    cc = soil["field_capacity_percent"]
    pmp = soil["wilting_point_percent"]
    return round(pmp + ad_percent / 100.0 * (cc - pmp), 1)


def threshold_ad_for_system(
    threshold_ad: float,
    system: dict,
    non_drip_ad_offset: float | None,
) -> float:
    """
    Embrapa (CT 146) indica, para várias hortaliças, irrigar com menos água
    disponível na aspersão/sulco do que no gotejamento. O ajuste por cultura
    (non_drip_ad_offset, negativo) só vale para sistemas não localizados.
    """
    if system.get("localized") or not non_drip_ad_offset:
        return float(threshold_ad)
    return max(MIN_THRESHOLD_AD, float(threshold_ad) + float(non_drip_ad_offset))


def compute_stage_rule(
    *,
    threshold_ad_percent: float,
    target_ad_percent: float | None,
    root_depth_cm: float | None,
    min_interval_minutes: int,
    non_drip_ad_offset: float | None = None,
    soil_type: str | None = None,
    irrigation_system: str | None = None,
    area_m2: float | None = None,
) -> dict:
    """
    Calcula a regra de uma fase para um solo e um sistema de irrigação.

    - threshold_percent: irrigar quando o sensor ficar abaixo deste valor
    - target_percent: alvo da irrigação (capacidade de campo); acima disso não irriga
    - volume_liters_per_m2: lâmina bruta para voltar da AD de irrigação até o alvo
    - duration_minutes: estimativa com a intensidade padrão do sistema
      (será substituída pela vazão real do setor quando ela existir)
    """
    soil = get_soil(soil_type)
    system = get_system(irrigation_system)

    target_ad = float(target_ad_percent or 100.0)
    threshold_ad = threshold_ad_for_system(
        threshold_ad_percent, system, non_drip_ad_offset
    )

    available_fraction = (
        soil["field_capacity_percent"] - soil["wilting_point_percent"]
    ) / 100.0
    root_mm = float(root_depth_cm or 20) * 10.0

    net_mm = (target_ad - threshold_ad) / 100.0 * available_fraction * root_mm
    gross_mm = net_mm * system["wetted_fraction"] / system["efficiency"]

    liters_per_m2 = round(gross_mm, 2)
    duration = max(1, math.ceil(gross_mm / system["application_rate_mm_h"] * 60))

    area = float(area_m2) if area_m2 else 1.0

    return {
        "soil_type": soil["code"],
        "irrigation_system": system["code"],
        "threshold_ad_percent": threshold_ad,
        "threshold_percent": ad_to_sensor_percent(threshold_ad, soil),
        "target_percent": ad_to_sensor_percent(target_ad, soil),
        "volume_liters_per_m2": liters_per_m2,
        "volume_liters": round(liters_per_m2 * area, 2),
        "duration_minutes": duration,
        "min_interval_minutes": int(min_interval_minutes),
    }


def compute_for_template(
    template,
    catalog=None,
    soil_type: str | None = None,
    irrigation_system: str | None = None,
    area_m2: float | None = None,
) -> dict:
    """Atalho para um PlantStageTemplate (e a planta do catálogo)."""
    return compute_stage_rule(
        threshold_ad_percent=template.threshold_ad_percent,
        target_ad_percent=template.target_ad_percent,
        root_depth_cm=template.root_depth_cm,
        min_interval_minutes=template.min_interval_minutes,
        non_drip_ad_offset=getattr(catalog, "non_drip_ad_offset", None),
        soil_type=soil_type,
        irrigation_system=irrigation_system
        or getattr(catalog, "default_irrigation_system", None),
        area_m2=area_m2,
    )
