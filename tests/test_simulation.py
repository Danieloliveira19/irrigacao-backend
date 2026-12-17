"""
Fazenda virtual: publicar numa propriedade existente e simular dentro do Irriva.
Os dados simulados ficam marcados e podem ser apagados; hardware real bloqueia.
"""

import pytest

from tests.conftest import register
from tests.test_api import seed
from tests.test_designer import new_project, payload


@pytest.fixture(autouse=True)
def _no_weather(monkeypatch):
    """Sem internet nos testes: a simulação usa o clima padrão."""
    from app.services import weather_service

    def fail(*_a, **_k):
        raise weather_service.WeatherError("offline")

    monkeypatch.setattr(weather_service, "fetch_open_meteo", fail)


def _publish_into_existing(client, headers):
    prop = client.post("/properties", json={"name": "Teste área Sylvamo", "city": "Mogi Guaçu", "state": "SP"},
                       headers=headers).json()
    p = new_project(client, headers)
    body = payload(1, target_property_id=prop["id"])
    prev = client.post(f"/designer/projects/{p['id']}/publish/preview", json=body, headers=headers).json()
    assert prev["can_publish"], prev
    item = next(i for i in prev["items"] if i["target_type"] == "PROPERTY")
    assert item["operation"] == "UPDATE" and item["target_id"] == prop["id"]
    r = client.post(f"/designer/projects/{p['id']}/publish", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return prop, p


def test_publish_into_existing_property(client):
    _, headers = register(client)
    seed(client, headers)
    prop, p = _publish_into_existing(client, headers)

    after = client.get(f"/properties/{prop['id']}", headers=headers).json()
    assert after["name"] == "Teste área Sylvamo" and after["city"] == "Mogi Guaçu"
    assert after["latitude"] == -22.43  # vazio antes: completado pelo projeto
    assert len(client.get("/properties", headers=headers).json()) == 1
    assert {z["name"] for z in client.get(f"/properties/{prop['id']}/zones", headers=headers).json()} == {"Setor 1", "Setor 2"}
    assert len(client.get(f"/properties/{prop['id']}/sensors", headers=headers).json()) == 2
    assert len(client.get(f"/properties/{prop['id']}/devices", headers=headers).json()) == 2

    # Trocar de destino: avisa e cria tudo na outra propriedade, sem mexer na primeira
    other = client.post("/properties", json={"name": "Outra"}, headers=headers).json()
    body = payload(1, target_property_id=other["id"])
    prev = client.post(f"/designer/projects/{p['id']}/publish/preview", json=body, headers=headers).json()
    assert any("estava publicado" in i["message"] for i in prev["issues"])
    assert client.post(f"/designer/projects/{p['id']}/publish", json=body, headers=headers).status_code == 200
    assert len(client.get(f"/properties/{other['id']}/zones", headers=headers).json()) == 2
    assert len(client.get(f"/properties/{prop['id']}/zones", headers=headers).json()) == 2


def test_virtual_farm_generates_data_through_the_real_path(client):
    _, headers = register(client)
    seed(client, headers)
    prop, p = _publish_into_existing(client, headers)
    pid = prop["id"]

    st = client.get(f"/properties/{pid}/simulation", headers=headers).json()
    assert st["status"] == "NONE" and st["can_start"]
    assert any("Setor 2" in x for x in st["problems"])  # setor sem cultura fica de fora

    assert client.post(f"/properties/{pid}/simulation/start", json={"backfill_days": 3},
                       headers=headers).status_code == 400  # sem confirmação
    r = client.post(f"/properties/{pid}/simulation/start", json={"backfill_days": 3, "confirm": True}, headers=headers)
    assert r.status_code == 200, r.text
    st = r.json()
    assert st["status"] == "RUNNING"
    assert st["readings"] >= 3 * 24 * 2  # umidade + chuva, de hora em hora
    assert st["irrigations"] >= 1 and st["water_liters"] > 0
    assert client.get("/properties", headers=headers).json()[0]["simulation_status"] == "RUNNING"

    sensors = client.get(f"/properties/{pid}/sensors", headers=headers).json()
    assert all(s["simulated"] and s["enabled"] and s["last_reading_at"] for s in sensors)
    devices = client.get(f"/properties/{pid}/devices", headers=headers).json()
    assert all(d["simulated"] and d["status"] == "ONLINE" for d in devices)
    soil = next(s for s in sensors if s["sensor_type"] == "SOIL_MOISTURE")
    readings = client.get(f"/sensors/{soil['id']}/readings", headers=headers).json()
    assert readings and all(x["simulated"] for x in readings)

    events = client.get("/events/me", headers=headers).json()
    irrigated = [e for e in events if e["status"] == "IRRIGATED"]
    assert irrigated and all(e["simulated"] for e in events)
    water = client.get(f"/reports/water?property_id={pid}", headers=headers).json()
    assert water["total_liters"] > 0 and water["simulated_liters"] == water["total_liters"]

    assert client.post(f"/properties/{pid}/simulation/start", json={"confirm": True},
                       headers=headers).status_code == 409  # já rodando
    st = client.post(f"/properties/{pid}/simulation/stop", headers=headers).json()
    assert st["status"] == "STOPPED"

    # Apagar os dados simulados devolve tudo ao estado de antes
    assert client.delete(f"/properties/{pid}/simulation", headers=headers).status_code == 400
    r = client.delete(f"/properties/{pid}/simulation?confirm=true", headers=headers)
    assert r.status_code == 200 and r.json()["readings_deleted"] > 0
    assert client.get("/events/me", headers=headers).json() == []
    sensors = client.get(f"/properties/{pid}/sensors", headers=headers).json()
    assert not any(s["simulated"] or s["enabled"] or s["last_value"] is not None for s in sensors)
    zones = client.get(f"/properties/{pid}/zones", headers=headers).json()
    assert not any(z["enabled"] for z in zones)
    assert client.get(f"/properties/{pid}/simulation", headers=headers).json()["status"] == "NONE"

    # Com hardware real (número de série) a simulação não começa
    dev = client.get(f"/properties/{pid}/devices", headers=headers).json()[0]
    assert client.patch(f"/devices/{dev['id']}", json={"serial": "ESP32-REAL-1"}, headers=headers).status_code == 200
    st = client.get(f"/properties/{pid}/simulation", headers=headers).json()
    assert not st["can_start"] and "hardware real" in st["problems"][0]
    assert client.post(f"/properties/{pid}/simulation/start", json={"confirm": True},
                       headers=headers).status_code == 409


def test_simulation_is_private(client):
    _, headers = register(client)
    seed(client, headers)
    prop, _ = _publish_into_existing(client, headers)
    _, other = register(client, email="bia@teste.com", name="Bia")
    assert client.get(f"/properties/{prop['id']}/simulation", headers=other).status_code == 404
    assert client.post(f"/properties/{prop['id']}/simulation/start", json={"confirm": True},
                       headers=other).status_code == 404
