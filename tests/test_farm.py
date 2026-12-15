"""
Testes da etapa 2: propriedades, setores, sensores, consumo de água,
previsão do tempo e migrações.
"""

from datetime import date, timedelta

import pytest

from tests.conftest import register
from tests.test_api import seed


def make_farm(client, headers, uid, flow=None, soil="MEDIO", system="DRIP"):
    prop = client.post(
        "/properties",
        json={"name": "Sítio Boa Água", "city": "Mogi Mirim", "state": "SP",
              "latitude": -22.43, "longitude": -46.96},
        headers=headers,
    )
    assert prop.status_code == 201, prop.text
    pid = prop.json()["id"]
    zone = client.post(
        f"/properties/{pid}/zones",
        json={"name": "Canteiro A", "soil_type": soil, "irrigation_system": system,
              "flow_rate_lpm": flow, "area_m2": 20},
        headers=headers,
    )
    assert zone.status_code == 201, zone.text
    return pid, zone.json()["id"]


def add_plant(client, headers, uid, catalog_id, zone_id, stage="VEGETATIVE"):
    r = client.post(
        f"/users/{uid}/plants/from-catalog",
        json={"catalog_id": catalog_id, "stage": stage, "zone_id": zone_id,
              "area_m2": 10},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    return r.json()["id"]


def soil_sensor(client, headers, pid, up_id):
    r = client.post(
        f"/properties/{pid}/sensors",
        json={"name": "Umidade 1", "sensor_type": "SOIL_MOISTURE", "user_plant_id": up_id},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def rule_of(client, headers, up_id):
    return client.get(f"/rules/user-plant/{up_id}", headers=headers).json()[0]


@pytest.fixture()
def no_internet(monkeypatch):
    """Garante que nenhum teste chama a Open-Meteo de verdade."""
    from app.services import weather_service

    def fake(*_args, **_kwargs):
        raise weather_service.WeatherError("sem internet nos testes")

    monkeypatch.setattr(weather_service, "fetch_open_meteo", fake)


def fake_forecast(monkeypatch, rain_mm, prob):
    from app.services import weather_service

    def fake(lat, lon, tz):
        start = date.today() - timedelta(days=1)  # cobre qualquer fuso
        return [
            {"forecast_date": start + timedelta(days=i), "precipitation_mm": rain_mm,
             "precipitation_probability": prob, "et0_mm": 4.2,
             "temp_max_c": 30, "temp_min_c": 18}
            for i in range(8)
        ]

    monkeypatch.setattr(weather_service, "fetch_open_meteo", fake)


def test_property_crud_and_isolation(client):
    uid, headers = register(client)
    _, other = register(client, email="bia@teste.com", name="Bia")
    pid, zid = make_farm(client, headers, uid)

    assert [p["id"] for p in client.get("/properties", headers=headers).json()] == [pid]
    assert client.get("/properties", headers=other).json() == []
    assert client.get(f"/properties/{pid}", headers=other).status_code == 404
    assert client.get(f"/zones/{zid}", headers=other).status_code == 404
    assert client.post(
        f"/properties/{pid}/zones", json={"name": "X"}, headers=other
    ).status_code == 404

    r = client.patch(f"/properties/{pid}", json={"area_ha": 2.5}, headers=headers)
    assert r.json()["area_ha"] == 2.5

    # Não exclui propriedade com setor
    assert client.delete(f"/properties/{pid}", headers=headers).status_code == 409
    assert client.delete(f"/zones/{zid}", headers=headers).status_code == 204
    assert client.delete(f"/properties/{pid}", headers=headers).status_code == 204


def test_zone_validation_and_rule_follows_zone(client):
    uid, headers = register(client)
    ids = seed(client, headers)
    pid = client.post("/properties", json={"name": "Sítio"}, headers=headers).json()["id"]

    bad = client.post(f"/properties/{pid}/zones",
                      json={"name": "Z", "soil_type": "PEDRA"}, headers=headers)
    assert bad.status_code == 400

    zid = client.post(f"/properties/{pid}/zones",
                      json={"name": "Z", "soil_type": "arenoso"}, headers=headers).json()["id"]
    up_id = add_plant(client, headers, uid, ids["Alface"], zid)

    rule = rule_of(client, headers, up_id)
    assert rule["soil_type"] == "ARENOSO"
    sandy_threshold = rule["threshold_percent"]

    # Trocar o solo do setor recalcula a regra
    client.patch(f"/zones/{zid}", json={"soil_type": "ARGILOSO"}, headers=headers)
    rule = rule_of(client, headers, up_id)
    assert rule["soil_type"] == "ARGILOSO"
    assert rule["threshold_percent"] > sandy_threshold

    zone = client.get(f"/zones/{zid}", headers=headers).json()
    assert zone["plants_count"] == 1
    assert client.delete(f"/zones/{zid}", headers=headers).status_code == 409

    # Tirar do setor
    r = client.put(f"/users/{uid}/plants/{up_id}/zone", json={"zone_id": None}, headers=headers)
    assert r.status_code == 200 and r.json()["zone_id"] is None


def test_devices_and_sensors(client):
    uid, headers = register(client)
    ids = seed(client, headers)
    pid, zid = make_farm(client, headers, uid)
    up_id = add_plant(client, headers, uid, ids["Alface"], zid)

    dev = client.post(f"/properties/{pid}/devices",
                      json={"name": "ESP32 canteiro", "device_type": "SENSOR_NODE",
                            "zone_id": zid, "serial": "AA:BB:CC"}, headers=headers)
    assert dev.status_code == 201, dev.text
    dup = client.post(f"/properties/{pid}/devices",
                      json={"name": "Outro", "device_type": "PUMP", "serial": "AA:BB:CC"},
                      headers=headers)
    assert dup.status_code == 409

    no_plant = client.post(f"/properties/{pid}/sensors",
                           json={"name": "U", "sensor_type": "SOIL_MOISTURE"}, headers=headers)
    assert no_plant.status_code == 400

    sid = client.post(
        f"/properties/{pid}/sensors",
        json={"name": "U1", "sensor_type": "SOIL_MOISTURE", "user_plant_id": up_id,
              "device_id": dev.json()["id"]},
        headers=headers,
    ).json()["id"]

    missing = client.post(f"/sensors/{sid}/readings", json={"rain_mm": 3}, headers=headers)
    assert missing.status_code == 422

    r = client.post(f"/sensors/{sid}/readings", json={"moisture_percent": 80}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["decision"]["status"] == "SKIPPED"

    sensors = client.get(f"/properties/{pid}/sensors", headers=headers).json()
    assert sensors[0]["last_value"] == 80 and sensors[0]["zone_id"] == zid
    devices = client.get(f"/properties/{pid}/devices", headers=headers).json()
    assert devices[0]["status"] == "ONLINE" and devices[0]["last_seen_at"]

    readings = client.get(f"/sensors/{sid}/readings", headers=headers).json()
    assert len(readings) == 1 and readings[0]["humidity"] == 80


def test_water_volume_from_zone_flow_and_report(client, no_internet):
    uid, headers = register(client)
    ids = seed(client, headers)
    pid, zid = make_farm(client, headers, uid, flow=4.0)
    up_id = add_plant(client, headers, uid, ids["Alface"], zid)
    sid = soil_sensor(client, headers, pid, up_id)
    rule = rule_of(client, headers, up_id)

    r = client.post(f"/sensors/{sid}/readings", json={"moisture_percent": 5}, headers=headers)
    decision = r.json()["decision"]
    assert decision["status"] == "IRRIGATED"
    assert decision["volume_source"] == "FLOW_RATE"
    # tempo = volume da regra / vazão; volume gasto = vazão x tempo
    assert decision["duration_minutes"] * 4.0 == decision["volume_liters"]
    assert decision["volume_liters"] >= rule["volume_liters"]

    events = client.get(f"/events/plant/{up_id}", headers=headers).json()
    assert events[0]["volume_liters"] == decision["volume_liters"]
    assert events[0]["zone_id"] == zid

    report = client.get("/reports/water", headers=headers).json()
    assert report["total_liters"] == decision["volume_liters"]
    assert report["irrigations"] == 1
    assert len(report["items"]) == 30  # um item por dia

    by_zone = client.get("/reports/water?group_by=zone", headers=headers).json()
    assert by_zone["items"][0]["label"] == "Canteiro A"

    by_plant = client.get("/reports/water?group_by=plant", headers=headers).json()
    assert by_plant["items"][0]["liters"] == decision["volume_liters"]

    _, other = register(client, email="bia@teste.com", name="Bia")
    assert client.get("/reports/water", headers=other).json()["total_liters"] == 0
    assert client.get(f"/reports/water?property_id={pid}", headers=other).status_code == 404


def test_volume_without_flow_uses_rule_estimate(client, no_internet):
    uid, headers = register(client)
    ids = seed(client, headers)
    pid, zid = make_farm(client, headers, uid, flow=None)
    up_id = add_plant(client, headers, uid, ids["Alface"], zid)
    sid = soil_sensor(client, headers, pid, up_id)
    rule = rule_of(client, headers, up_id)

    decision = client.post(f"/sensors/{sid}/readings", json={"moisture_percent": 5},
                           headers=headers).json()["decision"]
    assert decision["volume_source"] == "RULE_ESTIMATE"
    assert decision["volume_liters"] == rule["volume_liters"]


def test_rain_sensor_blocks_irrigation(client, no_internet):
    uid, headers = register(client)
    ids = seed(client, headers)
    pid, zid = make_farm(client, headers, uid)
    up_id = add_plant(client, headers, uid, ids["Alface"], zid)
    soil = soil_sensor(client, headers, pid, up_id)
    rain = client.post(f"/properties/{pid}/sensors",
                       json={"name": "Pluviômetro", "sensor_type": "RAIN"},
                       headers=headers).json()["id"]

    client.post(f"/sensors/{rain}/readings", json={"rain_mm": 6}, headers=headers)
    threshold = rule_of(client, headers, up_id)["threshold_percent"]
    d = client.post(f"/sensors/{soil}/readings",
                    json={"moisture_percent": threshold - 1}, headers=headers).json()["decision"]
    assert d["reason"] == "RAIN" and d["rain_mm"] == 6


def test_weather_forecast_and_engine(client, monkeypatch):
    uid, headers = register(client)
    ids = seed(client, headers)
    pid, zid = make_farm(client, headers, uid)
    up_id = add_plant(client, headers, uid, ids["Alface"], zid)
    soil = soil_sensor(client, headers, pid, up_id)
    threshold = rule_of(client, headers, up_id)["threshold_percent"]

    fake_forecast(monkeypatch, rain_mm=12.0, prob=90)
    w = client.get(f"/properties/{pid}/weather", headers=headers)
    assert w.status_code == 200, w.text
    assert len(w.json()["days"]) >= 7 and w.json()["stale"] is False

    # Um pouco abaixo do limiar + chuva forte prevista: espera a chuva
    d = client.post(f"/sensors/{soil}/readings",
                    json={"moisture_percent": threshold - 2}, headers=headers).json()["decision"]
    assert d["reason"] == "RAIN_FORECAST" and d["forecast_rain_mm"] == 12.0

    # Muito abaixo do limiar: situação crítica, irriga mesmo com previsão
    d = client.post(f"/sensors/{soil}/readings",
                    json={"moisture_percent": threshold - 15}, headers=headers).json()["decision"]
    assert d["status"] == "IRRIGATED"


def test_low_rain_probability_does_not_block(client, monkeypatch):
    uid, headers = register(client)
    ids = seed(client, headers)
    pid, zid = make_farm(client, headers, uid)
    up_id = add_plant(client, headers, uid, ids["Alface"], zid)
    soil = soil_sensor(client, headers, pid, up_id)
    threshold = rule_of(client, headers, up_id)["threshold_percent"]

    fake_forecast(monkeypatch, rain_mm=12.0, prob=30)
    r = client.post("/engine/run", headers=headers)  # atualiza a previsão
    assert r.status_code == 200
    d = client.post(f"/sensors/{soil}/readings",
                    json={"moisture_percent": threshold - 2}, headers=headers).json()["decision"]
    assert d["status"] == "IRRIGATED"


def test_weather_failure_keeps_working(client, no_internet):
    uid, headers = register(client)
    pid, _ = make_farm(client, headers, uid)
    w = client.get(f"/properties/{pid}/weather", headers=headers).json()
    assert w["days"] == [] and w["stale"] is True and "sem internet" in w["error"]
    assert client.post("/engine/run", headers=headers).status_code == 200


def test_disabled_zone_skips(client, no_internet):
    uid, headers = register(client)
    ids = seed(client, headers)
    pid, zid = make_farm(client, headers, uid)
    up_id = add_plant(client, headers, uid, ids["Alface"], zid)
    soil = soil_sensor(client, headers, pid, up_id)
    client.patch(f"/zones/{zid}", json={"enabled": False}, headers=headers)
    d = client.post(f"/sensors/{soil}/readings", json={"moisture_percent": 5},
                    headers=headers).json()["decision"]
    assert d["reason"] == "ZONE_DISABLED"


def test_migrations_match_models(tmp_path):
    from alembic import command
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from sqlalchemy import create_engine

    from app.database.base import Base
    from app.database.init_db import alembic_config, init_db

    engine = create_engine(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    assert init_db(engine) == "upgraded"
    with engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
    # rodar de novo não faz nada
    assert init_db(engine) == "upgraded"
    engine.dispose()


def test_legacy_database_is_upgraded_without_losing_data(tmp_path):
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from sqlalchemy import create_engine, text

    from app.database.base import Base
    from app.database.init_db import init_db

    engine = create_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE users (id INTEGER NOT NULL PRIMARY KEY, name VARCHAR NOT NULL, "
            "email VARCHAR NOT NULL, password_hash VARCHAR NOT NULL, created_at DATETIME)"
        ))
        conn.execute(text(
            "CREATE TABLE sensor_readings (id INTEGER NOT NULL PRIMARY KEY, "
            "user_plant_id INTEGER NOT NULL, humidity FLOAT NOT NULL, "
            "created_at DATETIME NOT NULL)"
        ))
        conn.execute(text(
            "INSERT INTO users (name, email, password_hash) VALUES ('Ana','a@a.com','x')"
        ))
        conn.execute(text(
            "INSERT INTO sensor_readings (user_plant_id, humidity, created_at) "
            "VALUES (1, 40, '2026-01-01')"
        ))

    assert init_db(engine) == "legacy-stamped"
    with engine.connect() as conn:
        assert conn.execute(text("select count(*) from users")).scalar() == 1
        assert conn.execute(text("select humidity from sensor_readings")).scalar() == 40
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
    engine.dispose()


def test_dashboard_shows_water(client, no_internet):
    uid, headers = register(client)
    ids = seed(client, headers)
    pid, zid = make_farm(client, headers, uid, flow=3.0)
    up_id = add_plant(client, headers, uid, ids["Alface"], zid)
    sid = soil_sensor(client, headers, pid, up_id)
    d = client.post(f"/sensors/{sid}/readings", json={"moisture_percent": 5},
                    headers=headers).json()["decision"]
    dash = client.get("/dashboard/me", headers=headers).json()
    assert dash["water_liters_today"] == d["volume_liters"]
    assert dash["water_liters_7d"] == d["volume_liters"]
