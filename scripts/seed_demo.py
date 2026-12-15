"""
Cria dados de demonstração usando a própria API (sem servidor rodando).

Uso (na pasta IrrigacaoBackend):
    python -m scripts.seed_demo

O que faz:
1. Cria (ou faz login) o usuário demo
2. Popula o catálogo e as fases das plantas
3. Adiciona uma alface ao usuário
4. Cria a propriedade "Sítio Demo" (Mogi Mirim) com um setor
5. Cadastra um sensor de umidade e envia uma leitura
"""

from __future__ import annotations

import sys
from typing import Any

from fastapi.testclient import TestClient

from app.main import app

DEMO_EMAIL = "demo@irriva.com.br"
DEMO_NAME = "Usuário Demo"
DEMO_PASSWORD = "123456"
DEMO_PLANT_NICKNAME = "Canteiro demo"
DEMO_STAGE = "VEGETATIVE"


def req(client: TestClient, method: str, url: str, headers=None, payload=None) -> Any:
    r = client.request(method, url, json=payload, headers=headers)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"{method} {url} -> {r.status_code}: {r.text}")
    return r.json() if r.content else None


def login_or_register(client: TestClient) -> dict:
    r = client.post("/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
    if r.status_code != 200:
        r = client.post(
            "/auth/register",
            json={"name": DEMO_NAME, "email": DEMO_EMAIL, "password": DEMO_PASSWORD},
        )
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def main() -> None:
    with TestClient(app) as client:
        print("1) Usuário demo...")
        headers = login_or_register(client)
        user_id = req(client, "GET", "/auth/me", headers)["id"]

        print("2) Catálogo e fases...")
        req(client, "POST", "/plants/catalog/seed", headers)
        req(client, "POST", "/plants/catalog/seed-stages", headers)
        catalog = req(client, "GET", "/plants/catalog/")
        alface = next(p for p in catalog if p["name"] == "Alface")

        print("3) Propriedade e setor...")
        props = req(client, "GET", "/properties", headers)
        prop = next((p for p in props if p["name"] == "Sítio Demo"), None) or req(
            client,
            "POST",
            "/properties",
            headers,
            {
                "name": "Sítio Demo",
                "city": "Mogi Mirim",
                "state": "SP",
                "latitude": -22.4319,
                "longitude": -46.9578,
            },
        )
        zones = req(client, "GET", f"/properties/{prop['id']}/zones", headers)
        zone = zones[0] if zones else req(
            client,
            "POST",
            f"/properties/{prop['id']}/zones",
            headers,
            {
                "name": "Canteiro 1",
                "soil_type": "MEDIO",
                "irrigation_system": "DRIP",
                "flow_rate_lpm": 6.0,
                "area_m2": 20,
            },
        )

        print("4) Adicionando planta no setor...")
        up = req(
            client,
            "POST",
            f"/users/{user_id}/plants/from-catalog",
            headers,
            {
                "catalog_id": alface["id"],
                "stage": DEMO_STAGE,
                "nickname": DEMO_PLANT_NICKNAME,
                "zone_id": zone["id"],
                "area_m2": 10,
            },
        )

        print("5) Sensor de umidade e leitura (24%)...")
        sensor = req(
            client,
            "POST",
            f"/properties/{prop['id']}/sensors",
            headers,
            {"name": f"Umidade {up['id']}", "sensor_type": "SOIL_MOISTURE",
             "user_plant_id": up["id"]},
        )
        decision = req(
            client,
            "POST",
            f"/sensors/{sensor['id']}/readings",
            headers,
            {"moisture_percent": 24.0},
        )["decision"]

        print("\n===== RESULTADO =====")
        print(f"Usuário: {DEMO_EMAIL} / senha {DEMO_PASSWORD} (id {user_id})")
        print(f"Propriedade: {prop['name']} / setor {zone['name']}")
        print(f"Planta: {up['id']} -> {decision['status']} ({decision['note']})")
        if decision.get("volume_liters"):
            print(f"Água: {decision['volume_liters']} L em {decision['duration_minutes']} min")
        print("\nSeed finalizado.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print("\nERRO NO SEED:", e)
        sys.exit(1)
