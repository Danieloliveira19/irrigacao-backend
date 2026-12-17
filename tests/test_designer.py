"""
Testes do Irriva Designer 3D: projetos salvos, publicação e automação.
Regra principal: publicar não liga nada.
"""

from tests.conftest import register
from tests.test_api import seed

PROJECT = {"schemaVersion": 4, "name": "Sítio 3D", "entities": []}


def payload(revision, **extra):
    body = {
        "revision": revision,
        "property": {"name": "Sítio 3D", "city": "Mogi Mirim", "state": "sp",
                     "latitude": -22.43, "longitude": -46.96, "area_ha": 0.48},
        "zones": [
            {"key": "sec_1", "name": "Setor 1", "soil_type": "ARGILOSO", "irrigation_system": "DRIP",
             "flow_rate_lpm": 213.3, "area_m2": 1200, "crop_name": "Alface", "stage": "VEGETATIVE",
             "planted_at": "2026-11-22T00:00:00Z"},
            {"key": "sec_2", "name": "Setor 2", "soil_type": "MEDIO", "irrigation_system": "DRIP",
             "flow_rate_lpm": 100, "area_m2": 500, "crop_name": None, "stage": None},
        ],
        "devices": [
            {"key": "pump_1", "name": "Bomba 1", "device_type": "PUMP"},
            {"key": "dev_v1", "name": "Válvula Setor 1", "device_type": "VALVE", "zone_key": "sec_1"},
        ],
        "sensors": [
            {"key": "sen_1", "name": "UMI-01", "sensor_type": "SOIL_MOISTURE", "zone_key": "sec_1"},
            {"key": "sen_rain", "name": "Pluviômetro", "sensor_type": "RAIN"},
        ],
        "confirm": True,
    }
    body.update(extra)
    return body


