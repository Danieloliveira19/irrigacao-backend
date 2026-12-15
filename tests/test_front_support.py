"""
Rotas usadas pelo frontend: editar perfil e remover planta.
"""

from tests.conftest import register
from tests.test_api import seed


def test_update_me(client):
    uid, headers = register(client)
    r = client.patch("/auth/me", json={"name": "  Ana Souza "}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Ana Souza"
    assert client.get("/auth/me", headers=headers).json()["name"] == "Ana Souza"

    assert client.patch("/auth/me", json={"name": "A"}, headers=headers).status_code == 422
    assert client.patch("/auth/me", json={"name": "Ana"}).status_code == 401


def test_delete_user_plant(client):
    uid, headers = register(client)
    ids = seed(client, headers)
    up_id = client.post(
        f"/users/{uid}/plants/from-catalog",
        json={"catalog_id": ids["Alface"], "stage": "VEGETATIVE"},
        headers=headers,
    ).json()["id"]

    # sensor ligado à planta + leitura + evento
    prop = client.post("/properties", json={"name": "Sítio"}, headers=headers).json()
    sensor = client.post(
        f"/properties/{prop['id']}/sensors",
        json={"name": "Umidade 1", "sensor_type": "SOIL_MOISTURE", "user_plant_id": up_id},
        headers=headers,
    ).json()
    r = client.post(
        f"/sensors/{sensor['id']}/readings", json={"moisture_percent": 20}, headers=headers
    )
    assert r.status_code == 200, r.text

    dash = client.get("/dashboard/me", headers=headers).json()
    assert dash["plants"][0]["plant_name"] == "Alface"
    assert dash["plants"][0]["moisture_percent"] == 20

    # outro usuário não consegue remover
    uid2, headers2 = register(client, email="bia@teste.com", name="Bia")
    assert client.delete(f"/users/{uid}/plants/{up_id}", headers=headers2).status_code == 403
    assert client.delete(f"/users/{uid2}/plants/{up_id}", headers=headers2).status_code == 404

    r = client.delete(f"/users/{uid}/plants/{up_id}", headers=headers)
    assert r.status_code == 204, r.text

    assert client.get(f"/users/{uid}/plants/", headers=headers).json() == []
    assert client.get("/events/me", headers=headers).json() == []
    s = client.get(f"/properties/{prop['id']}/sensors", headers=headers).json()[0]
    assert s["user_plant_id"] is None and s["enabled"] is False


def test_dashboard_custom_plant_name(client):
    uid, headers = register(client)
    r = client.post(
        f"/users/{uid}/plants/custom",
        json={
            "name": "Manjericão",
            "default_threshold_percent": 30,
            "default_duration_minutes": 5,
            "default_volume_liters": 2,
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    dash = client.get("/dashboard/me", headers=headers).json()
    assert dash["plants"][0]["plant_name"] == "Manjericão"
