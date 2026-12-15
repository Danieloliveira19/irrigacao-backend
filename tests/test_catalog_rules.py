"""
Testes do catálogo de culturas e das regras de irrigação por fase.
"""

import json
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from app.database.base import Base
from app.database.schema_sync import add_missing_columns
from app.services import agronomy
from tests.conftest import register
from tests.test_api import seed

DATA = Path(__file__).resolve().parents[1] / "app" / "data"

EXPECTED_CROPS = {
    "Alface", "Tomate", "Morango", "Pimentão", "Couve-manteiga", "Rúcula",
    "Cenoura", "Repolho", "Brócolis", "Pepino", "Abobrinha", "Cebolinha",
    "Feijão-vagem",
}


def test_data_files_are_consistent():
    plants = json.loads((DATA / "plant_catalog.json").read_text(encoding="utf-8"))
    stages = json.loads((DATA / "stage_templates.json").read_text(encoding="utf-8"))

    assert {p["name"] for p in plants} == EXPECTED_CROPS
    for plant in plants:
        own = [s for s in stages if s["plant"] == plant["name"]]
        assert len(own) >= 3, plant["name"]
        assert [s["stage_order"] for s in own] == list(range(1, len(own) + 1))
        assert plant["sources"], plant["name"]
        assert plant["default_irrigation_system"] in agronomy.irrigation_systems()

    for s in stages:
        assert 50 <= s["threshold_ad_percent"] < s["target_ad_percent"] <= 100
        assert 0 < s["kc"] <= 1.2
        assert s["root_depth_cm"] > 0 and s["min_interval_minutes"] > 0
        # Limiar no sensor sempre abaixo do alvo, em qualquer solo
        for soil in agronomy.soil_types():
            for system in agronomy.irrigation_systems():
                r = agronomy.compute_stage_rule(
                    threshold_ad_percent=s["threshold_ad_percent"],
                    target_ad_percent=s["target_ad_percent"],
                    root_depth_cm=s["root_depth_cm"],
                    min_interval_minutes=s["min_interval_minutes"],
                    non_drip_ad_offset=-15,
                    soil_type=soil,
                    irrigation_system=system,
                )
                assert r["threshold_percent"] < r["target_percent"]
                assert r["volume_liters_per_m2"] > 0 and r["duration_minutes"] >= 1


def test_ad_conversion():
    medio = agronomy.get_soil("MEDIO")
    assert agronomy.ad_to_sensor_percent(0, medio) == 14.0
    assert agronomy.ad_to_sensor_percent(100, medio) == 30.0
    assert agronomy.ad_to_sensor_percent(80, medio) == 26.8


def test_catalog_has_all_crops_and_sync_is_idempotent(client):
    uid, headers = register(client)
    ids = seed(client, headers)
    assert set(ids) == EXPECTED_CROPS

    again = client.post("/plants/catalog/seed-stages", headers=headers).json()
    assert again["seeded"] == 0 and again["removed"] == 0

    morango = client.get(f"/plants/stages/catalog/{ids['Morango']}").json()
    assert [s["stage"] for s in morango] == [
        "TRANSPLANT", "VEGETATIVE", "FLOWERING", "FRUITING", "HARVEST"
    ]
    fruiting = morango[3]
    assert fruiting["threshold_percent"] == 26.8
    assert fruiting["target_percent"] == 30.0
    assert fruiting["kc"] == 0.85 and fruiting["sensitivity"] == "Muito alta"


def test_stage_rules_change_with_soil_and_system(client):
    uid, headers = register(client)
    ids = seed(client, headers)
    url = f"/plants/stages/catalog/{ids['Tomate']}"

    medio = {s["stage"]: s for s in client.get(url).json()}
    argiloso = {
        s["stage"]: s
        for s in client.get(url, params={"soil_type": "ARGILOSO"}).json()
    }
    aspersao = {
        s["stage"]: s
        for s in client.get(url, params={"irrigation_system": "SPRINKLER"}).json()
    }

    assert medio["FRUITING"]["threshold_percent"] == 26.8
    assert argiloso["FRUITING"]["threshold_percent"] == 33.2
    # Tomate na aspersão: Embrapa indica irrigar com menos AD (80 -> 65%)
    assert aspersao["FRUITING"]["threshold_ad_percent"] == 65

    assert client.get(url, params={"soil_type": "PEDRA"}).status_code == 400

    options = client.get("/plants/catalog/options").json()
    assert {s["code"] for s in options["soil_types"]} == {"ARENOSO", "MEDIO", "ARGILOSO"}
    assert options["default_irrigation_system"] == "DRIP"


def test_user_plant_uses_soil_system_and_area(client):
    uid, headers = register(client)
    ids = seed(client, headers)

    r = client.post(
        f"/users/{uid}/plants/from-catalog",
        json={
            "catalog_id": ids["Morango"],
            "stage": "FLOWERING",
            "soil_type": "ARGILOSO",
            "irrigation_system": "MICRO_SPRINKLER",
            "area_m2": 10,
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    up_id = r.json()["id"]

    rule = client.get(f"/rules/user-plant/{up_id}", headers=headers).json()[0]
    assert rule["soil_type"] == "ARGILOSO"
    assert rule["irrigation_system"] == "MICRO_SPRINKLER"
    assert rule["threshold_percent"] == 33.2 and rule["moisture_stop_percent"] == 36.0
    assert rule["volume_liters"] > 10

    # Mudar a fase mantém solo e sistema
    client.put(f"/users/{uid}/plants/{up_id}/stage", json={"stage": "HARVEST"}, headers=headers)
    rule = client.get(f"/rules/user-plant/{up_id}", headers=headers).json()[0]
    assert rule["stage"] == "HARVEST" and rule["soil_type"] == "ARGILOSO"
    assert rule["min_interval_minutes"] == 1440

    plants = client.get(f"/users/{uid}/plants/", headers=headers).json()
    assert plants[0]["target_percent"] == 36.0 and plants[0]["sensitivity"] == "Alta"

    bad = client.post(
        f"/users/{uid}/plants/from-catalog",
        json={"catalog_id": ids["Alface"], "stage": "VEGETATIVE", "irrigation_system": "XYZ"},
        headers=headers,
    )
    assert bad.status_code == 400
    assert len(client.get(f"/users/{uid}/plants/", headers=headers).json()) == 1


def test_schema_sync_adds_new_columns(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE irrigation_rules (id INTEGER PRIMARY KEY, "
            "user_plant_id INTEGER NOT NULL, threshold_percent FLOAT NOT NULL)"
        ))
    added = add_missing_columns(engine, Base.metadata)
    assert "irrigation_rules.volume_liters" in added
    cols = {c["name"] for c in inspect(engine).get_columns("irrigation_rules")}
    assert {"soil_type", "irrigation_system", "volume_liters"} <= cols
    engine.dispose()
