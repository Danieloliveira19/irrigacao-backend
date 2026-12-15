from tests.conftest import register


def seed(client, headers):
    assert client.post("/plants/catalog/seed", headers=headers).status_code == 200
    r = client.post("/plants/catalog/seed-stages", headers=headers)
    assert r.status_code == 200 and r.json()["ok"], r.text
    catalog = client.get("/plants/catalog/").json()
    return {p["name"]: p["id"] for p in catalog}


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_auth_flow(client):
    uid, headers = register(client)
    assert client.get("/auth/me", headers=headers).json()["email"] == "ana@teste.com"
    assert client.get("/auth/me").status_code == 401

    r = client.post("/auth/login", json={"email": "ANA@teste.com", "password": "segredo123"})
    assert r.status_code == 200
    r = client.post("/auth/login", json={"email": "ana@teste.com", "password": "errada"})
    assert r.status_code == 401

    dup = client.post(
        "/auth/register",
        json={"name": "Ana", "email": "ana@teste.com", "password": "segredo123"},
    )
    assert dup.status_code == 400


def test_routes_require_auth_and_same_user(client):
    uid, headers = register(client)
    other_id, other_headers = register(client, email="bia@teste.com", name="Bia")

    assert client.get(f"/users/{uid}/plants/").status_code == 401
    assert client.get(f"/dashboard/user/{uid}").status_code == 401
    assert client.get(f"/events/user/{uid}").status_code == 401
    assert client.post("/engine/run").status_code == 401

    assert client.get(f"/users/{uid}/plants/", headers=other_headers).status_code == 403
    assert client.get(f"/dashboard/user/{uid}", headers=other_headers).status_code == 403


def test_catalog_plant_rule_and_stage_change(client):
    uid, headers = register(client)
    ids = seed(client, headers)

    r = client.post(
        f"/users/{uid}/plants/from-catalog",
        json={"catalog_id": ids["Alface"], "stage": "TRANSPLANT", "nickname": "Canteiro 1"},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    up_id = r.json()["id"]

    rules = client.get(f"/rules/user-plant/{up_id}", headers=headers).json()
    # Pegamento: 85% de AD -> 27,6% no sensor (solo médio), alvo 30%
    assert len(rules) == 1 and rules[0]["threshold_percent"] == 27.6
    assert rules[0]["moisture_stop_percent"] == 30.0
    assert rules[0]["soil_type"] == "MEDIO" and rules[0]["irrigation_system"] == "DRIP"

    r = client.put(
        f"/users/{uid}/plants/{up_id}/stage", json={"stage": "HARVEST"}, headers=headers
    )
    assert r.status_code == 200
    rules = client.get(f"/rules/user-plant/{up_id}", headers=headers).json()
    assert rules[0]["threshold_percent"] == 26.0 and rules[0]["stage"] == "HARVEST"

    r = client.put(
        f"/users/{uid}/plants/{up_id}/stage", json={"stage": "FRUITING"}, headers=headers
    )
    assert r.status_code == 400

    plants = client.get(f"/users/{uid}/plants/", headers=headers).json()
    assert plants[0]["nickname"] == "Canteiro 1"


def test_custom_plant(client):
    uid, headers = register(client)
    r = client.post(
        f"/users/{uid}/plants/custom",
        json={
            "name": "Pepino",
            "default_threshold_percent": 45,
            "default_duration_minutes": 20,
            "default_volume_liters": 3,
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    plants = client.get(f"/users/{uid}/plants/", headers=headers).json()
    assert plants[0]["plant_name"] == "Pepino"


def test_sensor_reading_decision_and_events(client):
    uid, headers = register(client)
    ids = seed(client, headers)
    up_id = client.post(
        f"/users/{uid}/plants/from-catalog",
        json={"catalog_id": ids["Alface"], "stage": "VEGETATIVE"},
        headers=headers,
    ).json()["id"]

    url = f"/users/{uid}/plants/{up_id}/sensor-reading"

    # umidade acima do limiar (26%) e abaixo do alvo (30%): não irriga
    r = client.post(url, json={"current_moisture_percent": 28}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "SKIPPED" and r.json()["reason"] == "MOISTURE_OK"

    # umidade baixa: irriga
    r = client.post(url, json={"current_moisture_percent": 20}, headers=headers)
    assert r.json()["status"] == "IRRIGATED" and r.json()["should_irrigate"] is True

    # logo em seguida: bloqueado pelo intervalo mínimo
    r = client.post(url, json={"current_moisture_percent": 20}, headers=headers)
    assert r.json()["reason"] == "COOLDOWN"

    # valor inválido
    r = client.post(url, json={"current_moisture_percent": 150}, headers=headers)
    assert r.status_code == 422

    events = client.get(f"/events/plant/{up_id}", headers=headers).json()
    assert [e["status"] for e in events] == ["SKIPPED", "IRRIGATED", "SKIPPED"]

    dash = client.get(f"/dashboard/user/{uid}", headers=headers)
    assert dash.status_code == 200, dash.text
    assert dash.json()["total_irrigated"] == 1


def test_engine_only_runs_for_current_user(client):
    uid, headers = register(client)
    other_id, other_headers = register(client, email="bia@teste.com", name="Bia")
    ids = seed(client, headers)
    for u, h in ((uid, headers), (other_id, other_headers)):
        client.post(
            f"/users/{u}/plants/from-catalog",
            json={"catalog_id": ids["Tomate"], "stage": "FLOWERING"},
            headers=h,
        )

    r = client.post("/engine/run", headers=headers)
    assert r.status_code == 200
    assert r.json()["plants_evaluated"] == 1
    assert r.json()["blocked_breakdown"] == {"NO_SENSOR": 1}

    other_plant = client.get(f"/users/{other_id}/plants/", headers=other_headers).json()[0]
    r = client.get(f"/events/plant/{other_plant['user_plant_id']}", headers=headers)
    assert r.status_code == 404


def test_moisture_stop_never_blocks_below_threshold(client):
    uid, headers = register(client)
    ids = seed(client, headers)
    # Tomate no pegamento: limiar 27,6%
    up_id = client.post(
        f"/users/{uid}/plants/from-catalog",
        json={"catalog_id": ids["Tomate"], "stage": "TRANSPLANT"},
        headers=headers,
    ).json()["id"]
    rule = client.get(f"/rules/user-plant/{up_id}", headers=headers).json()[0]
    # Simula uma regra antiga com trava (20%) abaixo do limiar
    client.patch(f"/rules/{rule['id']}", json={"moisture_stop_percent": 20}, headers=headers)

    r = client.post(
        f"/users/{uid}/plants/{up_id}/sensor-reading",
        json={"current_moisture_percent": 25},
        headers=headers,
    )
    assert r.json()["status"] == "IRRIGATED"