def new_project(client, headers):
    r = client.post("/designer/projects", json={"name": "Sítio 3D", "data": PROJECT}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_projects_crud_and_revision(client):
    _, headers = register(client)
    assert client.get("/designer/projects").status_code == 401
    p = new_project(client, headers)
    assert p["revision"] == 1 and p["schema_version"] == 4

    r = client.put(f"/designer/projects/{p['id']}", json={"name": "Novo", "data": PROJECT, "revision": 1}, headers=headers)
    assert r.status_code == 200 and r.json()["revision"] == 2
    # Revisão velha não sobrescreve
    r = client.put(f"/designer/projects/{p['id']}", json={"name": "X", "data": PROJECT, "revision": 1}, headers=headers)
    assert r.status_code == 409
    assert r.json()["detail"]["server_revision"] == 2

    assert [x["name"] for x in client.get("/designer/projects", headers=headers).json()] == ["Novo"]
    assert client.get(f"/designer/projects/{p['id']}", headers=headers).json()["data"] == PROJECT

    # Outro usuário não enxerga
    _, other = register(client, email="bia@teste.com", name="Bia")
    assert client.get(f"/designer/projects/{p['id']}", headers=other).status_code == 404

    assert client.delete(f"/designer/projects/{p['id']}", headers=headers).status_code == 204
    assert client.get("/designer/projects", headers=headers).json() == []


def test_publish_creates_everything_disabled(client):
    _, headers = register(client)
    seed(client, headers)
    p = new_project(client, headers)

    prev = client.post(f"/designer/projects/{p['id']}/publish/preview", json=payload(1), headers=headers)
    assert prev.status_code == 200, prev.text
    plan = prev.json()
    assert plan["can_publish"]
    assert {i["operation"] for i in plan["items"]} == {"CREATE"}
    assert {i["target_type"] for i in plan["items"]} == {"PROPERTY", "ZONE", "USER_PLANT", "DEVICE", "SENSOR"}
    assert any("sem cultura" in i["message"] for i in plan["issues"])
    # Prévia não grava nada
    assert client.get("/properties", headers=headers).json() == []

    # Sem confirmação, não publica
    r = client.post(f"/designer/projects/{p['id']}/publish", json=payload(1, confirm=False), headers=headers)
    assert r.status_code == 400

    r = client.post(f"/designer/projects/{p['id']}/publish", json=payload(1), headers=headers)
    assert r.status_code == 200, r.text
    pid = r.json()["property_id"]
    prop = client.get(f"/properties/{pid}", headers=headers).json()
    assert prop["state"] == "SP" and prop["name"] == "Sítio 3D"

    zones = client.get(f"/properties/{pid}/zones", headers=headers).json()
    assert len(zones) == 2 and all(z["enabled"] is False for z in zones)
    z1 = next(z for z in zones if z["name"] == "Setor 1")
    assert z1["soil_type"] == "ARGILOSO" and z1["flow_rate_lpm"] == 213.3

    devices = client.get(f"/properties/{pid}/devices", headers=headers).json()
    assert {d["status"] for d in devices} == {"OFFLINE"} and all(d["serial"] is None for d in devices)
    sensors = client.get(f"/properties/{pid}/sensors", headers=headers).json()
    assert all(s["enabled"] is False for s in sensors)

    state = client.get(f"/designer/projects/{p['id']}/published", headers=headers).json()
    s1 = next(z for z in state["zones"] if z["key"] == "sec_1")
    assert s1["rule_enabled"] is False and s1["user_plant_id"]
    moist = next(s for s in sensors if s["sensor_type"] == "SOIL_MOISTURE")
    assert moist["user_plant_id"] == s1["user_plant_id"]
    assert "associe o número de série da válvula do setor" in s1["blockers"]


def test_republish_updates_instead_of_duplicating(client):
    _, headers = register(client)
    seed(client, headers)
    p = new_project(client, headers)
    first = client.post(f"/designer/projects/{p['id']}/publish", json=payload(1), headers=headers).json()
    pid = first["property_id"]

    body = payload(1)
    body["zones"][0]["name"] = "Setor 1 (alface)"
    body["devices"] = body["devices"][:1]  # válvula saiu do projeto
    prev = client.post(f"/designer/projects/{p['id']}/publish/preview", json=body, headers=headers).json()
    assert {i["operation"] for i in prev["items"]} == {"UPDATE"}
    assert [o["key"] for o in prev["orphans"]] == ["dev_v1"]

    r = client.post(f"/designer/projects/{p['id']}/publish", json=body, headers=headers)
    assert r.status_code == 200, r.text
    assert len(client.get("/properties", headers=headers).json()) == 1
    zones = client.get(f"/properties/{pid}/zones", headers=headers).json()
    assert sorted(z["name"] for z in zones) == ["Setor 1 (alface)", "Setor 2"]
    # A válvula que saiu do projeto continua no Irriva
    assert len(client.get(f"/properties/{pid}/devices", headers=headers).json()) == 2


def test_publish_rejects_invalid_and_stale(client):
    _, headers = register(client)
    seed(client, headers)
    p = new_project(client, headers)
    body = payload(1)
    body["zones"][0]["crop_name"] = "Banana"
    prev = client.post(f"/designer/projects/{p['id']}/publish/preview", json=body, headers=headers).json()
    assert not prev["can_publish"]
    assert client.post(f"/designer/projects/{p['id']}/publish", json=body, headers=headers).status_code == 400

    client.put(f"/designer/projects/{p['id']}", json={"name": "a", "data": PROJECT, "revision": 1}, headers=headers)
    stale = client.post(f"/designer/projects/{p['id']}/publish", json=payload(1), headers=headers)
    assert stale.status_code == 400
    assert client.get("/properties", headers=headers).json() == []


def test_automation_needs_association_and_confirmation(client):
    _, headers = register(client)
    seed(client, headers)
    p = new_project(client, headers)
    client.post(f"/designer/projects/{p['id']}/publish", json=payload(1), headers=headers)
    url = f"/designer/projects/{p['id']}/automation"

    # Sem número de série da válvula: bloqueado
    r = client.post(url, json={"zone_keys": ["sec_1"], "enabled": True, "confirm": True}, headers=headers)
    assert r.status_code == 400 and "Setor 1" in r.json()["detail"]["blocked"]

    state = client.get(f"/designer/projects/{p['id']}/published", headers=headers).json()
    valve = next(d for d in state["devices"] if d["key"] == "dev_v1")
    assert client.patch(f"/devices/{valve['device_id']}", json={"serial": "ESP32-AA01"}, headers=headers).status_code == 200

    # Sem confirmação: bloqueado
    r = client.post(url, json={"zone_keys": ["sec_1"], "enabled": True}, headers=headers)
    assert r.status_code == 400

    r = client.post(url, json={"zone_keys": ["sec_1"], "enabled": True, "confirm": True}, headers=headers)
    assert r.status_code == 200, r.text
    s1 = next(z for z in r.json()["zones"] if z["key"] == "sec_1")
    assert s1["enabled"] and s1["rule_enabled"]
    assert all(s["enabled"] for s in r.json()["sensors"] if s["key"] == "sen_1")

    # Setor sem cultura nem sensor não liga
    r = client.post(url, json={"zone_keys": ["sec_2"], "enabled": True, "confirm": True}, headers=headers)
    assert r.status_code == 400

    # Desligar não precisa de confirmação
    r = client.post(url, json={"zone_keys": ["sec_1"], "enabled": False}, headers=headers)
    s1 = next(z for z in r.json()["zones"] if z["key"] == "sec_1")
    assert not s1["enabled"] and s1["rule_enabled"] is False
